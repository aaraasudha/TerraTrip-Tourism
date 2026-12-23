import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import main
import traveler_features


class NextPhaseApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.temp_dir = tempfile.TemporaryDirectory()
        self.review_file_patch = patch.object(
            traveler_features,
            "_REVIEW_FILE",
            Path(self.temp_dir.name) / "reviews.json",
        )
        self.collection_patch = patch.object(
            traveler_features, "_reviews_collection", return_value=None
        )
        self.review_file_patch.start()
        self.collection_patch.start()

    def tearDown(self):
        self.collection_patch.stop()
        self.review_file_patch.stop()
        self.temp_dir.cleanup()

    def test_sentiment_handles_negation_and_emphasis(self):
        self.assertEqual(traveler_features._sentiment("The view was not good"), "Negative")
        self.assertEqual(traveler_features._sentiment("The place was not bad"), "Positive")
        self.assertEqual(traveler_features._sentiment("The food was very good"), "Positive")

    def test_review_submission_and_destination_summary(self):
        submitted = self.client.post("/api/reviews", json={
            "destination": "ooty",
            "target": "destination",
            "review": "The view was not good and the place was dirty.",
        })
        self.assertEqual(submitted.status_code, 201)
        self.assertEqual(submitted.json()["sentiment"], "Negative")

        summary = self.client.get("/api/reviews/summary", params={
            "destination": "ooty",
            "target": "destination",
        })
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json()["review_count"], 1)
        self.assertEqual(summary.json()["sentiment_counts"], {"Negative": 1})
        self.assertEqual(summary.json()["sentiment_percentages"]["Negative"], 100.0)

    def test_invalid_review_inputs_are_rejected(self):
        for review in ("", "  ", "ok"):
            with self.subTest(review=review):
                response = self.client.post("/api/reviews", json={
                    "destination": "ooty",
                    "review": review,
                })
                self.assertEqual(response.status_code, 422)

        response = self.client.post("/api/reviews", json={
            "destination": "ooty",
            "target": "restaurant",
            "review": "Great food and service.",
        })
        self.assertEqual(response.status_code, 422)

    def test_existing_route_optimizer_returns_ordered_stops_for_maps(self):
        response = self.client.post("/api/route", json={"dest": "ooty", "off": []})
        self.assertEqual(response.status_code, 200)
        route = response.json()
        self.assertTrue(route["seq"])
        self.assertTrue(all(isinstance(index, int) for index in route["seq"]))
        self.assertEqual(len(route["seq"]), len(route["legs"]))


if __name__ == "__main__":
    unittest.main()
