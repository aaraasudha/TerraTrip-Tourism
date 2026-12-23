import hashlib
import hmac
import io
import secrets
import uuid

from fastapi import HTTPException
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from database import get_collection


def save_trip(data):
    trip_id = str(uuid.uuid4())
    access_token = secrets.token_urlsafe(32)
    document = dict(data)
    document.update({
        "_id": trip_id,
        "access_token_hash": hashlib.sha256(access_token.encode("utf-8")).hexdigest(),
    })
    get_collection("saved_trips").insert_one(document)
    return {"trip_id": trip_id, "access_token": access_token}


def retrieve_trip(trip_id, access_token):
    if not access_token:
        raise HTTPException(status_code=401, detail="Trip access token required")
    document = get_collection("saved_trips").find_one({"_id": trip_id})
    if not document:
        raise HTTPException(status_code=404, detail="Saved trip not found")
    supplied = hashlib.sha256(access_token.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(supplied, document.get("access_token_hash", "")):
        raise HTTPException(status_code=404, detail="Saved trip not found")
    document.pop("access_token_hash", None)
    document["trip_id"] = document.pop("_id")
    return document


def create_pdf(trip):
    output = io.BytesIO()
    pdf = canvas.Canvas(output, pagesize=letter)
    _, height = letter
    y = height - 50

    def line(text, indent=0):
        nonlocal y
        if y < 55:
            pdf.showPage()
            y = height - 50
        safe_text = str(text).encode("latin-1", errors="replace").decode("latin-1")
        pdf.drawString(50 + indent, y, safe_text[:110])
        y -= 18

    line(f"TerraTrip itinerary - {trip.get('destination', 'Trip')}")
    line(f"Travel type: {trip.get('travel_type')} | Travellers: {trip.get('traveller_count')}")
    line(f"Budget: {trip.get('budget')} | Travel date: {trip.get('travel_date')}")
    line("Preferences: " + ", ".join(trip.get("preferences", [])))
    line("Weather: " + str(trip.get("weather", "Not provided")))
    line("Routes: " + str(trip.get("routes", "Not provided")))
    line("Day-wise itinerary:")
    for day in trip.get("day_wise_itinerary", []):
        line(f"Day {day.get('day', '?')}", 12)
        for stop in day.get("stops", []):
            if isinstance(stop, dict):
                line(f"{stop.get('time', '')} {stop.get('name', '')}", 24)
            else:
                line(stop, 24)
        if day.get("note"):
            line(day["note"], 24)
    pdf.save()
    output.seek(0)
    return output
