import argparse
import csv
import json
import math
import re
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.tree import DecisionTreeClassifier


LEVELS = ("Low", "Moderate", "High")
DESTINATIONS = ("ooty", "kodai", "yercaud", "coonoor", "yelagiri", "kolli")
DESTINATION_ALIASES = {
    "ooty": "ooty",
    "udhagamandalam": "ooty",
    "kodai": "kodai",
    "kodaikanal": "kodai",
    "yercaud": "yercaud",
    "coonoor": "coonoor",
    "yelagiri": "yelagiri",
    "yelagiri hills": "yelagiri",
    "kolli": "kolli",
    "kolli hills": "kolli",
    "kollimalai": "kolli",
    "kollimalai hills": "kolli",
}
REQUIRED_COLUMNS = {"destination", "date", "visitor_count"}
FEATURE_NAMES = [
    "destination",
    "month",
    "weekday",
    "season",
    "weekend",
    "rain",
    "holiday",
    "historical_visitor_count",
]
CATEGORICAL_FEATURES = ["destination", "season"]
NUMERIC_FEATURES = [
    "month",
    "weekday",
    "weekend",
    "rain",
    "holiday",
    "historical_visitor_count",
]


def normalize_destination(value):
    if not isinstance(value, str):
        return None
    normalized = re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()
    return DESTINATION_ALIASES.get(normalized)


def season_for_month(month):
    if month in (3, 4, 5):
        return "summer"
    if month in (6, 7, 8, 9):
        return "monsoon"
    if month in (10, 11, 12, 1):
        return "winter"
    return "spring"


def _parse_boolean(value, field_name):
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be true, false, or unknown")
    normalized = value.strip().casefold()
    if normalized in {"1", "true", "yes", "y"}:
        return 1
    if normalized in {"0", "false", "no", "n"}:
        return 0
    if normalized in {"", "unknown", "unk", "na", "n/a", "null"}:
        return -1
    raise ValueError(f"{field_name} must be true, false, or unknown")


