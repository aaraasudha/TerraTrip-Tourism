import json
import os
import re
import threading
from collections import Counter
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import httpx
from fastapi import HTTPException

import database
import logic
from data import DEST


_REVIEW_FILE = Path(__file__).with_name(".terratrip_reviews.json")
_REVIEW_LOCK = threading.Lock()

FOOD_CATALOG = {
    "ooty": [
        {"name": "Homemade Ooty chocolates", "type": "vegetarian", "description": "Local chocolate varieties commonly sold in Ooty.", "approximate_price": 250, "category": "snack"},
        {"name": "Nilgiri tea and varkey", "type": "vegetarian", "description": "Fresh Nilgiri tea served with the local crunchy biscuit.", "approximate_price": 180, "category": "tea"},
        {"name": "Mushroom pepper fry", "type": "vegetarian", "description": "A locally popular pepper-seasoned mushroom dish.", "approximate_price": 220, "category": "meal"},
        {"name": "Premium Nilgiri lunch experience", "type": "vegetarian", "description": "A larger vegetarian hill-cuisine meal with more courses.", "approximate_price": 850, "category": "meal"},
    ],
    "kodai": [
        {"name": "Kodai pastries", "type": "vegetarian", "description": "Fresh-baked pastries and cakes sold around Kodaikanal.", "approximate_price": 260, "category": "dessert"},
        {"name": "Pear-based preparation", "type": "vegetarian", "description": "Seasonal pear sweets or preserves associated with the hill town.", "approximate_price": 200, "category": "snack"},
        {"name": "South Indian thali", "type": "vegetarian", "description": "A filling rice-and-curry meal available in local vegetarian eateries.", "approximate_price": 180, "category": "meal"},
        {"name": "Premium multi-course hill dinner", "type": "vegetarian", "description": "A fuller multi-course dinner at a full-service vegetarian restaurant.", "approximate_price": 900, "category": "meal"},
    ],
    "yercaud": [
        {"name": "Local coffee and snacks", "type": "vegetarian", "description": "Coffee served with simple local snacks in Yercaud.", "approximate_price": 150, "category": "snack"},
        {"name": "South Indian thali", "type": "vegetarian", "description": "Rice, sambar, vegetables and curd at a local vegetarian restaurant.", "approximate_price": 170, "category": "meal"},
        {"name": "Plantain-based snack", "type": "vegetarian", "description": "A simple banana or plantain snack depending on local availability.", "approximate_price": 120, "category": "snack"},
    ],
    "coonoor": [
        {"name": "Nilgiri tea and bakes", "type": "vegetarian", "description": "Tea and fresh bakery items associated with Coonoor.", "approximate_price": 180, "category": "tea"},
        {"name": "South Indian thali", "type": "vegetarian", "description": "A vegetarian rice meal with seasonal curries.", "approximate_price": 170, "category": "meal"},
        {"name": "Chettinad-style meal", "type": "non-vegetarian", "description": "A spice-forward Tamil meal where available.", "approximate_price": 260, "category": "meal"},
    ],
    "yelagiri": [
        {"name": "South Indian vegetarian thali", "type": "vegetarian", "description": "Rice, vegetables and lentil curry commonly available locally.", "approximate_price": 160, "category": "meal"},
        {"name": "Dosa and chutney", "type": "vegetarian", "description": "A widely available breakfast or light meal.", "approximate_price": 120, "category": "meal"},
        {"name": "Chicken fry", "type": "non-vegetarian", "description": "A simple Tamil-style chicken dish where a non-vegetarian kitchen is available.", "approximate_price": 260, "category": "meal"},
    ],
    "kolli": [
        {"name": "Local millet meal", "type": "vegetarian", "description": "Millet and vegetable dishes commonly associated with the Kolli Hills area.", "approximate_price": 170, "category": "meal"},
        {"name": "Country chicken curry", "type": "non-vegetarian", "description": "A regional chicken curry subject to local availability.", "approximate_price": 280, "category": "meal"},
        {"name": "Seasonal hill produce", "type": "vegetarian", "description": "Fresh seasonal fruit or vegetables available in local markets.", "approximate_price": 100, "category": "snack"},
    ],
}

LOCATION_COORDINATES = {
    "ooty": (11.4102, 76.6950),
    "kodai": (10.2381, 77.4892),
    "yercaud": (11.7753, 78.2090),
    "coonoor": (11.3531, 76.7953),
    "yelagiri": (12.6044, 78.6407),
    "kolli": (11.2486, 78.3417),
}

