"""Unit tests for clock_states (neutral clock data -> Indigo state updates)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "AWTRIX.indigoPlugin", "Contents", "Server Plugin"))

import clock_states as cs  # noqa: E402


class ClockStates(unittest.TestCase):
    def test_format_uptime(self):
        self.assertEqual(cs.format_uptime(59), "0m")
        self.assertEqual(cs.format_uptime(7904), "2h 11m")
        self.assertEqual(cs.format_uptime(90061), "1d 1h 1m")
        self.assertEqual(cs.format_uptime("x"), "x")

    def test_stats_to_states(self):
        states, warnings = cs.stats_to_states({"battery_percent": 65, "temperature_c": 21.4, "light_level": 0,
                                               "brightness_255": 255, "matrix_on": False, "indicators": {2: True}})
        self.assertEqual(warnings, [])
        self.assertEqual(states, [
            {"key": "batteryLevel", "value": 65, "uiValue": "65%"},
            {"key": "temperature", "value": 21.4, "uiValue": "21.4 C", "decimalPlaces": 1},
            {"key": "luxSensorEnabled", "value": False, "uiValue": "No"},
            {"key": "batteryLevel", "value": 65},
            {"key": "brightnessLevel", "value": 100, "uiValue": "100"},
            {"key": "onOffState", "value": False},
            {"key": "indicator2Active", "value": True, "uiValue": "Active"},
        ])

    def test_bad_brightness_is_a_warning(self):
        states, warnings = cs.stats_to_states({"brightness_255": "bright"})
        self.assertEqual(states, [])
        self.assertEqual(len(warnings), 1)

    def test_settings_to_states(self):
        self.assertEqual(cs.settings_to_states({"builtin_apps": {"Date": True}, "app_duration_s": 7, "volume": 3}), [
            {"key": "appDateEnabled", "value": True, "uiValue": "Enabled"},
            {"key": "appDisplayTime", "value": 7, "uiValue": "7s"},
            {"key": "volume", "value": 3, "uiValue": "3"},
        ])


    def test_ng_settings_to_states(self):
        states = cs.settings_to_states({"transition_effect": "Rain", "transition_speed_ms": 1000,
                                        "scroll_speed": 100, "auto_transition": True, "auto_brightness": False,
                                        "uppercase": True, "use_celsius": True, "text_color": "#FFFFFF"})
        self.assertEqual(states, [
            {"key": "transitionEffect", "value": "Rain", "uiValue": "Rain"},
            {"key": "transitionSpeed", "value": 1000, "uiValue": "1000 ms"},
            {"key": "scrollSpeed", "value": 100, "uiValue": "100%"},
            {"key": "autoTransition", "value": True, "uiValue": "On"},
            {"key": "autoBrightness", "value": False, "uiValue": "Off"},
            {"key": "uppercase", "value": True, "uiValue": "On"},
            {"key": "useCelsius", "value": True, "uiValue": "On"},
            {"key": "textColor", "value": "#FFFFFF", "uiValue": "#FFFFFF"},
        ])

    def test_every_state_written_is_declared_in_devices_xml(self):
        import xml.dom.minidom
        path = os.path.join(os.path.dirname(HERE), "AWTRIX.indigoPlugin", "Contents", "Server Plugin", "Devices.xml")
        declared = {e.getAttribute("id") for e in xml.dom.minidom.parse(path).getElementsByTagName("State")}
        written = {sid for _, sid, _ in cs._SETTINGS_STATES} | set(cs.BUILTIN_APP_STATES.values()) \
            | {sid for _, sid, _ in cs._STATS_STATES} | {"appDisplayTime", "volume", "firmware", "brightnessLevel",
                                                         "onOffState", "status", "lastStatsTime", "lastButtonPress"}
        written -= {"brightnessLevel", "onOffState"}  # dimmer built-ins, not declared
        self.assertEqual(written - declared, set())


if __name__ == "__main__":
    unittest.main()
