"""The refactored plugin must behave exactly as plugin 2026.0.18 did for AWTRIX 3.

Compares every scenario in regression_cases.py with tests/golden/awtrix3_behaviour.json,
which was recorded from the pre-refactor code.
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import record_golden  # noqa: E402
from regression_cases import ACTION_CASES, MQTT_TOPIC_CASES  # noqa: E402

with open(os.path.join(HERE, "golden", "awtrix3_behaviour.json")) as f:
    GOLDEN = json.load(f)


# Deliberate behaviour changes since the golden recording (2026.0.18). Each is excluded
# from the comparison here and covered by its own test instead.
#  - 2026.0.20: {prefix}/state/device is AWTRIX NG stats (was ignored) -> test_awtrix_ng_plugin.py
#  - 2026.0.20: stats also write the new "firmware" state (AWTRIX 3 / AWTRIX NG)
#  - 2026.0.21: stats also save props["version"] (device list Firmware column), in the same
#    props save as an address change, or on its own -> test_awtrix_ng_plugin.py
CHANGED_TOPICS = {"awtrix_t/state/device"}
ADDED_STATES = {"firmware"}
ADDED_PROPS = {"version"}


def _without_additions(result, original_address):
    result["state_updates"] = [u for u in result["state_updates"] if u.get("key") not in ADDED_STATES]
    props_saves = []
    for props in result["props_replaced"]:
        props = {k: v for k, v in props.items() if k not in ADDED_PROPS}
        if props != {"address": original_address}:  # a save made only for an added prop
            props_saves.append(props)
    result["props_replaced"] = props_saves
    return result


def _roundtrip(obj):
    """Normalise to what json would store (tuples->lists etc.)."""
    return json.loads(json.dumps(obj, sort_keys=True))


class ActionRegression(unittest.TestCase):
    def test_every_action_case_matches_golden(self):
        self.assertEqual(set(ACTION_CASES), set(GOLDEN["actions"]))
        for name, case in ACTION_CASES.items():
            with self.subTest(case=name):
                self.assertEqual(_roundtrip(record_golden.run_action_case(case)), GOLDEN["actions"][name])


class StatsRegression(unittest.TestCase):
    def test_every_stats_case_matches_golden(self):
        for name, args in record_golden.STATS_CASES.items():
            with self.subTest(case=name):
                actual = _without_additions(_roundtrip(record_golden.run_stats_case(*args)), args[2])
                self.assertEqual(actual, GOLDEN["stats"][name])


class TopicRoutingRegression(unittest.TestCase):
    def test_every_topic_routes_as_before(self):
        for topic in MQTT_TOPIC_CASES:
            if topic in CHANGED_TOPICS:
                continue
            with self.subTest(topic=topic):
                self.assertEqual(_roundtrip(record_golden.run_topic_case(topic)), GOLDEN["topics"][topic])


if __name__ == "__main__":
    unittest.main()
