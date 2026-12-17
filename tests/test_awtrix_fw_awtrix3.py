"""Unit tests for awtrix_fw.awtrix3. No Indigo, no MQTT client, no network."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "AWTRIX.indigoPlugin", "Contents", "Server Plugin"))

from awtrix_fw import Message, awtrix3 as fw  # noqa: E402

P = "awtrix_x"


def one(messages):
    assert len(messages) == 1, messages
    m = messages[0]
    assert isinstance(m, Message)
    return m.topic, (json.loads(m.payload) if m.payload.startswith("{") else m.payload)


class Builders(unittest.TestCase):
    def test_power_and_brightness(self):
        self.assertEqual(one(fw.power(P, True)), (f"{P}/power", {"power": True}))
        self.assertEqual(one(fw.power(P, 0)), (f"{P}/power", {"power": False}))
        self.assertEqual(one(fw.set_brightness(P, 127.9)), (f"{P}/settings", {"BRI": 127}))

    def test_notify_omits_empty_values(self):
        self.assertEqual(one(fw.notify(P, text="Hi")), (f"{P}/notify", {"text": "Hi"}))
        topic, payload = one(fw.notify(P, text="Hi", icon="1", color="#FFF", duration_s=3, sound="s", hold=True, rainbow=True))
        self.assertEqual(payload, {"text": "Hi", "icon": "1", "color": "#FFF", "duration": 3, "sound": "s",
                                   "hold": True, "rainbow": True})
        self.assertEqual(one(fw.dismiss_notification(P)), (f"{P}/notify/dismiss", ""))

    def test_custom_app(self):
        self.assertEqual(one(fw.custom_app(P, "a", text="x", lifetime_s=0, progress=-1, progress_color="#F00")),
                         (f"{P}/custom/a", {"text": "x"}))
        _, payload = one(fw.custom_app(P, "a", text="x", duration_s=12, lifetime_s=300, progress=0, progress_color="#F00"))
        self.assertEqual(payload, {"text": "x", "duration": 12, "lifetime": 300, "progress": 0, "progressC": "#F00"})
        self.assertEqual(one(fw.remove_custom_app(P, "a")), (f"{P}/custom/a", ""))

    def test_apps_navigation(self):
        self.assertEqual(one(fw.switch_app(P, "Time")), (f"{P}/switch", {"name": "Time"}))
        self.assertEqual(one(fw.next_app(P)), (f"{P}/nextapp", ""))
        self.assertEqual(one(fw.previous_app(P)), (f"{P}/previousapp", ""))

    def test_builtin_apps(self):
        for app, key in fw.BUILTIN_APP_KEYS.items():
            self.assertEqual(one(fw.set_builtin_app(P, app, False)), (f"{P}/settings", {key: False}))
        self.assertEqual(one(fw.set_builtin_app(P, "WEATHER", True)), (f"{P}/settings", {"WEATHER": True}))
        self.assertTrue(fw.BUILTIN_APP_CHANGE_NEEDS_REBOOT)

    def test_indicators(self):
        self.assertEqual(one(fw.set_indicator(P, 2, "#0F0", blink_ms=0, fade_ms=None)), (f"{P}/indicator2", {"color": "#0F0"}))
        self.assertEqual(one(fw.set_indicator(P, "1", "#0F0", blink_ms=500, fade_ms=200))[1],
                         {"color": "#0F0", "blink": 500, "fade": 200})
        self.assertEqual(one(fw.clear_indicator(P, 3)), (f"{P}/indicator3", {"color": "0"}))

    def test_sound_mood_device(self):
        self.assertEqual(one(fw.play_sound(P, "alarm")), (f"{P}/sound", {"sound": "alarm"}))
        self.assertEqual(one(fw.play_rtttl(P, "t:d=4:c")), (f"{P}/rtttl", "t:d=4:c"))
        self.assertEqual(one(fw.mood_light(P, 100, kelvin=2700, color="#FFF")), (f"{P}/moodlight", {"brightness": 100, "kelvin": 2700}))
        self.assertEqual(one(fw.mood_light(P, 100, color="#FFF")), (f"{P}/moodlight", {"brightness": 100, "color": "#FFF"}))
        self.assertEqual(one(fw.mood_light_off(P)), (f"{P}/moodlight", ""))
        self.assertEqual(one(fw.sleep(P, 60)), (f"{P}/sleep", {"sleep": 60}))
        self.assertEqual(one(fw.reboot(P)), (f"{P}/reboot", ""))
        self.assertEqual(one(fw.raw(P, "custom/x", '{"a":1}')), (f"{P}/custom/x", {"a": 1}))

    def test_settings(self):
        topic, payload = one(fw.update_settings(P, text_color="#FFF", app_duration_s=9, use_celsius=False))
        self.assertEqual(topic, f"{P}/settings")
        self.assertEqual(list(payload), ["ATIME", "CEL", "TCOL"])  # fixed emission order
        self.assertEqual(fw.update_settings(P), [])
        with self.assertRaises(ValueError):
            fw.update_settings(P, brightness=10)
        # a transition name (e.g. saved while the clock ran NG) maps back to the AWTRIX 3 number
        self.assertEqual(one(fw.update_settings(P, transition_effect="Zoom"))[1], {"TEFF": 3})
        with self.assertRaises(ValueError):
            fw.update_settings(P, transition_effect="Melt")


class Incoming(unittest.TestCase):
    def test_classify_topic(self):
        self.assertEqual(fw.classify_topic(f"{P}/stats", "{}"), (fw.STATS, P, "{}"))
        self.assertEqual(fw.classify_topic(f"{P}/stats/effects", "[]"), (fw.EFFECTS, P, "[]"))
        self.assertEqual(fw.classify_topic(f"{P}/stats/transitions", "[]"), (fw.TRANSITIONS, P, "[]"))
        self.assertEqual(fw.classify_topic(f"{P}/stats/loop", "{}"), (fw.LOOP, P, "{}"))
        self.assertEqual(fw.classify_topic(f"{P}/stats/buttonRight", "1"), (fw.BUTTON, P, "buttonRight"))
        for topic in (P, f"{P}/stats/currentApp", f"{P}/notify", f"{P}/state/device"):
            self.assertIsNone(fw.classify_topic(topic, ""), topic)

    def test_parse_stats_fixture(self):
        with open(os.path.join(HERE, "fixtures", "awtrix3", "stats.json")) as f:
            stats = json.load(f)["payload"]
        n = fw.parse_stats(stats)
        self.assertEqual(n["battery_percent"], 65)
        self.assertEqual(n["wifi_rssi"], -44)
        self.assertEqual(n["brightness_255"], 120)
        self.assertIs(n["matrix_on"], True)
        self.assertEqual(n["indicators"], {1: False, 2: False, 3: False})
        self.assertEqual(n["ip_address"], "192.0.2.10")
        self.assertNotIn("type", n)

    def test_parse_stats_indicator_rules_and_missing_keys(self):
        n = fw.parse_stats({"indicator1": {"color": [0, 0, 0]}, "indicator2": {"color": [9, 0, 0]}, "BRI": 5})
        self.assertEqual(n, {"brightness_255": 5, "indicators": {1: False, 2: True}})
        self.assertEqual(fw.parse_stats({}), {})

    def test_settings(self):
        self.assertEqual(fw.settings_url("192.0.2.10"), "http://192.0.2.10/api/settings")
        with open(os.path.join(HERE, "fixtures", "awtrix3", "http_settings.json")) as f:
            s = fw.parse_settings(json.load(f))
        self.assertEqual(s, {"builtin_apps": {"Time": True, "Date": False, "Temperature": False,
                                              "Humidity": False, "Battery": True},
                             "app_duration_s": 2, "volume": 16})


if __name__ == "__main__":
    unittest.main()
