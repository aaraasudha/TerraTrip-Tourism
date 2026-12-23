import csv
import tempfile
import unittest
from copy import deepcopy
from datetime import date
from pathlib import Path
from unittest.mock import patch

from train_crowd_model import (
    load_genuine_csv,
    normalize_destination,
    train_verified_dataset,
    validate_manifest,
)
from fastapi.testclient import TestClient

import crowd_model
import main


class CrowdDatasetPipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.csv_path = Path(self.temp_dir.name) / "fixture_only.csv"
        self.manifest = {
            "publisher": "TEST FIXTURE ONLY - not a real dataset",
            "source_url": "https://example.invalid/test-fixture",
            "retrieved_on": "2024-02-01",
            "observation_start": "2024-01-01",
            "observation_end": "2024-01-31",
            "destinations_covered": ["Ooty"],
            "observation_unit": "daily_visitor_entries",
            "collection_method": "Temporary unit-test fixture; never used for training",
            "verification_status": "pending",
            "label_method": "documented_count_thresholds",
            "label_source_url": "https://example.invalid/test-thresholds",
            "crowd_count_thresholds": {
                "low_max_inclusive": 10,
                "moderate_max_inclusive": 20,
            },
        }

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write_csv(self, rows):
        with self.csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=["destination", "date", "visitor_count", "rain", "holiday"],
            )
            writer.writeheader()
            writer.writerows(rows)

    def test_normalizes_destination_aliases_without_mapping_districts(self):
        self.assertEqual(normalize_destination(" UDHAGAMANDALAM "), "ooty")
        self.assertEqual(normalize_destination("Kolli-Hills"), "kolli")
        self.assertIsNone(normalize_destination("Nilgiris"))

    def test_removes_identical_duplicates_and_preserves_unknown_features(self):
        row = {
            "destination": "Ooty",
            "date": "2024-01-01",
            "visitor_count": "10",
            "rain": "unknown",
            "holiday": "",
        }
        self._write_csv([row, row])

        rows, quality = load_genuine_csv(
            self.csv_path, validate_manifest(deepcopy(self.manifest))
        )

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["label"], "Low")
        self.assertEqual(rows[0]["rain"], -1)
        self.assertEqual(rows[0]["holiday"], -1)
        self.assertEqual(quality["duplicate_rows_removed"], 1)
        self.assertEqual(quality["destinations_missing"], [
            "kodai", "yercaud", "coonoor", "yelagiri", "kolli"
        ])

    def test_conflicting_duplicate_is_reported_for_review(self):
        self._write_csv([
            {
                "destination": "Ooty",
                "date": "2024-01-01",
                "visitor_count": "10",
                "rain": "false",
                "holiday": "false",
            },
            {
                "destination": "ooty",
                "date": "2024-01-01",
                "visitor_count": "11",
                "rain": "false",
                "holiday": "false",
            },
        ])

        rows, quality = load_genuine_csv(
            self.csv_path, validate_manifest(deepcopy(self.manifest))
        )

        self.assertEqual(len(rows), 1)
        self.assertEqual(quality["excluded_rows"], 1)
        self.assertIn(
            "conflicting duplicate destination/date observation",
            quality["exclusion_reasons"],
        )
        verified_manifest = deepcopy(self.manifest)
        verified_manifest.update({
            "verification_status": "verified",
            "verified_by": "unit test",
            "verified_on": "2024-02-02",
        })
        with self.assertRaisesRegex(ValueError, "excluded rows"):
            train_verified_dataset(
                rows, quality, validate_manifest(verified_manifest)
            )

    def test_pending_manifest_cannot_train(self):
        manifest = validate_manifest(deepcopy(self.manifest))
        with self.assertRaisesRegex(ValueError, "manually verified"):
            train_verified_dataset(
                [{"date": date(2024, 1, 1), "label": "Low"}],
                {"excluded_rows": 0, "class_counts": {"Low": 1}},
                manifest,
            )

    def test_thresholds_are_required_for_derived_labels(self):
        manifest = deepcopy(self.manifest)
        del manifest["crowd_count_thresholds"]
        with self.assertRaisesRegex(ValueError, "require crowd_count_thresholds"):
            validate_manifest(manifest)

    def test_existing_rule_based_fallback_remains_available(self):
        with TestClient(main.app) as client:
            status = client.get("/api/crowd/status")
            self.assertFalse(status.json()["model_available"])
            for destination in ("ooty", "kodai", "yercaud", "coonoor", "yelagiri", "kolli"):
                with self.subTest(destination=destination):
                    response = client.post("/api/crowd/predict", json={
                        "dest": destination,
                        "travel_date": "2026-12-25",
                        "rain": None,
                        "holiday": None,
                    })
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json()["source"], "rule_based")
            self.assertEqual(
                client.post("/api/crowd/predict", json={
                    "dest": "unknown",
                    "travel_date": "2026-12-25",
                }).status_code,
                404,
            )
            self.assertEqual(
                client.post("/api/crowd/predict", json={
                    "dest": "ooty",
                    "travel_date": "not-a-date",
                }).status_code,
                422,
            )

    def test_partial_model_coverage_falls_back_for_unobserved_destination(self):
        with (
            patch.object(crowd_model, "_load"),
            patch.object(
                crowd_model,
                "_bundle",
                {"supported_destinations": ["ooty"]},
            ),
        ):
            result = crowd_model.predict(
                "kodai",
                travel_date=date(2026, 12, 25),
            )
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
