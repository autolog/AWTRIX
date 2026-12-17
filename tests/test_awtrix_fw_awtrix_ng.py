"""Unit tests for awtrix_fw.awtrix_ng and the package-level helpers. No Indigo, no network."""
import inspect
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "AWTRIX.indigoPlugin", "Contents", "Server Plugin"))

import awtrix_fw  # noqa: E402
from awtrix_fw import Message, awtrix3, awtrix_ng as ng  # noqa: E402

P = "awtrix_x"
NG_FIXTURES = os.path.join(HERE, "fixtures", "awtrix_ng")


def fixture(name):
    with open(os.path.join(NG_FIXTURES, name)) as f:
        return json.load(f)


def one(messages):
    assert len(messages) == 1, messages
    m = messages[0]
    assert isinstance(m, Message)
    payload = m.payload
    if payload.startswith("{") or payload.startswith('"'):
        payload = json.loads(payload)
    return m.topic, payload


BUILDERS = ("power", "set_brightness", "mood_light", "mood_light_off", "notify", "dismiss_notification",
            "custom_app", "remove_custom_app", "switch_app", "next_app", "previous_app", "set_builtin_app",
            "set_indicator", "clear_indicator", "play_sound", "play_rtttl", "update_settings", "sleep",
            "reboot", "raw")
PARSERS = ("classify_topic", "parse_stats", "parse_settings")


class SameInterfaceAsAwtrix3(unittest.TestCase):
    def test_builders_and_parsers_match(self):
        for name in BUILDERS + PARSERS:
            with self.subTest(name=name):
                self.assertEqual(inspect.signature(getattr(ng, name)), inspect.signature(getattr(awtrix3, name)))
        for attr in ("NAME", "BUILTIN_APP_CHANGE_NEEDS_REBOOT"):
            self.assertTrue(hasattr(ng, attr))


class Builders(unittest.TestCase):
    def test_display(self):
        self.assertEqual(one(ng.power(P, True)), (f"{P}/cmd/display", {"power": True}))
        self.assertEqual(one(ng.set_brightness(P, 84)), (f"{P}/cmd/settings", {"brightness": 84}))
        self.assertEqual(one(ng.mood_light(P, 100, kelvin=2700, color="#FFF")),
                         (f"{P}/cmd/display/moodlight", {"brightness": 100, "kelvin": 2700}))
        self.assertEqual(one(ng.mood_light(P, 90, color="#3366FF")),
                         (f"{P}/cmd/display/moodlight", {"brightness": 90, "color": "#3366FF"}))
        self.assertEqual(one(ng.mood_light_off(P)), (f"{P}/cmd/display/moodlight", ""))

    def test_notify(self):
        self.assertEqual(one(ng.notify(P, text="Doorbell", color="#FF0000", duration_s=10)),
                         (f"{P}/cmd/notify", {"text": "Doorbell", "textColor": "#FF0000", "durationMs": 10000}))
        _, payload = one(ng.notify(P, text="x", color="#FF0000", sound="ding", hold=True, rainbow=True))
        self.assertEqual(payload, {"text": "x", "textColor": "palette", "palette": "Rainbow", "sound": "ding",
                                   "hold": True})
        self.assertEqual(one(ng.dismiss_notification(P)), (f"{P}/cmd/notify/dismiss", ""))

    def test_custom_app(self):
        _, payload = one(ng.custom_app(P, "roon_1", text="x", duration_s=15, lifetime_s=300, no_scroll=True,
                                       progress=40, progress_color="#00FF00"))
        self.assertEqual(payload, {"text": "x", "durationMs": 15000, "lifetimeMs": 300000, "scroll": "static",
                                   "progress": 40, "progressColor": "#00FF00"})
        self.assertEqual(one(ng.custom_app(P, "a", text="x", lifetime_s=0, progress=-1))[1], {"text": "x"})
        self.assertEqual(one(ng.remove_custom_app(P, "roon_1")), (f"{P}/cmd/apps/pushed/roon_1", ""))

    def test_custom_app_names_ng_would_refuse(self):
        for bad in ("", "my app", "a" * 33, "café", "a/b"):
            with self.subTest(name=bad), self.assertRaises(ValueError):
                ng.custom_app(P, bad, text="x")
        with self.assertRaises(ValueError):
            ng.remove_custom_app(P, "my app")
        ng.custom_app(P, "A-z_09" + "x" * 26, text="ok")  # 32 chars allowed

    def test_apps(self):
        self.assertEqual(one(ng.switch_app(P, "Time")), (f"{P}/cmd/apps/switch", "Time"))
        self.assertEqual(one(ng.next_app(P)), (f"{P}/cmd/apps/next", ""))
        self.assertEqual(one(ng.previous_app(P)), (f"{P}/cmd/apps/previous", ""))
        self.assertEqual(one(ng.set_builtin_app(P, "Battery", False)), (f"{P}/cmd/apps/Battery/enabled", "false"))
        self.assertEqual(one(ng.set_builtin_app(P, "Time", True)), (f"{P}/cmd/apps/Time/enabled", "true"))
        self.assertFalse(ng.BUILTIN_APP_CHANGE_NEEDS_REBOOT)

    def test_indicators_sound_device(self):
        self.assertEqual(one(ng.set_indicator(P, 1, "#FF0000", blink_ms=500, fade_ms=0)),
                         (f"{P}/cmd/indicators/1", {"color": "#FF0000", "blinkMs": 500}))
        self.assertEqual(one(ng.clear_indicator(P, "3")), (f"{P}/cmd/indicators/3", ""))
        self.assertEqual(one(ng.play_sound(P, "ding")), (f"{P}/cmd/audio/play", "ding"))
        self.assertEqual(ng.play_sound(P, "ding")[0].payload, '"ding"')  # a JSON string
        self.assertEqual(one(ng.play_rtttl(P, "two:d=4,o=5,b=200:c,e")),
                         (f"{P}/cmd/audio/play", {"rtttl": "two:d=4,o=5,b=200:c,e"}))
        self.assertEqual(one(ng.sleep(P, 60)), (f"{P}/cmd/device/sleep", {"durationMs": 60000}))
        self.assertEqual(one(ng.reboot(P)), (f"{P}/cmd/device/reboot", ""))

    def test_settings(self):
        _, payload = one(ng.update_settings(P, app_duration_s=9, transition_speed_ms=400, scroll_speed=80,
                                            volume=50, transition_effect=3, auto_transition=False,
                                            uppercase=True, auto_brightness=False, use_celsius=True,
                                            text_color="#FFFFFF"))
        self.assertEqual(payload, {"appDurationMs": 9000, "transitionDurationMs": 400, "scroll": {"speed": 80},
                                   "volume": 50, "transitionEffect": "Zoom", "autoTransition": False,
                                   "uppercase": True, "autoBrightness": False, "useCelsius": True,
                                   "textColor": "#FFFFFF"})
        self.assertEqual(one(ng.update_settings(P, transition_effect="Rain"))[1], {"transitionEffect": "Rain"})
        self.assertEqual(ng.update_settings(P), [])
        with self.assertRaises(ValueError):
            ng.update_settings(P, transition_effect=99)
        with self.assertRaises(ValueError):
            ng.update_settings(P, brightness=10)

    def test_transition_numbers_match_ng_names(self):
        ng_names = fixture("state_capabilities.json")["payload"]["transitions"]
        self.assertEqual(list(ng.TRANSITION_NAMES), ng_names[:len(ng.TRANSITION_NAMES)])


