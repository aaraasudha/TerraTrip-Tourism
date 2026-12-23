import json
import os
from pathlib import Path

import joblib


MODEL_DIR = Path(__file__).resolve().parent / "models"
MODEL_PATH = MODEL_DIR / "crowd_model.joblib"
METADATA_PATH = MODEL_DIR / "crowd_model_metadata.json"
LEVELS = ("Low", "Moderate", "High")

_bundle = None
_metadata = None


def _load():
    global _bundle, _metadata
    if _bundle is not None or _metadata is not None:
        return
    if not MODEL_PATH.exists():
        return
    try:
        loaded = joblib.load(MODEL_PATH)
        if not isinstance(loaded, dict) or "model" not in loaded:
            raise ValueError("Crowd model artifact has an invalid format")
        _bundle = loaded
        if METADATA_PATH.exists():
            _metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        _bundle = None
        _metadata = None


def status():
    _load()
    if _bundle is None:
        return {
            "trained": False,
            "model_available": False,
            "source": "rule_based",
            "message": "No genuine visitor dataset is configured. The existing rule-based fallback is active.",
        }
    return {
        "trained": True,
        "model_available": True,
        "source": "scikit_learn",
        "message": "Scikit-learn crowd model is active.",
        "metadata": _metadata or {},
    }


def predict(destination, travel_date=None, month=None, weekend=False, rain=None,
            holiday=None, historical_visitor_count=None):
    _load()
    if _bundle is None:
        return None
    supported_destinations = _bundle.get("supported_destinations")
    if supported_destinations is not None and destination not in supported_destinations:
        return None

    import pandas as pd

    if travel_date is not None:
        month = travel_date.month
        weekday = travel_date.weekday()
        weekend = travel_date.weekday() >= 5
    elif month is not None:
        month += 1
        if month < 1 or month > 12:
            raise ValueError("month must be between 0 and 11")
        weekday = 5 if weekend else 2
    else:
        return None

    season = (
        "summer" if month in (3, 4, 5)
        else "monsoon" if month in (6, 7, 8, 9)
        else "winter" if month in (10, 11, 12, 1)
        else "spring"
    )
    row = {
        "destination": destination,
        "month": month,
        "weekday": weekday,
        "season": season,
        "weekend": int(bool(weekend)),
        "rain": int(bool(rain)) if rain is not None else -1,
        "holiday": int(bool(holiday)) if holiday is not None else -1,
        "historical_visitor_count": float(historical_visitor_count)
        if historical_visitor_count is not None else -1.0,
    }
    model = _bundle["model"]
    predicted = int(model.predict(pd.DataFrame([row]))[0])
    model_levels = _bundle.get("levels", LEVELS)
    if not isinstance(model_levels, (list, tuple)) or not all(
        isinstance(level, str) for level in model_levels
    ):
        return None
    if not 0 <= predicted < len(model_levels):
        return None
    level = model_levels[predicted]

    score = {"Low": 25, "Moderate": 50, "High": 82}.get(level)
    if score is None:
        return None
    confidence = None
    if hasattr(model, "predict_proba"):
        probabilities = model.predict_proba(pd.DataFrame([row]))[0]
        if probabilities.size:
            confidence = round(float(max(probabilities)), 4)
    return {
        "crowd": score,
        "level": level,
        "confidence": confidence,
        "source": "scikit_learn",
    }