POSITIVE_WORDS = {
    "amazing", "beautiful", "clean", "comfortable", "delicious", "excellent",
    "enjoyed", "friendly", "good", "great", "helpful", "love", "lovely", "nice",
    "peaceful", "pleasant", "safe", "scenic", "stunning", "wonderful", "worth",
}
NEGATIVE_WORDS = {
    "awful", "bad", "crowded", "dirty", "disappointing", "expensive", "hard",
    "hate", "poor", "rude", "terrible", "unsafe", "unhelpful", "unpleasant",
    "worst",
}
NEGATION_WORDS = {
    "aren't", "can't", "couldn't", "didn't", "doesn't", "don't", "hardly",
    "isn't", "never", "no", "not", "wasn't", "weren't", "won't", "wouldn't",
    "without",
}
INTENSIFIERS = {"extremely": 3, "really": 2, "very": 2}
STOP_WORDS = {
    "a", "an", "and", "at", "but", "for", "from", "had", "has", "have", "in",
    "is", "it", "of", "our", "place", "restaurant", "the", "this", "to", "was",
    "were", "with", "very",
}


def _destination(destinations, destination_id):
    for destination in destinations:
        if destination["id"] == destination_id:
            return destination
    raise HTTPException(status_code=404, detail="Destination not found")


async def food_recommendations(destination_id, budget, diet, preferences, destinations):
    destination = _destination(destinations, destination_id)
    items = list(FOOD_CATALOG.get(destination_id, []))
    interest_text = " ".join(preferences).lower()
    for item in items:
        item_score = 0
        if diet == "any" or item["type"] == diet:
            item_score += 2
        elif diet == "vegetarian" and item["type"] == "vegetarian":
            item_score += 2
        if "snack" in interest_text and item["category"] == "snack":
            item_score += 1
        if "food" in interest_text and item["category"] == "meal":
            item_score += 1
        item["budget_tier"] = "budget-friendly" if item["approximate_price"] <= budget else "premium"
        item["matched_preferences"] = item_score > 0
    filtered = [item for item in items if item["approximate_price"] <= budget]
    if not filtered:
        filtered = sorted(items, key=lambda item: item["approximate_price"])[:1]
    filtered = sorted(filtered, key=lambda item: (-item["matched_preferences"], item["approximate_price"]))

    locations = []
    location_status = "No verified restaurant listing available"
    coordinates = LOCATION_COORDINATES.get(destination_id)
    if coordinates:
        latitude, longitude = coordinates
        query = (
            "[out:json][timeout:8];("
            f'node["amenity"="restaurant"](around:12000,{latitude},{longitude});'
            f'node["amenity"="cafe"](around:12000,{latitude},{longitude});'
            ");out tags center;"
        )
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post("https://overpass-api.de/api/interpreter", data=query)
                response.raise_for_status()
                payload = response.json()
            locations = []
            for element in payload.get("elements", [])[:12]:
                tags = element.get("tags") or {}
                name = tags.get("name")
                if not name:
                    continue
                locations.append({
                    "name": name,
                    "cuisine": tags.get("cuisine"),
                    "latitude": element.get("lat"),
                    "longitude": element.get("lon"),
                    "source": "OpenStreetMap",
                })
            if locations:
                location_status = "Nearby listings from OpenStreetMap; confirm current opening and menu"
            else:
                location_status = "No nearby restaurant listings returned"
        except (httpx.HTTPError, ValueError):
            location_status = "Restaurant listing provider unavailable"

    estimated_expense = sum(item["approximate_price"] for item in filtered) / max(len(filtered), 1)
    return {
        "destination": destination["name"],
        "destination_id": destination_id,
        "diet": diet,
        "food_budget_per_person": budget,
        "estimated_food_expense_per_day": round(estimated_expense),
        "budget_friendly": [item for item in items if item["budget_tier"] == "budget-friendly"],
        "premium": [item for item in items if item["budget_tier"] == "premium"],
        "recommendations": filtered,
        "restaurant_locations": locations,
        "restaurant_location_status": location_status,
    }


