"""Scenarios that pin the plugin's AWTRIX 3 behaviour.

Each action case runs one plugin action handler with the given props through the
Indigo stand-in harness. `record_golden.py` runs them against the code as it was
before the firmware refactor and stores the results in golden/; the regression
tests run them again and must match exactly.
"""
import json

ACTION_CASES = {
    # --- dimmer device actions ---
    "turn_on": dict(handler="action_control_device", device_action="TurnOn"),
    "turn_off": dict(handler="action_control_device", device_action="TurnOff"),
    "toggle_from_on": dict(handler="action_control_device", device_action="Toggle", dev_kwargs={"on_state": True}),
    "toggle_from_off": dict(handler="action_control_device", device_action="Toggle", dev_kwargs={"on_state": False}),
    "set_brightness_50": dict(handler="action_control_device", device_action="SetBrightness", action_value=50),
    "set_brightness_33": dict(handler="action_control_device", device_action="SetBrightness", action_value=33),
    "brighten_by_20": dict(handler="action_control_device", device_action="BrightenBy", action_value=20, dev_kwargs={"brightness": 50}),
    "brighten_past_100": dict(handler="action_control_device", device_action="BrightenBy", action_value=80, dev_kwargs={"brightness": 50}),
    "dim_by_30": dict(handler="action_control_device", device_action="DimBy", action_value=30, dev_kwargs={"brightness": 50}),
    "dim_past_0": dict(handler="action_control_device", device_action="DimBy", action_value=80, dev_kwargs={"brightness": 50}),
    # --- notifications ---
    "notify_full": dict(handler="action_send_notification", props={
        "text": "Hello", "icon": "1234", "color": "#FF0000", "duration": "10", "sound": "beep",
        "hold": True, "rainbow": True}),
    "notify_minimal": dict(handler="action_send_notification", props={"text": "Hi"}),
    "notify_bad_duration": dict(handler="action_send_notification", props={"text": "Hi", "duration": "abc"}),
    "notify_flags_false": dict(handler="action_send_notification", props={"text": "Hi", "hold": False, "rainbow": False}),
    "dismiss_notification": dict(handler="action_dismiss_notification"),
    "navigate_next": dict(handler="action_navigate_app", props={"direction": "next"}),
    "navigate_previous": dict(handler="action_navigate_app", props={"direction": "previous"}),
    # --- custom apps ---
    "custom_app_full": dict(handler="action_update_custom_app", props={
        "appName": "my app", "text": "Temp 21C", "icon": "2056", "color": "#00FF00", "duration": "8",
        "lifetime": "120", "rainbow": True, "noScroll": True, "progress": "40", "progressC": "#0000FF"}),
    "custom_app_minimal": dict(handler="action_update_custom_app", props={"appName": "simple", "text": "x"}),
    "custom_app_lifetime_zero": dict(handler="action_update_custom_app", props={"appName": "a", "text": "x", "lifetime": "0"}),
    "custom_app_bad_numbers": dict(handler="action_update_custom_app", props={
        "appName": "a", "text": "x", "duration": "long", "lifetime": "forever", "progress": "half"}),
    "custom_app_progress_off_color_ignored": dict(handler="action_update_custom_app", props={
        "appName": "a", "text": "x", "progress": "-1", "progressC": "#FFFFFF"}),
    "custom_app_no_name": dict(handler="action_update_custom_app", props={"appName": "  ", "text": "x"}),
    "custom_app_roon_style": dict(handler="action_update_custom_app", props={
        "appName": "roon_915383600", "text": "Guantanamera - James Last", "duration": "15"}),
    "remove_custom_app": dict(handler="action_remove_custom_app", props={"appName": "my app"}),
    "remove_custom_app_no_name": dict(handler="action_remove_custom_app", props={"appName": ""}),
    # --- indicators ---
    "indicator_full": dict(handler="action_set_indicator", props={"indicatorNumber": "2", "color": "#00FF00", "blink": "500", "fade": "300"}),
    "indicator_default_colour": dict(handler="action_set_indicator", props={"indicatorNumber": "1"}),
    "indicator_zero_blink_fade": dict(handler="action_set_indicator", props={"indicatorNumber": "3", "color": "#123456", "blink": "0", "fade": "x"}),
    "clear_indicator": dict(handler="action_clear_indicator", props={"indicatorNumber": "3"}),
    # --- apps, sound ---
    "switch_app": dict(handler="action_switch_app", props={"appName": "Time"}),
    "switch_app_empty": dict(handler="action_switch_app", props={"appName": ""}),
    "sound_file": dict(handler="action_play_sound", props={"soundType": "file", "sound": "alarm"}),
    "sound_rtttl": dict(handler="action_play_sound", props={"soundType": "rtttl", "sound": "test:d=4,o=5,b=100:c"}),
    "sound_empty": dict(handler="action_play_sound", props={"soundType": "file", "sound": ""}),
    # --- mood light ---
    "mood_off": dict(handler="action_set_mood_light", props={"moodMode": "off"}),
    "mood_colour": dict(handler="action_set_mood_light", props={"moodMode": "color", "brightness": "100", "moodColor": "#FF8800"}),
    "mood_kelvin": dict(handler="action_set_mood_light", props={"moodMode": "kelvin", "brightness": "300", "kelvin": "2700"}),
    "mood_bad_numbers": dict(handler="action_set_mood_light", props={"moodMode": "kelvin", "brightness": "dim", "kelvin": "warm"}),
    "mood_colour_empty": dict(handler="action_set_mood_light", props={"moodMode": "color", "brightness": "-5", "moodColor": ""}),
    # --- settings ---
    "settings_all": dict(handler="action_update_settings", props={
        "ATIME": "9", "TSPEED": "400", "SSPEED": "80", "VOL": "20", "TEFF": "3",
        "ATRANS": "true", "UPPERCASE": "false", "ABRI": "true", "CEL": "false", "TCOL": "#FFFFFF"}),
    "settings_teff_only": dict(handler="action_update_settings", props={"TEFF": "0"}),
    "settings_invalid_int": dict(handler="action_update_settings", props={"ATIME": "abc", "VOL": "5"}),
    "settings_nothing": dict(handler="action_update_settings", props={"TEFF": "unchanged", "ATRANS": "unchanged"}),
    # --- sleep, built-in apps, reboot ---
    "sleep_60": dict(handler="action_sleep", props={"sleepSeconds": "60"}),
    "sleep_zero": dict(handler="action_sleep", props={"sleepSeconds": "0"}),
    "sleep_bad": dict(handler="action_sleep", props={"sleepSeconds": "soon"}),
    "builtin_time_on": dict(handler="action_set_builtin_app", props={"builtinApp": "TIM", "appEnabled": "true"}),
    "builtin_battery_off_reboot": dict(handler="action_set_builtin_app", props={"builtinApp": "BAT", "appEnabled": "false", "autoReboot": "true"}),
    "builtin_date_reboot_bool": dict(handler="action_set_builtin_app", props={"builtinApp": "DAT", "appEnabled": "true", "autoReboot": True}),
    "reboot": dict(handler="action_reboot"),
    # --- raw JSON ---
    "raw_energy_monitor": dict(handler="action_send_raw_json", props={
        "topicSuffix": "custom/smappee",
        "payload": json.dumps({"text": [{"t": "Gross ", "c": "FFFFFF"}, {"t": "474W", "c": "00FFFF"},
                                        {"t": "  Solar ", "c": "FFFFFF"}, {"t": "49W", "c": "FFFF00"},
                                        {"t": "  Net ", "c": "FFFFFF"}, {"t": "425W", "c": "FF8C00"}],
                               "duration": 12, "lifetime": 300})}),
    "raw_empty_payload": dict(handler="action_send_raw_json", props={"topicSuffix": "notify/dismiss", "payload": ""}),
    "raw_invalid_json": dict(handler="action_send_raw_json", props={"topicSuffix": "notify", "payload": "{bad"}),
    "raw_no_suffix": dict(handler="action_send_raw_json", props={"topicSuffix": " ", "payload": "{}"}),
}

# Topics as seen by mqttHandler.handle_message (prefix awtrix_t)
MQTT_TOPIC_CASES = [
    "awtrix_t/stats",
    "awtrix_t/stats/effects",
    "awtrix_t/stats/transitions",
    "awtrix_t/stats/loop",
    "awtrix_t/stats/buttonLeft",
    "awtrix_t/stats/buttonSelect",
    "awtrix_t/stats/currentApp",
    "awtrix_t/notify",
    "awtrix_t",
    "awtrix_t/state/device",
]
