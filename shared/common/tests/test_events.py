
import json
import unittest
from datetime import timezone
from uuid import UUID

from pydantic import ValidationError

from common.events import EventEnvelope, build_event


class TestEventEnvelope(unittest.TestCase):

    def test_build_valid_event(self):
        event = build_event(
            type="issue.updated",
            payload={"issue_id": "123"},
            request_id="req-001",
        )

        self.assertIsInstance(event, EventEnvelope)
        self.assertIsInstance(event.event_id, UUID)
        self.assertEqual(event.type, "issue.updated")
        self.assertEqual(event.version, 1)
        self.assertEqual(event.payload["issue_id"], "123")
        self.assertEqual(event.meta.request_id, "req-001")

    def test_default_event_version(self):
        event = build_event("issue.created", {})

        self.assertEqual(event.version, 1)

    def test_custom_event_version(self):
        event = build_event(
            "issue.updated",
            {},
            version=2,
        )

        self.assertEqual(event.version, 2)

    def test_unique_event_ids(self):
        event1 = build_event("issue.created", {})
        event2 = build_event("issue.created", {})

        self.assertNotEqual(event1.event_id, event2.event_id)

    def test_utc_timestamp(self):
        event = build_event("issue.created", {})

        self.assertIsNotNone(event.occurred_at.tzinfo)
        self.assertEqual(
            event.occurred_at.utcoffset(),
            timezone.utc.utcoffset(None),
        )

    def test_invalid_event_type(self):
        with self.assertRaises(ValidationError):
            build_event(
                "InvalidEventType",
                {},
            )

    def test_invalid_event_version(self):
        with self.assertRaises(ValidationError):
            build_event(
                "issue.updated",
                {},
                version=0,
            )

    def test_invalid_payload(self):
        with self.assertRaises(ValidationError):
            build_event(
                "issue.updated",
                "invalid-payload",
            )

    def test_optional_request_id(self):
        event = build_event("issue.created", {})

        self.assertIsNone(event.meta.request_id)

    def test_json_serialization(self):
        event = build_event(
            "issue.updated",
            {"status": "in_progress"},
            request_id="req-123",
        )

        serialized = event.model_dump_json()
        data = json.loads(serialized)

        self.assertEqual(data["type"], "issue.updated")
        self.assertEqual(data["version"], 1)
        self.assertEqual(
            data["payload"]["status"],
            "in_progress",
        )
        self.assertEqual(
            data["meta"]["request_id"],
            "req-123",
        )

    def test_unknown_fields_ignored(self):
        event = build_event("issue.created", {})
        data = event.model_dump(mode="json")

        data["future_field"] = "extra-value"

        validated = EventEnvelope.model_validate(data)

        self.assertEqual(validated.type, "issue.created")
        self.assertFalse(
            hasattr(validated, "future_field")
        )


if __name__ == "__main__":
    unittest.main()