async def safety_information(destination_id, travel_date, weather):
    destination_name = DEST[destination_id]["name"] if destination_id in DEST else destination_id
    forecast = None
    if weather is not None:
        forecast = weather
    warnings = []
    if forecast and "error" not in forecast:
        rain_probability = forecast.get("rain_probability")
        code = forecast.get("weather_code")
        if rain_probability is not None and rain_probability >= 40:
            warnings.append({
                "severity": "advisory",
                "title": "Rain advisory",
                "message": f"Rain probability is {rain_probability}%. Carry rain protection and allow extra travel time.",
                "source": "Open-Meteo forecast",
            })
        if code in {95, 96, 99}:
            warnings.append({
                "severity": "warning",
                "title": "Thunderstorm warning",
                "message": "Thunderstorm conditions are forecast. Avoid exposed viewpoints and follow local authority instructions.",
                "source": "Open-Meteo weather code",
            })
    else:
        warnings.append({
            "severity": "unknown",
            "title": "Weather-specific warning unavailable",
            "message": "No verified forecast was available for this destination/date. Check the forecast before travel.",
            "source": "TerraTrip",
        })
    return {
        "destination": destination_name,
        "destination_id": destination_id,
        "travel_date": travel_date,
        "weather": forecast,
        "alerts": warnings,
        "emergency_contacts": [
            {"name": "National emergency number", "number": "112", "available": "India"},
            {"name": "Ambulance", "number": "108", "available": "Tamil Nadu"},
            {"name": "Disaster helpline", "number": "1077", "available": "District disaster management"},
        ],
        "safety_instructions": [
            "Keep identification and emergency contact details accessible.",
            "Stay on marked trails and do not enter restricted or cliff-edge areas.",
            "Verify local road and weather closures with district authorities before departure.",
            "Do not rely on mobile signal in remote hill areas.",
        ],
        "data_notice": "Weather warnings come only from the connected forecast provider. TerraTrip does not fabricate location-specific safety incidents.",
    }


def _sentiment(text):
    words = re.findall(r"[a-z']+", text.lower())
    positive = 0
    negative = 0
    for index, word in enumerate(words):
        if word not in POSITIVE_WORDS and word not in NEGATIVE_WORDS:
            continue
        context = words[max(0, index - 3):index]
        boundaries = [context.index(token) for token in ("but", "however") if token in context]
        if boundaries:
            context = context[max(boundaries) + 1:]
        context = [
            token for position, token in enumerate(context)
            if not (token == "not" and context[position + 1:position + 2] == ["only"])
        ]
        weight = next((INTENSIFIERS[token] for token in reversed(context) if token in INTENSIFIERS), 1)
        is_negative = any(token in NEGATION_WORDS for token in context)
        if (word in POSITIVE_WORDS) != is_negative:
            positive += weight
        else:
            negative += weight
    if positive > negative:
        return "Positive"
    if negative > positive:
        return "Negative"
    return "Neutral"


def _reviews_collection():
    if not os.getenv("MONGODB_URI"):
        return None
    return database.get_collection("reviews")


def submit_review(review):
    document = {
        "destination": review.destination,
        "target": review.target,
        "target_name": review.target_name,
        "review": review.review.strip(),
        "sentiment": _sentiment(review.review),
    }
    collection = _reviews_collection()
    if collection is not None:
        document["_id"] = os.urandom(12).hex()
        collection.insert_one(document)
        document.pop("_id", None)
    else:
        with _REVIEW_LOCK:
            records = []
            if _REVIEW_FILE.exists():
                records = json.loads(_REVIEW_FILE.read_text(encoding="utf-8-sig"))
            record = dict(document)
            record["_id"] = os.urandom(12).hex()
            records.append(record)
            _REVIEW_FILE.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
            document["_id"] = record["_id"]
        document.pop("_id", None)
    return document


def review_summary(destination, target=None):
    collection = _reviews_collection()
    if collection is not None:
        query = {"destination": destination}
        if target:
            query["target"] = target
        records = list(collection.find(query))
    else:
        records = []
        if _REVIEW_FILE.exists():
            records = json.loads(_REVIEW_FILE.read_text(encoding="utf-8-sig"))
        records = [record for record in records if record["destination"] == destination]
        if target:
            records = [record for record in records if record["target"] == target]
    for record in records:
        record.pop("_id", None)
    for record in records:
        record["sentiment"] = _sentiment(record.get("review", ""))
    counts = Counter(record["sentiment"] for record in records)
    total = len(records)
    percentages = {
        sentiment: round(counts[sentiment] * 100 / total, 1) if total else 0.0
        for sentiment in ("Positive", "Negative", "Neutral")
    }
    positive_text = " ".join(record["review"] for record in records if record["sentiment"] == "Positive")
    negative_text = " ".join(record["review"] for record in records if record["sentiment"] == "Negative")

    def feedback_words(text):
        words = re.findall(r"[a-z]+", text.lower())
        counted = Counter(word for word in words if len(word) > 3 and word not in STOP_WORDS)
        return [word for word, _ in counted.most_common(5)]

    return {
        "destination": destination,
        "target": target,
        "review_count": total,
        "sentiment_percentages": percentages,
        "sentiment_counts": dict(counts),
        "common_positive_feedback": feedback_words(positive_text),
        "common_negative_feedback": feedback_words(negative_text),
        "summary": (
            f"{total} submitted review{'s' if total != 1 else ''}: "
            f"{percentages['Positive']}% positive, {percentages['Negative']}% negative, "
            f"{percentages['Neutral']}% neutral."
        ),
        "sentiment_method": "Lexicon-based NLP with negation and emphasis handling; no pre-trained model or generated reviews",
    }


