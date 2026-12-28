import json
import unittest

from handler import MemoryStore, make_handler


def rec(mid, tenant, event_id, **extra):
    return {"messageId": mid, "body": json.dumps({"tenant": tenant, "event_id": event_id, **extra})}


class Tests(unittest.TestCase):
    def setUp(self):
        self.done = []
        self.fail_on = set()

        def process(body):
            if body["event_id"] in self.fail_on:
                raise RuntimeError("boom")
            self.done.append(body["event_id"])

        self.h = make_handler(MemoryStore(), process)

    def test_duplicate_in_same_batch_runs_once(self):
        out = self.h({"Records": [rec("m1", "a", "e1"), rec("m2", "a", "e1")]})
        self.assertEqual(self.done, ["e1"])
        self.assertEqual(out["batchItemFailures"], [])

    def test_redelivery_in_later_batch_runs_once(self):
        self.h({"Records": [rec("m1", "a", "e1")]})
        self.h({"Records": [rec("m9", "a", "e1")]})
        self.assertEqual(self.done, ["e1"])

    def test_only_failed_record_is_reported(self):
        self.fail_on = {"e2"}
        out = self.h({"Records": [rec("m1", "a", "e1"), rec("m2", "a", "e2"), rec("m3", "a", "e3")]})
        self.assertEqual(out["batchItemFailures"], [{"itemIdentifier": "m2"}])
        self.assertEqual(self.done, ["e1", "e3"])

    def test_failed_record_can_retry(self):
        self.fail_on = {"e2"}
        self.h({"Records": [rec("m2", "a", "e2")]})
        self.fail_on = set()
        out = self.h({"Records": [rec("m2", "a", "e2")]})
        self.assertEqual(out["batchItemFailures"], [])
        self.assertEqual(self.done, ["e2"])

    def test_tenants_do_not_collide(self):
        self.h({"Records": [rec("m1", "a", "e1"), rec("m2", "b", "e1")]})
        self.assertEqual(len(self.done), 2)

    def test_poison_message_reported_not_crashing(self):
        out = self.h({"Records": [{"messageId": "m1", "body": "not json"}]})
        self.assertEqual(out["batchItemFailures"], [{"itemIdentifier": "m1"}])


if __name__ == "__main__":
    unittest.main()
