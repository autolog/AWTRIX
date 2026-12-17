"""Map neutral clock data (from awtrix_fw) to Indigo clock-device state updates.

Pure functions: they return the key/value lists the plugin passes to
updateStatesOnServer, so they can be tested without Indigo.
"""

# Neutral stats key -> (Indigo state id, ui formatter)
_STATS_STATES = (
    ("battery_percent", "batteryLevel", lambda v: f"{v}%"),
    ("battery_raw_mv", "batteryRaw", lambda v: f"{v} mV"),
    ("temperature_c", "temperature", lambda v: f"{v} C"),
    ("humidity", "humidity", lambda v: f"{v}%"),
    ("light_level", "luxSensorEnabled", None),  # stored as a bool: Yes/No
    ("ldr_raw", "ldrRaw", str),
    ("wifi_rssi", "wifiSignal", lambda v: f"{v} dBm"),
    ("free_ram_bytes", "freeRam", str),
    ("uptime_s", "uptime", None),  # formatted by format_uptime
    ("firmware_version", "firmwareVersion", str),
    ("uid", "uid", str),
    ("current_app", "currentApp", str),
    ("message_count", "messageCount", str),
)

def _on_off(value):
    return "On" if value else "Off"


# Neutral setting -> (Indigo state id, ui formatter); appDisplayTime and volume handled separately
_SETTINGS_STATES = (
    ("transition_effect", "transitionEffect", str),
    ("transition_speed_ms", "transitionSpeed", lambda v: f"{v} ms"),
    ("scroll_speed", "scrollSpeed", lambda v: f"{v}%"),
    ("auto_transition", "autoTransition", _on_off),
    ("auto_brightness", "autoBrightness", _on_off),
    ("uppercase", "uppercase", _on_off),
    ("use_celsius", "useCelsius", _on_off),
    ("text_color", "textColor", str),
)

BUILTIN_APP_STATES = {
    "Time": "appTimeEnabled",
    "Date": "appDateEnabled",
    "Temperature": "appTemperatureEnabled",
    "Humidity": "appHumidityEnabled",
    "Battery": "appBatteryEnabled",
}


def format_uptime(uptime_seconds):
    """Format uptime seconds into a human-readable string."""
    try:
        days = uptime_seconds // 86400
        hours = (uptime_seconds % 86400) // 3600
        minutes = (uptime_seconds % 3600) // 60
        if days > 0:
            return f"{days}d {hours}h {minutes}m"
        elif hours > 0:
            return f"{hours}h {minutes}m"
        else:
            return f"{minutes}m"
    except (TypeError, ValueError):
        return str(uptime_seconds)


def stats_to_states(stats):
    """Neutral stats -> (key_value_list, warnings).

    Covers everything except lastStatsTime, settings-derived states and status,
    which the caller adds around this list.
    """
    states = []
    warnings = []
    for neutral, state_id, fmt in _STATS_STATES:
        if neutral not in stats:
            continue
        value = stats[neutral]
        if neutral == "light_level":
            value = bool(value)
            ui_value = "Yes" if value else "No"
        elif neutral == "uptime_s":
            ui_value = format_uptime(value)
        else:
            ui_value = fmt(value)
        entry = {"key": state_id, "value": value, "uiValue": ui_value}
        if isinstance(value, float):
            entry["decimalPlaces"] = 1
        states.append(entry)

    if "battery_percent" in stats:
        states.append({"key": "batteryLevel", "value": stats["battery_percent"]})

    if "brightness_255" in stats:
        bri = stats["brightness_255"]
        try:
            level = round((int(bri) * 100) / 255)
            states.append({"key": "brightnessLevel", "value": level, "uiValue": str(level)})
        except (ValueError, TypeError):
            warnings.append(f"Invalid brightness value in stats: {bri}")

    if "matrix_on" in stats:
        states.append({"key": "onOffState", "value": stats["matrix_on"]})

    for number, active in stats.get("indicators", {}).items():
        states.append({"key": f"indicator{number}Active", "value": active, "uiValue": "Active" if active else "Off"})

    return states, warnings


def settings_to_states(settings):
    """Neutral settings (builtin_apps, app_duration_s, volume) -> key_value_list."""
    states = []
    for app, enabled in settings.get("builtin_apps", {}).items():
        state_id = BUILTIN_APP_STATES.get(app)
        if state_id:
            states.append({"key": state_id, "value": enabled, "uiValue": "Enabled" if enabled else "Disabled"})
    if "app_duration_s" in settings:
        atime = settings["app_duration_s"]
        states.append({"key": "appDisplayTime", "value": atime, "uiValue": f"{atime}s"})
    if "volume" in settings:
        vol = settings["volume"]
        states.append({"key": "volume", "value": vol, "uiValue": str(vol)})
    for neutral, state_id, fmt in _SETTINGS_STATES:
        if neutral in settings and settings[neutral] is not None:
            value = settings[neutral]
            states.append({"key": state_id, "value": value, "uiValue": fmt(value)})
    return states
