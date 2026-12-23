import os
import uuid
import logging
from datetime import date
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator, model_validator
from pymongo.errors import DuplicateKeyError, PyMongoError
from starlette.requests import Request
from starlette.responses import JSONResponse

import database
import crowd_model
import logic
import traveler_features
from data import DEST
from security import login_admin, require_admin
from trips import create_pdf, retrieve_trip, save_trip
from weather import forecast

app = FastAPI(title="Team Elevate Tourism API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
logger = logging.getLogger(__name__)


@app.exception_handler(PyMongoError)
async def mongodb_error_handler(request: Request, exc: PyMongoError):
    logger.error(
        "MongoDB operation failed for %s (%s)",
        request.url.path,
        type(exc).__name__,
    )
    return JSONResponse(status_code=503, content={"detail": "MongoDB operation failed"})


class Trip(BaseModel):
    dest: str = "ooty"
    budget: int = 8000
    days: int = 3
    travellers: int = 2
    month: int = 11            # 0 = Jan
    travel_date: date | None = None
    holiday: bool = False
    historical_visitor_count: int | None = Field(default=None, ge=0)
    mode: str = "train"        # train | bus | car | bike
    interests: list[str] = []
    weekend: bool = False
    rain: bool = False


class CrowdPrediction(BaseModel):
    dest: str = Field(min_length=1, max_length=60)
    travel_date: date
    weekend: bool = False
    rain: bool | None = None
    holiday: bool | None = None
    historical_visitor_count: int | None = Field(default=None, ge=0)


class RouteReq(BaseModel):
    dest: str
    off: list[int] = []        # spot indexes the user unticked


class MemberPreference(BaseModel):
    interests: list[str] = Field(default_factory=list, max_length=30)


class GroupTrip(BaseModel):
    travel_type: Literal["solo", "couple", "family", "friends"]
    travellers: int | None = Field(default=None, ge=1, le=20)
    members: list[MemberPreference] = Field(default_factory=list, max_length=20)
    interests: list[str] = Field(default_factory=list, max_length=30)
    dest: str | None = Field(default=None, min_length=2, max_length=60)
    budget: int = Field(ge=1, le=100000000)
    days: int = Field(ge=1, le=60)
    travel_date: date = Field(default_factory=date.today)
    mode: Literal["car", "bus", "train", "bike"] = "train"

    @model_validator(mode="after")
    def validate_group(self):
        required_count = {"solo": 1, "couple": 2}.get(self.travel_type)
        if self.travellers is None:
            self.travellers = required_count or 2
        if required_count is not None and self.travellers != required_count:
            raise ValueError(f"{self.travel_type.title()} travel requires {required_count} traveller(s)")
        if self.travel_type in {"family", "friends"} and self.travellers < 2:
            raise ValueError(f"{self.travel_type.title()} travel requires at least 2 travellers")
        if self.members and len(self.members) != self.travellers:
            raise ValueError("Provide one member preference profile per traveller")
        return self


class AdminLogin(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


class Attraction(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    x: float = Field(ge=0, le=100)
    y: float = Field(ge=0, le=100)
    description: str = Field(default="", max_length=1000)
    tags: list[str] = Field(default_factory=list, max_length=30)


class DestinationInput(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9-]{2,60}$")
    name: str = Field(min_length=1, max_length=120)
    km: float = Field(gt=0, le=10000)
    cost: float = Field(gt=0, le=10000000)
    base: float = Field(ge=0, le=1)
    eco: float = Field(ge=0, le=1)
    rating: float = Field(ge=0, le=5)
    acc: int = Field(ge=0, le=100)
    tags: list[str] = Field(default_factory=list, max_length=30)
    spots: list[Attraction] = Field(default_factory=list, max_length=200)
    food: list[dict] = Field(default_factory=list, max_length=100)
    hotels: list[dict] = Field(default_factory=list, max_length=100)


class TourismUpdate(BaseModel):
    crowd_info: dict | None = None
    food: list[dict] | None = Field(default=None, max_length=100)
    hotels: list[dict] | None = Field(default=None, max_length=100)
    tourism_data: dict | None = None


class SavedTrip(BaseModel):
    destination: str = Field(min_length=1, max_length=120)
    travel_type: Literal["solo", "couple", "family", "friends"]
    traveller_count: int = Field(ge=1, le=20)
    budget: int = Field(ge=1, le=100000000)
    preferences: dict | list[str] = Field(default_factory=list, max_length=100)
    weather: dict | None = None
    routes: dict | list | None = None
    day_wise_itinerary: list[dict] = Field(min_length=1, max_length=60)
    travel_date: date | None = None

    @model_validator(mode="after")
    def validate_traveller_count(self):
        required_count = {"solo": 1, "couple": 2}.get(self.travel_type)
        if required_count is not None and self.traveller_count != required_count:
            raise ValueError(f"{self.travel_type.title()} travel requires {required_count} traveller(s)")
        if self.travel_type in {"family", "friends"} and self.traveller_count < 2:
            raise ValueError(f"{self.travel_type.title()} travel requires at least 2 travellers")
        return self


class FoodRecommendationRequest(BaseModel):
    destination: str = Field(min_length=1, max_length=60)
    budget: int = Field(default=500, ge=1, le=100000)
    diet: Literal["any", "vegetarian", "non-vegetarian"] = "any"
    preferences: list[str] = Field(default_factory=list, max_length=30)


class ReviewRequest(BaseModel):
    destination: str = Field(min_length=1, max_length=60)
    target: Literal["destination", "restaurant"] = "destination"
    target_name: str = Field(default="", max_length=120)
    review: str = Field(min_length=3, max_length=2000)

    @field_validator("target_name", "review", mode="before")
    @classmethod
    def strip_review_fields(cls, value):
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_review_target(self):
        if self.target == "restaurant" and not self.target_name:
            raise ValueError("Restaurant name is required for restaurant reviews")
        return self


class TripSimulationPlan(BaseModel):
    dest: str = Field(min_length=1, max_length=60)
    budget: int = Field(ge=1, le=100000000)
    days: int = Field(ge=1, le=60)
    travellers: int = Field(ge=1, le=20)
    travel_date: date
    mode: Literal["car", "bus", "train", "bike"] = "train"
    interests: list[str] = Field(default_factory=list, max_length=30)


class TripSimulationRequest(BaseModel):
    original: TripSimulationPlan
    modified: TripSimulationPlan


class AccessibilityRequest(BaseModel):
    destination: str | None = Field(default=None, min_length=1, max_length=60)
    requirements: list[Literal["wheelchair", "parking", "restrooms", "routes"]] = Field(default_factory=list, max_length=4)


def _public_destinations():
    destinations = {}
    for key, value in DEST.items():
        destination = dict(value)
        destination["attractions"] = [
            {"id": str(index), **spot} for index, spot in enumerate(value["spots"])
        ]
        destinations[key] = destination
    if not os.getenv("MONGODB_URI"):
        return list(destinations.values())
    records = database.get_collection("destinations").find({})
    for record in records:
        record.pop("_id", None)
        if record.pop("deleted", False):
            destinations.pop(record["id"], None)
            continue
        if record.get("attractions") is not None:
            record["spots"] = [
                {key: spot[key] for key in ("name", "x", "y", "tags") if key in spot}
                for spot in record["attractions"]
            ]
        destinations[record["id"]] = {**destinations.get(record["id"], {}), **record}
    return list(destinations.values())


def _ensure_destination_record(destination_id):
    collection = database.get_collection("destinations")
    if destination_id in DEST:
        initial = dict(DEST[destination_id])
        initial["_id"] = destination_id
        initial["attractions"] = [
            {"id": str(index), **spot} for index, spot in enumerate(initial["spots"])
        ]
        collection.update_one(
            {"_id": destination_id}, {"$setOnInsert": initial}, upsert=True
        )
    record = collection.find_one({"id": destination_id})
    if record is None or record.get("deleted"):
        raise HTTPException(status_code=404, detail="Destination not found")
    return collection


@app.get("/api/destinations")
def destinations():
    return _public_destinations()


@app.post("/api/analyze")
def analyze(t: Trip):
    return logic.analyze(t)


@app.post("/api/crowd")
def crowd(t: Trip):
    return logic.crowd_months(t)


@app.get("/api/crowd/status")
def crowd_status():
    return crowd_model.status()


@app.post("/api/crowd/predict")
def predict_crowd(request: CrowdPrediction):
    if request.dest not in DEST:
        raise HTTPException(status_code=404, detail="Destination not found")
    result = crowd_model.predict(
        request.dest,
        travel_date=request.travel_date,
        weekend=request.weekend,
        rain=request.rain,
        holiday=request.holiday,
        historical_visitor_count=request.historical_visitor_count,
    )
    if result is None:
        destination = DEST[request.dest]
        crowd_score = logic.crowd(
            destination,
            request.travel_date.month - 1,
            request.weekend,
            request.rain,
            request.holiday,
            request.historical_visitor_count,
            request.travel_date,
        )
        result = {
            "crowd": crowd_score,
            "level": logic.level(crowd_score),
            "confidence": None,
            "source": "rule_based",
        }
    return {
        "destination": request.dest,
        "date": request.travel_date.isoformat(),
        **result,
    }


@app.post("/api/route")
def route(r: RouteReq):
    n = len(DEST[r.dest]["spots"])
    return logic.route(r.dest, [i for i in range(1, n) if i not in r.off])


@app.post("/api/itinerary")
def itinerary(t: Trip):
    return logic.itinerary(t)


@app.post("/api/recommendations/group")
def group_recommendations(t: GroupTrip):
    destinations = _public_destinations()
    if t.dest:
        destinations = [destination for destination in destinations if destination["id"] == t.dest]
        if not destinations:
            raise HTTPException(status_code=404, detail="Destination not found")
    results = logic.group_recommendations(t, destinations)
    return {
        "travel_type": t.travel_type,
        "travellers": t.travellers,
        "recommendation_mode": "individual" if t.travel_type == "solo" else "group",
        "recommendations": results,
    }


@app.get("/api/weather")
async def get_weather(
    destination: str = Query(min_length=1),
    travel_date: date = Query(alias="date"),
):
    return await forecast(destination, travel_date.isoformat())


@app.post("/api/food/recommendations")
async def food_recommendations(request: FoodRecommendationRequest):
    return await traveler_features.food_recommendations(
        request.destination,
        request.budget,
        request.diet,
        request.preferences,
        _public_destinations(),
    )


@app.get("/api/safety")
async def tourist_safety(
    destination: str = Query(min_length=1),
    travel_date: date = Query(alias="date"),
):
    weather_result = None
    if destination.lower() in {"ooty", "kodai", "yercaud"}:
        try:
            weather_result = await forecast(destination.lower(), travel_date.isoformat())
        except HTTPException as exc:
            weather_result = {"error": exc.detail}
    return await traveler_features.safety_information(
        destination.lower(),
        travel_date.isoformat(),
        weather_result,
    )


@app.post("/api/reviews", status_code=201)
def submit_review(request: ReviewRequest):
    if request.destination not in {destination["id"] for destination in _public_destinations()}:
        raise HTTPException(status_code=404, detail="Destination not found")
    return traveler_features.submit_review(request)


@app.get("/api/reviews/summary")
def reviews_summary(
    destination: str = Query(min_length=1, max_length=60),
    target: Literal["destination", "restaurant"] | None = None,
):
    if destination not in {item["id"] for item in _public_destinations()}:
        raise HTTPException(status_code=404, detail="Destination not found")
    return traveler_features.review_summary(destination, target)


@app.post("/api/trips/simulate")
def simulate_trip(request: TripSimulationRequest):
    return traveler_features.simulate_trip(
        request.original.model_dump(mode="json"),
        request.modified.model_dump(mode="json"),
        _public_destinations(),
    )


@app.post("/api/accessibility/recommendations")
def accessibility_recommendations(request: AccessibilityRequest):
    destinations = _public_destinations()
    if request.destination and request.destination not in {item["id"] for item in destinations}:
        raise HTTPException(status_code=404, detail="Destination not found")
    return traveler_features.accessibility_recommendations(
        request.destination,
        request.requirements,
        destinations,
    )


@app.post("/api/admin/login")
def admin_login(credentials: AdminLogin):
    return login_admin(credentials.username, credentials.password)


@app.get("/api/admin/destinations", dependencies=[Depends(require_admin)])
def admin_destinations():
    return _public_destinations()


@app.post("/api/admin/destinations", status_code=201, dependencies=[Depends(require_admin)])
def add_destination(destination: DestinationInput):
    record = destination.model_dump()
    record["_id"] = record["id"]
    record["attractions"] = [
        {"id": str(uuid.uuid4()), **spot.model_dump()}
        for spot in destination.spots
    ]
    collection = database.get_collection("destinations")
    if record["id"] in DEST or collection.find_one({"id": record["id"]}):
        raise HTTPException(status_code=409, detail="Destination already exists")
    try:
        collection.insert_one(record)
    except DuplicateKeyError as exc:
        raise HTTPException(status_code=409, detail="Destination already exists") from exc
    record.pop("_id", None)
    return record


@app.put("/api/admin/destinations/{destination_id}", dependencies=[Depends(require_admin)])
def update_destination(destination_id: str, destination: DestinationInput):
    if destination.id != destination_id:
        raise HTTPException(status_code=422, detail="Destination id must match the URL")
    record = destination.model_dump()
    record["_id"] = destination_id
    record["attractions"] = [
        {"id": str(uuid.uuid4()), **spot.model_dump()}
        for spot in destination.spots
    ]
    collection = database.get_collection("destinations")
    if destination_id in DEST:
        collection.update_one(
            {"_id": destination_id}, {"$set": {"deleted": False}}
        )
        _ensure_destination_record(destination_id)
    result = collection.replace_one({"id": destination_id}, record)
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Destination not found")
    record.pop("_id", None)
    return record


@app.delete("/api/admin/destinations/{destination_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_destination(destination_id: str):
    collection = database.get_collection("destinations")
    if destination_id in DEST:
        collection.update_one(
            {"_id": destination_id},
            {"$set": {"id": destination_id, "deleted": True}},
            upsert=True,
        )
        return Response(status_code=204)
    result = collection.delete_one({"id": destination_id})
    if result.deleted_count:
        return Response(status_code=204)
    raise HTTPException(status_code=404, detail="Destination not found")


@app.post("/api/admin/destinations/{destination_id}/attractions", status_code=201, dependencies=[Depends(require_admin)])
def add_attraction(destination_id: str, attraction: Attraction):
    record = {"id": str(uuid.uuid4()), **attraction.model_dump()}
    result = _ensure_destination_record(destination_id).update_one(
        {"id": destination_id}, {"$push": {"attractions": record}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Destination not found")
    return record


@app.put("/api/admin/destinations/{destination_id}/attractions/{attraction_id}", dependencies=[Depends(require_admin)])
def update_attraction(destination_id: str, attraction_id: str, attraction: Attraction):
    result = _ensure_destination_record(destination_id).update_one(
        {"id": destination_id, "attractions.id": attraction_id},
        {"$set": {f"attractions.$.{key}": value for key, value in attraction.model_dump().items()}},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Destination or attraction not found")
    return {"id": attraction_id, **attraction.model_dump()}


@app.delete("/api/admin/destinations/{destination_id}/attractions/{attraction_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_attraction(destination_id: str, attraction_id: str):
    result = _ensure_destination_record(destination_id).update_one(
        {"id": destination_id}, {"$pull": {"attractions": {"id": attraction_id}}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Destination not found")
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Attraction not found")
    return Response(status_code=204)


@app.put("/api/admin/destinations/{destination_id}/tourism", dependencies=[Depends(require_admin)])
def update_tourism(destination_id: str, update: TourismUpdate):
    changes = {key: value for key, value in update.model_dump(exclude_unset=True).items() if value is not None}
    if not changes:
        raise HTTPException(status_code=422, detail="Provide at least one tourism field")
    result = _ensure_destination_record(destination_id).update_one(
        {"id": destination_id}, {"$set": changes}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Destination not found")
    return {"destination_id": destination_id, **changes}


@app.post("/api/trips", status_code=201)
def save_generated_trip(trip: SavedTrip):
    return save_trip(trip.model_dump(mode="json"))


@app.get("/api/trips/{trip_id}")
def get_saved_trip(trip_id: str, access_token: str | None = Header(default=None, alias="X-Trip-Access-Token")):
    return retrieve_trip(trip_id, access_token)


@app.get("/api/trips/{trip_id}/pdf")
def download_saved_trip(
    trip_id: str,
    access_token: str | None = Header(default=None, alias="X-Trip-Access-Token"),
):
    trip = retrieve_trip(trip_id, access_token)
    pdf = create_pdf(trip)
    return Response(
        content=pdf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="terratrip-{trip_id}.pdf"'},
    )
