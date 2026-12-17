"""The plugin driving an AWTRIX NG clock, through the stand-in indigo harness."""
import json
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import indigo_harness as H  # noqa: E402
import record_golden  # noqa: E402
from regression_cases import ACTION_CASES  # noqa: E402

C = H.C
NG = "awtrix_ng"

# Documented NG command topics (suffix after {prefix}/cmd/) and the keys each accepts.
# Source: https://blueforcer.github.io/awtrix-ng/esp32/reference/ (mqtt, payload, settings, device).
APP_KEYS = {"text", "textCase", "font", "textColor", "textBlinkMs", "textFadeMs", "textAlign", "scroll",
            "textOffsetX", "textInFront", "icon", "iconMode", "iconOffsetX", "iconGap", "icons", "durationMs",
            "lifetimeMs", "lifetimeExpiry", "repeat", "backgroundColor", "barChart", "lineChart",
            "chartAutoscale", "chartColor", "progress", "progressColor", "progressTrackColor", "effect",
            "effectSpeed", "palette", "paletteBlend", "paletteSpan", "paletteSpeed", "overlay", "draw"}
NOTIFY_KEYS = (APP_KEYS - {"lifetimeMs", "lifetimeExpiry"}) | {"name", "hold", "stack", "wakeup", "sound"}
SETTINGS_KEYS = {"brightness", "autoBrightness", "appDurationMs", "transitionDurationMs", "transitionEffect",
                 "autoTransition", "uppercase", "useCelsius", "textColor", "volume", "scroll"}
JSON_TOPICS = {
    "display": {"power", "overlay"},
    "display/moodlight": {"brightness", "kelvin", "color"},
    "notify": NOTIFY_KEYS,
    "settings": SETTINGS_KEYS,
    "device/sleep": {"durationMs"},
    "audio/play": {"rtttl", "file", "track", "loop"},
}
EMPTY_OR_TEXT_TOPICS = ("notify/dismiss", "apps/next", "apps/previous", "apps/switch", "device/reboot")


def topic_rule(suffix):
    if suffix.startswith("apps/pushed/"):
        return APP_KEYS
    if suffix.startswith("indicators/") and suffix[-1] in "123":
        return {"color", "blinkMs", "fadeMs"}
    if suffix.startswith("apps/") and suffix.endswith("/enabled"):
        return "bool"
    if suffix in EMPTY_OR_TEXT_TOPICS:
        return "text"
    return JSON_TOPICS.get(suffix)


def run_ng_action(case):
    p = H.make_plugin()
    dev = H.FakeDevice(**case.get("dev_kwargs", {}))
    H.register_clock(p, dev)
    p.globals[C.AX_CLOCKS][dev.id][C.CLOCK_FIRMWARE] = NG
    action = H.FakeAction(case.get("props"), getattr(H.indigo.kDeviceAction, case.get("device_action", ""), None)
                          if case.get("device_action") else None, case.get("action_value"))
    with mock.patch.object(p.logger, "warning") as warning:
        getattr(p, case["handler"])(action, dev)
    return p.published, dev.state_updates, [c.args[0] for c in warning.call_args_list]


class EveryActionSendsOnlyDocumentedNgCommands(unittest.TestCase):
    """NG rejects a whole command for one unknown key, so check every recorded scenario."""

    def test_all_action_cases(self):
        prefix = f"{H.PREFIX}/cmd/"
        for name, case in ACTION_CASES.items():
            if case["handler"] == "action_send_raw_json":
                continue  # raw messages are the caller's own; translation is tested below
            published, _, _ = run_ng_action(case)
            for message in published:
                with self.subTest(case=name, topic=message["topic"]):
                    self.assertTrue(message["topic"].startswith(prefix))
                    rule = topic_rule(message["topic"][len(prefix):])
                    self.assertIsNotNone(rule, "undocumented NG command topic")
                    payload = message["payload"]
                    if rule == "bool":
                        self.assertIn(payload, ("true", "false"))
                    elif rule == "text":
                        self.assertFalse(payload.startswith("{"))
                    elif payload:
                        data = json.loads(payload)
                        if isinstance(data, dict):
                            self.assertLessEqual(set(data), rule)


