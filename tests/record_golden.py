"""Record the plugin's current behaviour into tests/golden/.

Run once against the pre-refactor code (python3 tests/record_golden.py). The
regression tests compare the refactored code against these files. Re-recording
after the refactor would defeat the point; only do it for a deliberate change.
"""
import io
import json
import os
import sys
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import indigo_harness as H  # noqa: E402
from regression_cases import ACTION_CASES, MQTT_TOPIC_CASES  # noqa: E402

GOLDEN = os.path.join(HERE, "golden")
FIXTURES = os.path.join(HERE, "fixtures")


def run_action_case(case):
    published, states = H.run_action(case["handler"], case.get("props"), case.get("device_action"),
                                     case.get("action_value"), case.get("dev_kwargs"))
    return {"published": published, "state_updates": states}


def normalise_states(updates):
    out = []
    for u in updates:
        u = dict(u)
        if u.get("key") == "lastStatsTime":
            u["value"] = "<time>"
        out.append(u)
    return out


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def run_stats_case(fixture_name, settings_already_fetched, device_address=""):
    h = H.make_awtrix_handler()
    dev = H.FakeDevice(address=device_address)
    h.globals[H.C.AX_CLOCKS][dev.id] = {H.C.AWTRIX_PREFIX: H.PREFIX, H.C.AWTRIX_COORDINATOR_DEV_ID: 1,
                                        H.C.SETTINGS_FETCHED: settings_already_fetched}
    h.globals[H.C.AX_PREFIX_TO_DEV_ID][H.PREFIX] = dev.id
    H.indigo.devices[dev.id] = dev
    payload = json.dumps(H.load_json(os.path.join(FIXTURES, "awtrix3", fixture_name))["payload"])
    settings_body = json.dumps(H.load_json(os.path.join(FIXTURES, "awtrix3", "http_settings.json"))).encode()
    urls = []

    def fake_urlopen(req, timeout=None):
        urls.append(req.full_url)
        return _FakeResponse(settings_body)

    with mock.patch.object(H.awtrix_handler_module.urllib.request, "urlopen", fake_urlopen):
        h.handle_stats(H.PREFIX, payload)
    return {"state_updates": normalise_states(dev.state_updates), "image_updates": dev.image_updates,
            "props_replaced": dev.props_replaced, "http_urls": urls,
            "settings_fetched": h.globals[H.C.AX_CLOCKS][dev.id].get(H.C.SETTINGS_FETCHED)}


STATS_CASES = {
    "stats_first_time_fetches_settings": ("stats.json", False, ""),
    "stats_settings_already_fetched": ("stats.json", True, "192.0.2.10"),
    "stats_matrix_off_new_address": ("stats_matrix_off.json", True, "192.0.2.10"),
}


def run_topic_case(topic, payload="{\"x\":1}"):
    import queue
    h = H.mqtt_handler_module.ThreadMqttHandler.__new__(H.mqtt_handler_module.ThreadMqttHandler)
    q = queue.Queue()
    h.globals = {H.C.DEBUG: False, H.C.PLUGIN_INFO: {H.C.PLUGIN_VERSION: "test"},
                 H.C.QUEUES: {H.C.AWTRIX_QUEUE: {1: q}}}
    h.coordinator_dev_id = 1
    h.mqtt_message_sequence = 0
    import logging
    h.mqttHandlerLogger = logging.getLogger("test.mqtt")
    h.handle_message(None, None, mock.Mock(topic=topic, payload=payload.encode()))
    if q.empty():
        return None
    seq, command, coord, prefix, t, p = q.get_nowait()
    names = {getattr(H.C, n): n for n in dir(H.C) if n.startswith("HANDLE_AWTRIX_")}
    return {"command": names.get(command, command), "prefix": prefix, "topic": t, "payload": p}


def record_all():
    return {
        "actions": {name: run_action_case(c) for name, c in ACTION_CASES.items()},
        "stats": {name: run_stats_case(*args) for name, args in STATS_CASES.items()},
        "topics": {t: run_topic_case(t) for t in MQTT_TOPIC_CASES},
    }


if __name__ == "__main__":
    os.makedirs(GOLDEN, exist_ok=True)
    result = record_all()
    with open(os.path.join(GOLDEN, "awtrix3_behaviour.json"), "w") as f:
        json.dump(result, f, indent=1, sort_keys=True)
        f.write("\n")
    print("actions:", len(result["actions"]), "stats:", len(result["stats"]), "topics:", len(result["topics"]))