ENERGY_MONITOR = json.dumps({"text": [{"t": "Gross ", "c": "FFFFFF"}, {"t": "474W", "c": "00FFFF"}],
                             "duration": 12, "lifetime": 300})


class TranslateAwtrix3Raw(unittest.TestCase):
    def test_energy_monitor_custom_app(self):
        suffix, payload, dropped = ng.translate_awtrix3_raw("custom/smappee", ENERGY_MONITOR)
        self.assertEqual(suffix, "cmd/apps/pushed/smappee")
        self.assertEqual(json.loads(payload), {
            "text": [{"text": "Gross ", "color": "#FFFFFF"}, {"text": "474W", "color": "#00FFFF"}],
            "durationMs": 12000, "lifetimeMs": 300000})
        self.assertEqual(dropped, [])

    def test_notify_and_unknown_keys(self):
        suffix, payload, dropped = ng.translate_awtrix3_raw(
            "notify", json.dumps({"text": "x", "hold": True, "rtttl": "a:d=4:c", "save": True, "lifetime": 5}))
        self.assertEqual(suffix, "cmd/notify")
        self.assertEqual(json.loads(payload), {"text": "x", "hold": True, "sound": {"rtttl": "a:d=4:c"}})
        self.assertEqual(sorted(dropped), ["lifetime", "save"])  # lifetime is pushed-apps only

    def test_delete_and_unknown_suffix(self):
        self.assertEqual(ng.translate_awtrix3_raw("custom/smappee", ""), ("cmd/apps/pushed/smappee", "", []))
        self.assertIsNone(ng.translate_awtrix3_raw("moodlight", "{}"))
        with self.assertRaises(ValueError):
            ng.translate_awtrix3_raw("custom/bad name", "{}")