class NgActions(unittest.TestCase):
    def test_roon_custom_app(self):
        published, _, warnings = run_ng_action(ACTION_CASES["custom_app_roon_style"])
        self.assertEqual(published, [{"topic": "awtrix_t/cmd/apps/pushed/roon_915383600",
                                      "payload": '{"text": "Guantanamera - James Last", "durationMs": 15000}'}])
        self.assertEqual(warnings, [])

    def test_app_name_ng_refuses_is_a_warning_not_a_traceback(self):
        published, _, warnings = run_ng_action(dict(handler="action_update_custom_app",
                                                    props={"appName": "x" * 40, "text": "hi"}))
        self.assertEqual(published, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("1-32 characters", warnings[0])

    def test_builtin_app_needs_no_reboot(self):
        published, states, _ = run_ng_action(dict(handler="action_set_builtin_app", props={
            "builtinApp": "BAT", "appEnabled": "false", "autoReboot": "true"}))
        self.assertEqual(published, [{"topic": "awtrix_t/cmd/apps/Battery/enabled", "payload": "false"}])
        self.assertEqual(states, [{"key": "appBatteryEnabled", "value": False, "uiValue": "Disabled"}])

    def test_energy_monitor_raw_json_is_translated(self):
        published, _, warnings = run_ng_action(ACTION_CASES["raw_energy_monitor"])
        self.assertEqual(len(published), 1)
        self.assertEqual(published[0]["topic"], "awtrix_t/cmd/apps/pushed/smappee")
        data = json.loads(published[0]["payload"])
        self.assertEqual(data["durationMs"], 12000)
        self.assertEqual(data["lifetimeMs"], 300000)
        self.assertEqual(data["text"][0], {"text": "Gross ", "color": "#FFFFFF"})
        self.assertEqual(warnings, [])

    def test_raw_json_dropped_keys_and_unknown_topics_warn(self):
        published, _, warnings = run_ng_action(dict(handler="action_send_raw_json", props={
            "topicSuffix": "custom/x", "payload": '{"text":"a","pos":2}'}))
        self.assertEqual(json.loads(published[0]["payload"]), {"text": "a"})
        self.assertIn("pos", warnings[0])
        published, _, warnings = run_ng_action(dict(handler="action_send_raw_json", props={
            "topicSuffix": "moodlight", "payload": "{}"}))
        self.assertEqual(published, [{"topic": "awtrix_t/moodlight", "payload": "{}"}])
        self.assertIn("ignores topic", warnings[0])
        published, _, warnings = run_ng_action(dict(handler="action_send_raw_json", props={
            "topicSuffix": "cmd/display", "payload": '{"power":false}'}))
        self.assertEqual(published, [{"topic": "awtrix_t/cmd/display", "payload": '{"power":false}'}])
        self.assertEqual(warnings, [])

    def test_transition_name_from_ng_menu(self):
        published, _, warnings = run_ng_action(dict(handler="action_update_settings", props={"TEFF": "Melt"}))
        self.assertEqual(published, [{"topic": "awtrix_t/cmd/settings", "payload": '{"transitionEffect": "Melt"}'}])
        self.assertEqual(warnings, [])

    def test_unknown_firmware_still_means_awtrix3(self):
        p = H.make_plugin()
        dev = H.FakeDevice()
        H.register_clock(p, dev)
        p.action_reboot(H.FakeAction(), dev)
        self.assertEqual(p.published, [{"topic": "awtrix_t/reboot", "payload": ""}])


class TransitionMenu(unittest.TestCase):
    def menu(self, firmware, cached=None):
        p = H.make_plugin()
        dev = H.FakeDevice()
        H.register_clock(p, dev)
        p.globals[C.AX_CLOCKS][dev.id][C.CLOCK_FIRMWARE] = firmware
        if cached is not None:
            p.globals[C.AX_CLOCKS][dev.id]["cached_transitions"] = cached
        return p.get_transition_list("", {}, "updateSettings", dev.id)

    def test_ng_clock_lists_its_own_names(self):
        caps = H.load_json(os.path.join(HERE, "fixtures", "awtrix_ng", "state_capabilities.json"))["payload"]
        menu = self.menu(NG, caps["transitions"])
        self.assertEqual(menu[0], ("unchanged", "-- No Change --"))
        self.assertIn(("Rain", "Rain"), menu)
        self.assertEqual(len(menu), 1 + 22)

    def test_awtrix3_or_unreported_ng_gets_numbered_list(self):
        for firmware, cached in (("awtrix3", ["Rain"]), (NG, None), ("", None)):
            menu = self.menu(firmware, cached)
            self.assertEqual(menu[1], ("0", "Random"))
            self.assertEqual(menu[-1], ("10", "Fade"))

    def test_unknown_device_still_gives_a_menu(self):
        p = H.make_plugin()
        self.assertEqual(p.get_transition_list("", {}, "", 0)[1], ("0", "Random"))


def ng_payload(name):
    return json.dumps(H.load_json(os.path.join(HERE, "fixtures", "awtrix_ng", name))["payload"])


class NgIncoming(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(H.awtrix_handler_module.urllib.request, "urlopen",
                                    side_effect=OSError("no network in tests"))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.h = H.make_awtrix_handler()
        self.dev = H.FakeDevice(address="")
        self.h.globals[C.AX_CLOCKS][self.dev.id] = {C.AWTRIX_PREFIX: H.PREFIX, C.AWTRIX_COORDINATOR_DEV_ID: 1}
        self.h.globals[C.AX_PREFIX_TO_DEV_ID][H.PREFIX] = self.dev.id
        H.indigo.devices[self.dev.id] = self.dev

    def states(self):
        return {u["key"]: u for u in self.dev.state_updates}

    def test_stats_detects_ng_and_reads_apps_over_http_once(self):
        body = json.dumps(H.load_json(os.path.join(HERE, "fixtures", "awtrix_ng", "http_apps.json"))["body"]).encode()
        urls = []

        def fake_urlopen(req, timeout=None):
            urls.append(req.full_url)
            return record_golden._FakeResponse(body)

        with mock.patch.object(H.awtrix_handler_module.urllib.request, "urlopen", fake_urlopen):
            self.h.handle_stats(H.PREFIX, ng_payload("state_device.json"), NG)
            self.h.handle_stats(H.PREFIX, ng_payload("state_device.json"), NG)
        self.assertEqual(urls, ["http://192.0.2.10/api/v1/apps"])  # once, NG route, not /api/settings
        for state in ("appTimeEnabled", "appDateEnabled", "appTemperatureEnabled", "appHumidityEnabled",
                      "appBatteryEnabled"):
            self.assertIs(self.states()[state]["value"], True, state)
        s = self.states()
        self.assertEqual(s["firmware"]["value"], "AWTRIX NG")
        self.assertEqual(s["status"]["value"], "connected")
        self.assertEqual(s["batteryLevel"]["value"], 21)
        self.assertEqual(s["brightnessLevel"]["value"], 47)  # 120/255
        self.assertEqual(s["wifiSignal"]["uiValue"], "-48 dBm")
        self.assertEqual(s["firmwareVersion"]["value"], "1.3.0")
        self.assertEqual(self.h.globals[C.AX_CLOCKS][self.dev.id][C.CLOCK_FIRMWARE], NG)
        self.assertEqual(set(self.dev.image_updates), {H.indigo.kStateImageSel.TimerOn})
        self.assertEqual(self.dev.props_replaced[0], {"address": "192.0.2.10", "version": "AWTRIX NG 1.3.0"})

    def test_apps_fetch_failure_is_a_warning(self):
        def failing(req, timeout=None):
            raise OSError("connection refused")
        with mock.patch.object(H.awtrix_handler_module.urllib.request, "urlopen", failing), \
                mock.patch.object(self.h.awtrixLogger, "warning") as warning:
            self.h.handle_stats(H.PREFIX, ng_payload("state_device.json"), NG)
        self.assertIn("/api/v1/apps", warning.call_args.args[0])
        self.assertEqual(self.states()["status"]["value"], "connected")

    def test_version_saved_only_when_it_changes(self):
        self.dev.address = "192.0.2.10"
        self.dev.pluginProps = {"address": "192.0.2.10", "version": "AWTRIX NG 1.3.0"}
        self.dev.version = "AWTRIX NG 1.3.0"
        self.h.handle_stats(H.PREFIX, ng_payload("state_device.json"), NG)
        self.assertEqual(self.dev.props_replaced, [])
        self.dev.version = "AWTRIX 3 0.98"  # clock reflashed
        self.h.handle_stats(H.PREFIX, ng_payload("state_device.json"), NG)
        self.assertEqual(self.dev.props_replaced, [{"address": "192.0.2.10", "version": "AWTRIX NG 1.3.0"}])

    def test_settings_and_capabilities(self):
        self.h.handle_ng_settings(H.PREFIX, ng_payload("state_settings.json"))
        self.assertEqual(self.states()["appDisplayTime"]["uiValue"], "7s")
        self.assertEqual(self.states()["volume"]["value"], 60)
        self.assertEqual(self.states()["transitionEffect"]["value"], "Rain")
        self.assertEqual(self.states()["autoBrightness"]["uiValue"], "Off")
        self.h.handle_ng_capabilities(H.PREFIX, ng_payload("state_capabilities.json"))
        self.assertEqual(len(self.h.globals[C.AX_CLOCKS][self.dev.id]["cached_transitions"]), 22)

    def test_availability_offline(self):
        self.h.handle_ng_availability(H.PREFIX, "online")
        self.assertEqual(self.dev.state_updates, [])
        with mock.patch.object(self.h.awtrixLogger, "warning") as warning:
            self.h.handle_ng_availability(H.PREFIX, "offline")
        self.assertEqual(self.states()["status"]["value"], "offline")
        warning.assert_called_once()

    def test_error_is_logged_as_warning(self):
        body = ('{"source":"mqtt","request":"awtrix_t/cmd/notify",'
                '"error":{"code":"invalidJson","message":"invalid JSON"}}')
        with mock.patch.object(self.h.awtrixLogger, "warning") as warning:
            self.h.handle_ng_error(H.PREFIX, body)
        self.assertIn("invalidJson: invalid JSON", warning.call_args.args[0])

    def test_topic_routing(self):
        self.assertEqual(record_golden.run_topic_case("awtrix_t/state/device")["command"], "HANDLE_NG_STATS")
        self.assertEqual(record_golden.run_topic_case("awtrix_t/state/buttons/left", "1")["payload"], "buttonLeft")
        self.assertEqual(record_golden.run_topic_case("awtrix_t/event/error")["command"], "HANDLE_NG_ERROR")
        self.assertIsNone(record_golden.run_topic_case("awtrix_t/cmd/notify"))


if __name__ == "__main__":
    unittest.main()