def _parse_nonnegative_integer(value, field_name):
    try:
        number = float(value.strip())
    except (AttributeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a non-negative integer") from exc
    if not math.isfinite(number) or number < 0 or not number.is_integer():
        raise ValueError(f"{field_name} must be a non-negative integer")
    return int(number)


def _text(row, field_name):
    value = row.get(field_name)
    return value.strip() if isinstance(value, str) else ""


def validate_manifest(manifest, require_verified=False):
    required = {
        "publisher",
        "source_url",
        "retrieved_on",
        "observation_start",
        "observation_end",
        "destinations_covered",
        "observation_unit",
        "collection_method",
        "verification_status",
        "label_method",
        "label_source_url",
    }
    missing = required.difference(manifest)
    if missing:
        raise ValueError("Manifest is missing fields: " + ", ".join(sorted(missing)))

    for field in ("publisher", "collection_method", "label_source_url"):
        if not isinstance(manifest[field], str) or not manifest[field].strip():
            raise ValueError(f"Manifest field {field} must be a non-empty string")

    for field in ("source_url", "label_source_url"):
        parsed_url = urlparse(str(manifest[field]).strip())
        if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
            raise ValueError(f"Manifest field {field} must be an absolute HTTP(S) URL")

    try:
        retrieved_on = date.fromisoformat(manifest["retrieved_on"])
        observation_start = date.fromisoformat(manifest["observation_start"])
        observation_end = date.fromisoformat(manifest["observation_end"])
    except (TypeError, ValueError) as exc:
        raise ValueError("Manifest dates must use YYYY-MM-DD format") from exc
    if observation_start > observation_end:
        raise ValueError("observation_start must not be after observation_end")
    if retrieved_on < observation_end:
        raise ValueError("retrieved_on must not be before the observation period ends")

    if manifest["observation_unit"] != "daily_visitor_entries":
        raise ValueError("The crowd model currently requires daily_visitor_entries")
    status = manifest["verification_status"]
    if not isinstance(status, str) or status not in {"pending", "verified"}:
        raise ValueError("verification_status must be pending or verified")
    if require_verified and status != "verified":
        raise ValueError("Training requires a manually verified source manifest")
    if status == "verified":
        if not isinstance(manifest.get("verified_by"), str) or not manifest["verified_by"].strip():
            raise ValueError("A verified manifest must include verified_by")
        try:
            verified_on = date.fromisoformat(manifest["verified_on"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("A verified manifest must include verified_on in YYYY-MM-DD format") from exc
        if verified_on < retrieved_on:
            raise ValueError("verified_on must not be before retrieved_on")

    destinations = manifest["destinations_covered"]
    if not isinstance(destinations, list) or not destinations:
        raise ValueError("destinations_covered must be a non-empty list")
    normalized_destinations = set()
    for destination in destinations:
        normalized = normalize_destination(str(destination))
        if normalized is None:
            raise ValueError(f"Unrecognized destination in manifest: {destination}")
        normalized_destinations.add(normalized)
    manifest["destinations_covered"] = sorted(normalized_destinations)

    label_method = manifest["label_method"]
    if not isinstance(label_method, str) or label_method not in {
        "published_categories",
        "documented_count_thresholds",
    }:
        raise ValueError(
            "label_method must be published_categories or documented_count_thresholds"
        )
    if label_method == "documented_count_thresholds":
        thresholds = manifest.get("crowd_count_thresholds")
        if not isinstance(thresholds, dict):
            raise ValueError("Documented count labels require crowd_count_thresholds")
        try:
            low_max = _parse_nonnegative_integer(
                str(thresholds["low_max_inclusive"]), "low_max_inclusive"
            )
            moderate_max = _parse_nonnegative_integer(
                str(thresholds["moderate_max_inclusive"]), "moderate_max_inclusive"
            )
        except KeyError as exc:
            raise ValueError(
                "crowd_count_thresholds requires low_max_inclusive and "
                "moderate_max_inclusive"
            ) from exc
        if low_max >= moderate_max:
            raise ValueError("moderate_max_inclusive must be greater than low_max_inclusive")
        manifest["crowd_count_thresholds"] = {
            "low_max_inclusive": low_max,
            "moderate_max_inclusive": moderate_max,
        }

    return manifest


def load_manifest(manifest_path, require_verified=False):
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read dataset manifest: {exc}") from exc
    if not isinstance(manifest, dict):
        raise ValueError("Dataset manifest must be a JSON object")
    return validate_manifest(manifest, require_verified=require_verified)


def _label_for_count(visitor_count, manifest):
    thresholds = manifest["crowd_count_thresholds"]
    if visitor_count <= thresholds["low_max_inclusive"]:
        return "Low"
    if visitor_count <= thresholds["moderate_max_inclusive"]:
        return "Moderate"
    return "High"


def load_genuine_csv(csv_path, manifest):
    manifest = validate_manifest(manifest)
    rows = []
    excluded = Counter()
    duplicates = 0
    rows_by_key = {}

    try:
        handle = csv_path.open("r", encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise ValueError(f"Could not open dataset CSV: {exc}") from exc

    with handle:
        reader = csv.DictReader(handle)
        missing = REQUIRED_COLUMNS.difference(reader.fieldnames or [])
        if missing:
            raise ValueError("Missing required CSV columns: " + ", ".join(sorted(missing)))
        if (
            manifest["label_method"] == "published_categories"
            and "crowd_level" not in (reader.fieldnames or [])
        ):
            raise ValueError(
                "CSV requires crowd_level when label_method is published_categories"
            )

        for source_row in reader:
            if not any((value or "").strip() for value in source_row.values()):
                continue
            try:
                destination = normalize_destination(_text(source_row, "destination"))
                if destination is None:
                    raise ValueError("destination is not one of the six supported destinations")
                if destination not in manifest["destinations_covered"]:
                    raise ValueError("destination is not declared in destinations_covered")

                date_text = _text(source_row, "date")
                if not date_text:
                    raise ValueError("date is required")
                travel_date = date.fromisoformat(date_text)
                if not (
                    date.fromisoformat(manifest["observation_start"])
                    <= travel_date
                    <= date.fromisoformat(manifest["observation_end"])
                ):
                    raise ValueError("date falls outside the manifest observation period")

                visitor_count = _parse_nonnegative_integer(
                    _text(source_row, "visitor_count"), "visitor_count"
                )
                if manifest["label_method"] == "published_categories":
                    label = _text(source_row, "crowd_level")
                    if label not in LEVELS:
                        raise ValueError(
                            "crowd_level must be a source-documented Low, Moderate, or High label"
                        )
                else:
                    label = _label_for_count(visitor_count, manifest)
                    supplied_label = _text(source_row, "crowd_level")
                    if supplied_label and supplied_label != label:
                        raise ValueError(
                            "crowd_level conflicts with the documented count thresholds"
                        )

                weekend = int(travel_date.weekday() >= 5)
                supplied_weekend = _text(source_row, "weekend")
                if supplied_weekend:
                    parsed_weekend = _parse_boolean(supplied_weekend, "weekend")
                    if parsed_weekend < 0 or parsed_weekend != weekend:
                        raise ValueError("weekend does not match the observation date")

                rain = _parse_boolean(_text(source_row, "rain"), "rain")
                holiday = _parse_boolean(_text(source_row, "holiday"), "holiday")
                historical_count_text = _text(source_row, "historical_visitor_count")
                historical_count = (
                    float(_parse_nonnegative_integer(
                        historical_count_text, "historical_visitor_count"
                    ))
                    if historical_count_text
                    else -1.0
                )

                row = {
                    "destination": destination,
                    "date": travel_date,
                    "visitor_count": visitor_count,
                    "month": travel_date.month,
                    "weekday": travel_date.weekday(),
                    "season": season_for_month(travel_date.month),
                    "weekend": weekend,
                    "rain": rain,
                    "holiday": holiday,
                    "historical_visitor_count": historical_count,
                    "label": label,
                }
                key = (destination, travel_date)
                signature = tuple(row[name] for name in (
                    "visitor_count",
                    "rain",
                    "holiday",
                    "historical_visitor_count",
                    "label",
                ))
                previous = rows_by_key.get(key)
                if previous is not None:
                    if previous != signature:
                        raise ValueError(
                            "conflicting duplicate destination/date observation"
                        )
                    duplicates += 1
                    continue
                rows_by_key[key] = signature
                rows.append(row)
            except (KeyError, TypeError, ValueError) as exc:
                excluded[str(exc)] += 1

    rows.sort(key=lambda row: (row["date"], row["destination"]))
    observed_destinations = sorted({row["destination"] for row in rows})
    date_values = [row["date"] for row in rows]
    label_counts = Counter(row["label"] for row in rows)
    coverage = {
        destination: sum(row["destination"] == destination for row in rows)
        for destination in DESTINATIONS
    }
    quality = {
        "accepted_rows": len(rows),
        "duplicate_rows_removed": duplicates,
        "excluded_rows": sum(excluded.values()),
        "exclusion_reasons": dict(sorted(excluded.items())),
        "date_start": min(date_values).isoformat() if date_values else None,
        "date_end": max(date_values).isoformat() if date_values else None,
        "destination_row_counts": coverage,
        "destinations_observed": observed_destinations,
        "destinations_missing": [
            destination for destination in DESTINATIONS
            if destination not in observed_destinations
        ],
        "class_counts": dict(sorted(label_counts.items())),
    }
    if not rows:
        raise ValueError("No valid observations remain after preprocessing")
    return rows, quality


def write_prepared_csv(path, rows):
    fieldnames = [
        "destination",
        "date",
        "visitor_count",
        "crowd_level",
        "weekend",
        "rain",
        "holiday",
        "historical_visitor_count",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                "destination": row["destination"],
                "date": row["date"].isoformat(),
                "visitor_count": row["visitor_count"],
                "crowd_level": row["label"],
                "weekend": row["weekend"],
                "rain": row["rain"] if row["rain"] >= 0 else "unknown",
                "holiday": row["holiday"] if row["holiday"] >= 0 else "unknown",
                "historical_visitor_count": (
                    row["historical_visitor_count"]
                    if row["historical_visitor_count"] >= 0 else ""
                ),
            })


def _build_pipeline(classifier):
    preprocessor = ColumnTransformer(
        [
            (
                "category",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                CATEGORICAL_FEATURES,
            ),
            ("numeric", "passthrough", NUMERIC_FEATURES),
        ],
        remainder="drop",
    )
    return Pipeline([
        ("preprocessor", preprocessor),
        ("classifier", classifier),
    ])


def _metrics(y_true, y_pred, levels):
    labels = list(range(len(levels)))
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=labels, zero_division=0
    )
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_precision": round(float(precision.mean()), 4),
        "macro_recall": round(float(recall.mean()), 4),
        "macro_f1": round(float(f1.mean()), 4),
        "class_wise": {
            level: {
                "precision": round(float(precision[index]), 4),
                "recall": round(float(recall[index]), 4),
                "f1": round(float(f1[index]), 4),
                "support": int(support[index]),
            }
            for index, level in enumerate(levels)
        },
        "confusion_matrix": confusion_matrix(
            y_true, y_pred, labels=labels
        ).tolist(),
    }


def _date_partitions(rows):
    unique_dates = sorted({row["date"] for row in rows})
    if len(unique_dates) < 10:
        raise ValueError(
            "At least ten distinct observation dates are required so the "
            "validation and test partitions each include multiple dates"
        )
    train_end = max(1, int(len(unique_dates) * 0.6))
    validation_end = max(train_end + 1, int(len(unique_dates) * 0.8))
    validation_end = min(validation_end, len(unique_dates) - 1)
    train_dates = set(unique_dates[:train_end])
    validation_dates = set(unique_dates[train_end:validation_end])
    test_dates = set(unique_dates[validation_end:])
    return train_dates, validation_dates, test_dates


def train_verified_dataset(rows, quality, manifest):
    manifest = validate_manifest(manifest, require_verified=True)
    if quality["excluded_rows"]:
        raise ValueError(
            "Training stopped because preprocessing excluded rows; review "
            "the validation report and correct the source data first"
        )

    levels = [level for level in LEVELS if level in quality["class_counts"]]
    if len(levels) < 2:
        raise ValueError("Training requires at least two documented crowd classes")
    label_ids = {level: index for index, level in enumerate(levels)}
    for row in rows:
        row["target"] = label_ids[row["label"]]

    train_dates, validation_dates, test_dates = _date_partitions(rows)
    train_rows = [row for row in rows if row["date"] in train_dates]
    validation_rows = [row for row in rows if row["date"] in validation_dates]
    test_rows = [row for row in rows if row["date"] in test_dates]
    train_labels = {row["label"] for row in train_rows}
    if train_labels != set(levels):
        raise ValueError(
            "The earliest training period does not contain every observed class; "
            "more dated observations are needed before evaluation"
        )

    def frame(records):
        return pd.DataFrame([
            {name: row[name] for name in FEATURE_NAMES}
            for row in records
        ])

    candidates = [
        ("DecisionTreeClassifier", DecisionTreeClassifier(
            class_weight="balanced", random_state=42
        )),
        ("RandomForestClassifier", RandomForestClassifier(
            n_estimators=300,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        )),
        ("GradientBoostingClassifier", GradientBoostingClassifier(
            random_state=42
        )),
    ]
    validation_results = []
    for name, classifier in candidates:
        pipeline = _build_pipeline(classifier)
        pipeline.fit(
            frame(train_rows),
            [row["target"] for row in train_rows],
        )
        predictions = pipeline.predict(frame(validation_rows))
        score = _metrics(
            [row["target"] for row in validation_rows],
            predictions,
            levels,
        )
        validation_results.append({
            "name": name,
            "macro_f1": score["macro_f1"],
            "accuracy": score["accuracy"],
        })

    selected = max(
        validation_results,
        key=lambda result: (result["macro_f1"], result["accuracy"]),
    )
    classifier_by_name = {name: classifier for name, classifier in candidates}
    final_pipeline = _build_pipeline(classifier_by_name[selected["name"]])
    training_rows = train_rows + validation_rows
    final_pipeline.fit(
        frame(training_rows),
        [row["target"] for row in training_rows],
    )
    test_predictions = final_pipeline.predict(frame(test_rows))
    test_metrics = _metrics(
        [row["target"] for row in test_rows],
        test_predictions,
        levels,
    )

    metadata = {
        "algorithm": f"scikit-learn Pipeline({selected['name']})",
        "source": {
            "publisher": manifest["publisher"],
            "source_url": manifest["source_url"],
            "label_source_url": manifest["label_source_url"],
            "retrieved_on": manifest["retrieved_on"],
            "verification_status": manifest["verification_status"],
            "verified_by": manifest["verified_by"],
            "verified_on": manifest["verified_on"],
            "observation_start": manifest["observation_start"],
            "observation_end": manifest["observation_end"],
            "collection_method": manifest["collection_method"],
            "label_method": manifest["label_method"],
            "crowd_count_thresholds": manifest.get("crowd_count_thresholds"),
        },
        "observation_count": len(rows),
        "train_samples": len(train_rows),
        "validation_samples": len(validation_rows),
        "test_samples": len(test_rows),
        "date_grouped_split": {
            "train_end": max(train_dates).isoformat(),
            "validation_start": min(validation_dates).isoformat(),
            "validation_end": max(validation_dates).isoformat(),
            "test_start": min(test_dates).isoformat(),
            "test_end": max(test_dates).isoformat(),
        },
        "validation_model_comparison": validation_results,
        "test_metrics": test_metrics,
        "features": FEATURE_NAMES,
        "labels": levels,
        "supported_destinations": quality["destinations_observed"],
        "dataset_quality": quality,
    }

    model_dir = Path(__file__).resolve().parent / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = model_dir / "crowd_model.joblib"
    metadata_path = model_dir / "crowd_model_metadata.json"
    artifact_temp = model_dir / "crowd_model.joblib.tmp"
    metadata_temp = model_dir / "crowd_model_metadata.json.tmp"
    try:
        joblib.dump({
            "model": final_pipeline,
            "feature_names": FEATURE_NAMES,
            "levels": levels,
            "supported_destinations": quality["destinations_observed"],
        }, artifact_temp)
        metadata_temp.write_text(
            json.dumps(metadata, indent=2),
            encoding="utf-8",
        )
        artifact_temp.replace(artifact_path)
        metadata_temp.replace(metadata_path)
    finally:
        artifact_temp.unlink(missing_ok=True)
        metadata_temp.unlink(missing_ok=True)
    return metadata


def main():
    parser = argparse.ArgumentParser(
        description="Validate verified daily crowd observations and optionally train the model"
    )
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Preprocess and report data quality without training or saving a model",
    )
    parser.add_argument(
        "--prepared-output",
        type=Path,
        help="Write normalized rows to a separate CSV for review",
    )
    args = parser.parse_args()

    try:
        manifest = load_manifest(
            args.manifest,
            require_verified=not args.validate_only,
        )
        rows, quality = load_genuine_csv(args.csv, manifest)
        if args.prepared_output:
            if args.prepared_output.resolve() == args.csv.resolve():
                raise ValueError("prepared output must not overwrite the source CSV")
            args.prepared_output.parent.mkdir(parents=True, exist_ok=True)
            write_prepared_csv(args.prepared_output, rows)

        if args.validate_only:
            print(json.dumps({
                "validation_only": True,
                "verification_status": manifest["verification_status"],
                "dataset_quality": quality,
            }, indent=2))
            return

        metadata = train_verified_dataset(rows, quality, manifest)
        print(json.dumps(metadata, indent=2))
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