def _trip_plan(destination, budget, days, travellers, mode, travel_date, interests):
    month = travel_date.month - 1
    trip = SimpleNamespace(
        month=month,
        weekend=False,
        rain=False,
        holiday=False,
        historical_visitor_count=None,
        travel_date=travel_date,
        mode=mode,
        travellers=travellers,
        budget=budget,
        days=days,
        interests=interests,
    )
    result = logic.analyze(trip, [destination])[0]
    food_budget = round((budget * 0.25) / max(days, 1))
    estimated_food = round(food_budget * days)
    return {
        "destination": destination["name"],
        "destination_id": destination["id"],
        "travel_expense": result["breakdown"][0][1],
        "stay_expense": result["breakdown"][1][1],
        "food_expense": estimated_food,
        "local_transport_expense": result["breakdown"][3][1],
        "activities_expense": result["breakdown"][4][1],
        "estimated_total_per_person": round(
            result["breakdown"][0][1]
            + result["breakdown"][1][1]
            + estimated_food
            + result["breakdown"][3][1]
            + result["breakdown"][4][1]
        ),
        "crowd": result["crowd"],
        "group_score": result["score"],
    }


def simulate_trip(original, modified, destinations):
    def plan(plan):
        destination_id = plan["dest"]
        if destination_id not in {item["id"] for item in destinations}:
            raise HTTPException(status_code=404, detail="Destination not found")
        destination = _destination(destinations, destination_id)
        travel_date = date.fromisoformat(plan["travel_date"])
        return _trip_plan(
            destination,
            plan["budget"],
            plan["days"],
            plan["travellers"],
            plan["mode"],
            travel_date,
            plan["interests"],
        )

    original_plan = plan(original)
    modified_plan = plan(modified)
    difference = {
        key: modified_plan[key] - original_plan[key]
        for key in ("travel_expense", "stay_expense", "food_expense", "local_transport_expense",
                    "activities_expense", "estimated_total_per_person", "crowd")
    }
    return {
        "original": original_plan,
        "modified": modified_plan,
        "difference": difference,
        "saved_original": True,
        "note": "Simulation only. It does not overwrite a saved trip.",
    }


def accessibility_recommendations(destination_id, requirements, destinations):
    if destination_id:
        items = [_destination(destinations, destination_id)]
    else:
        items = destinations
    results = []
    for destination in items:
        data = destination.get("tourism_data") or destination.get("accessibility") or {}
        accessibility = data.get("accessibility") if isinstance(data, dict) else None
        accessibility = accessibility if isinstance(accessibility, dict) else {}
        facilities = {
            "wheelchair": accessibility.get("wheelchair_accessible"),
            "parking": accessibility.get("accessible_parking"),
            "restrooms": accessibility.get("accessible_restrooms"),
            "routes": accessibility.get("accessible_routes"),
        }
        verified = bool(accessibility.get("verified"))
        unknown = not verified or all(value is None for value in facilities.values())
        status = "Verified" if verified else "Unknown"
        matching = not requirements or (
            all(facilities[requirement] is True for requirement in requirements if requirement in facilities)
        )
        if unknown and requirements:
            matching = False
        if matching:
            results.append({
                "id": destination["id"],
                "name": destination["name"],
                "status": status,
                "verified": verified,
                "facilities": facilities,
                "parking": accessibility.get("parking_details"),
                "restrooms": accessibility.get("restroom_details"),
                "routes": accessibility.get("route_details"),
                "source": accessibility.get("source", "Not verified by a reliable source"),
                "note": "Unknown means TerraTrip cannot verify the facility; it does not mean the facility is unavailable.",
            })
    return {
        "requirements": requirements,
        "count": len(results),
        "destinations": results,
        "data_notice": "Accessibility fields remain Unknown until an official or verifiable source is connected.",
    }