class Incoming(unittest.TestCase):
    def test_classify_recorded_topics(self):
        expected = {"state_device.json": ng.STATS, "state_settings.json": ng.SETTINGS,
                    "state_capabilities.json": ng.CAPABILITIES, "availability.json": ng.AVAILABILITY,
                    "state_prefix.json": None, "state_apps_active.json": None, "state_audio.json": None}
        for name, kind in expected.items():
            fx = fixture(name)
            payload = fx["payload"] if isinstance(fx["payload"], str) else json.dumps(fx["payload"])
            result = ng.classify_topic(fx["topic"], payload)
            with self.subTest(fixture=name):
                self.assertEqual(result[0] if result else None, kind)
                if result:
                    self.assertEqual(result[1], "awtrix_a")

    def test_classify_buttons_errors_results_and_echoes(self):
        self.assertEqual(ng.classify_topic(f"{P}/state/buttons/select", "1"), (ng.BUTTON, P, "buttonSelect"))
        self.assertIsNone(ng.classify_topic(f"{P}/state/buttons/select", "0"))  # release
        self.assertIsNone(ng.classify_topic(f"{P}/state/buttons/other", "1"))
        self.assertEqual(ng.classify_topic(f"{P}/event/error", "{}"), (ng.ERROR, P, "{}"))
        self.assertEqual(ng.classify_topic(f"{P}/cmd/apps/pushed/x/result", "{}"), (ng.RESULT, P, "{}"))
        for echo in (f"{P}/cmd/notify", f"{P}/cmd/apps/pushed/x", f"{P}/stats", P):
            self.assertIsNone(ng.classify_topic(echo, ""), echo)

    def test_parse_stats_fixture(self):
        stats = fixture("state_device.json")["payload"]
        self.assertTrue(ng.is_ng_stats(stats))
        self.assertFalse(ng.is_ng_stats({"version": "0.98"}))
        self.assertEqual(ng.parse_stats(stats), {
            "battery_percent": 21, "battery_raw_mv": 2086, "temperature_c": 24.6, "humidity": 39.7,
            "light_level": 31, "ldr_raw": 1270, "wifi_rssi": -48, "free_ram_bytes": 129984,
            "uptime_s": 290, "firmware_version": "1.3.0", "uid": "000000000000", "current_app": "Time",
            "message_count": 0, "brightness_255": 120, "matrix_on": True,
            "indicators": {1: False, 2: False, 3: False}, "ip_address": "192.0.2.10"})

    def test_parse_stats_gives_same_keys_as_awtrix3(self):
        with open(os.path.join(HERE, "fixtures", "awtrix3", "stats.json")) as f:
            a3 = awtrix3.parse_stats(json.load(f)["payload"])
        self.assertEqual(set(ng.parse_stats(fixture("state_device.json")["payload"])), set(a3))

    def test_parse_settings_and_capabilities(self):
        self.assertEqual(ng.parse_settings(fixture("state_settings.json")["payload"]), {
            "app_duration_s": 7, "volume": 60, "transition_effect": "Rain", "transition_speed_ms": 1000,
            "auto_transition": True, "auto_brightness": False, "uppercase": True, "use_celsius": True,
            "text_color": "#FFFFFF", "scroll_speed": 100})
        self.assertEqual(ng.parse_settings({"appDurationMs": 7500}), {"app_duration_s": 7.5})
        caps = ng.parse_capabilities(fixture("state_capabilities.json")["payload"])
        self.assertEqual(len(caps["effects"]), 19)
        self.assertEqual(caps["transitions"][:2], ["Random", "Slide"])

    def test_apps_over_http(self):
        self.assertEqual(ng.apps_url("192.0.2.10"), "http://192.0.2.10/api/v1/apps")
        body = fixture("http_apps.json")["body"]
        self.assertEqual(ng.parse_apps(body), {"builtin_apps": {
            "Time": True, "Date": True, "Temperature": True, "Humidity": True, "Battery": True}})
        body = [{"name": "Time", "enabled": False, "origin": "builtin", "present": True},
                {"name": "Humidity", "enabled": False, "origin": "builtin", "present": False},  # no sensor
                {"name": "weather", "enabled": True, "origin": "pushed", "present": True}]
        self.assertEqual(ng.parse_apps(body), {"builtin_apps": {"Time": False}})
        self.assertEqual(ng.parse_apps([]), {})
        self.assertEqual(ng.parse_apps({"unexpected": 1}), {})

    def test_errors(self):
        self.assertIsNone(ng.parse_error('{"ok":true}'))
        err = ng.parse_error('{"source":"mqtt","request":"awtrix_a/cmd/notify",'
                             '"error":{"code":"validationFailed","message":"out of range","field":"brightness"}}')
        self.assertEqual(err, {"request": "awtrix_a/cmd/notify", "code": "validationFailed",
                               "message": "out of range", "field": "brightness"})
        self.assertEqual(ng.format_error(err),
                         "validationFailed: out of range (field 'brightness') [request awtrix_a/cmd/notify]")
        self.assertEqual(ng.parse_error('{"ok":false,"error":{"code":"notFound","message":"not found"}}')["code"],
                         "notFound")
        self.assertEqual(ng.parse_error("garbage")["code"], "unparsed")


class Package(unittest.TestCase):
    def test_module_for(self):
        self.assertIs(awtrix_fw.module_for("awtrix_ng"), ng)
        self.assertIs(awtrix_fw.module_for("awtrix3"), awtrix3)
        self.assertIs(awtrix_fw.module_for(""), awtrix3)
        self.assertIs(awtrix_fw.module_for(None), awtrix3)

    def test_classify_either_firmware(self):
        self.assertEqual(awtrix_fw.classify_topic(f"{P}/stats", "{}"), ("awtrix3", "stats", P, "{}"))
        self.assertEqual(awtrix_fw.classify_topic(f"{P}/state/device", "{}"), ("awtrix_ng", "stats", P, "{}"))
        self.assertIsNone(awtrix_fw.classify_topic(f"{P}/cmd/notify", "{}"))


if __name__ == "__main__":
    unittest.main()
