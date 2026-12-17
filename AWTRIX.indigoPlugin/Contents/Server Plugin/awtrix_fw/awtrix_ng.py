"""AWTRIX NG firmware: outgoing messages and incoming topic/stats/settings parsing.

Same function names and arguments as awtrix3, so the caller can switch module per
clock. Differences handled here: commands live under {prefix}/cmd/..., keys are
camelCase, durations are milliseconds, and NG rejects a whole payload (no change at
all) if it contains a single unknown key, so builders only ever emit documented keys.

Source: https://blueforcer.github.io/awtrix-ng/esp32/reference/ (mqtt, payload,
settings, device, errors) and a capture from NG 1.3.0. See docs/AWTRIX3_vs_NG.md.
"""
import json
import re

from .message import Message, to_json
from . import awtrix3

NAME = "AWTRIX NG"

BUILTIN_APPS = ("Time", "Date", "Temperature", "Humidity", "Battery")
# cmd/apps/<name>/enabled takes effect without a reboot (the docs mention no reboot)
BUILTIN_APP_CHANGE_NEEDS_REBOOT = False

# Pushed-app names the firmware accepts
APP_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,32}$")

# AWTRIX 3 numbered transition effects, in AWTRIX 3 order; NG takes the name.
# (NG's own list, in state/capabilities, starts with these same names in this order.)
TRANSITION_NAMES = awtrix3.TRANSITION_NAMES


def _cmd(prefix, suffix):
    return f"{prefix}/cmd/{suffix}"


def _ms(seconds):
    return int(round(seconds * 1000))


def _check_app_name(name):
    if not APP_NAME_PATTERN.match(name or ""):
        raise ValueError(f'AWTRIX NG app names must be 1-32 characters of A-Z a-z 0-9 _ - (got "{name}")')


def _rainbow(payload):
    payload["palette"] = "Rainbow"
    payload["textColor"] = "palette"


# --------------------------------------------------------------------------- display

def power(prefix, on):
    return [Message(_cmd(prefix, "display"), to_json({"power": bool(on)}))]


def set_brightness(prefix, brightness_255):
    # NG sets brightness through settings (0-255); ignored while autoBrightness is on
    return [Message(_cmd(prefix, "settings"), to_json({"brightness": int(brightness_255)}))]


def mood_light(prefix, brightness, color=None, kelvin=None):
    payload = {"brightness": brightness}
    if kelvin is not None:
        payload["kelvin"] = kelvin
    elif color:
        payload["color"] = color
    return [Message(_cmd(prefix, "display/moodlight"), to_json(payload))]


def mood_light_off(prefix):
    return [Message(_cmd(prefix, "display/moodlight"), "")]


# --------------------------------------------------------------------------- notifications

def notify(prefix, text=None, icon=None, color=None, duration_s=None, sound=None, hold=False, rainbow=False):
    payload = {}
    if text:
        payload["text"] = text
    if icon:
        payload["icon"] = icon
    if color:
        payload["textColor"] = color
    if duration_s is not None:
        payload["durationMs"] = _ms(duration_s)
    if sound:
        payload["sound"] = sound
    if hold:
        payload["hold"] = True
    if rainbow:
        _rainbow(payload)
    return [Message(_cmd(prefix, "notify"), to_json(payload))]


def dismiss_notification(prefix):
    return [Message(_cmd(prefix, "notify/dismiss"), "")]


# --------------------------------------------------------------------------- apps

def custom_app(prefix, name, text=None, icon=None, color=None, duration_s=None, lifetime_s=None,
               rainbow=False, no_scroll=False, progress=None, progress_color=None):
    """Create or replace a pushed app. Raises ValueError for a name NG would refuse.

    Note: NG pushed apps do not survive a clock reboot.
    """
    _check_app_name(name)
    payload = {}
    if text:
        payload["text"] = text
    if icon:
        payload["icon"] = icon
    if color:
        payload["textColor"] = color
    if duration_s is not None:
        payload["durationMs"] = _ms(duration_s)
    if lifetime_s is not None and lifetime_s > 0:
        payload["lifetimeMs"] = _ms(lifetime_s)
    if rainbow:
        _rainbow(payload)
    if no_scroll:
        payload["scroll"] = "static"
    if progress is not None and progress >= 0:
        payload["progress"] = progress
        if progress_color:
            payload["progressColor"] = progress_color
    return [Message(_cmd(prefix, f"apps/pushed/{name}"), to_json(payload))]


def remove_custom_app(prefix, name):
    _check_app_name(name)
    return [Message(_cmd(prefix, f"apps/pushed/{name}"), "")]


def switch_app(prefix, name):
    return [Message(_cmd(prefix, "apps/switch"), name)]


def next_app(prefix):
    return [Message(_cmd(prefix, "apps/next"), "")]


def previous_app(prefix):
    return [Message(_cmd(prefix, "apps/previous"), "")]


def set_builtin_app(prefix, app, enabled):
    """Enable/disable a built-in app by name (Time, Date, Temperature, Humidity, Battery)."""
    return [Message(_cmd(prefix, f"apps/{app}/enabled"), "true" if enabled else "false")]


# --------------------------------------------------------------------------- indicators

def set_indicator(prefix, number, color, blink_ms=None, fade_ms=None):
    payload = {"color": color}
    if blink_ms is not None and blink_ms > 0:
        payload["blinkMs"] = blink_ms
    if fade_ms is not None and fade_ms > 0:
        payload["fadeMs"] = fade_ms
    return [Message(_cmd(prefix, f"indicators/{number}"), to_json(payload))]


def clear_indicator(prefix, number):
    # Empty payload = off, black, no blink/fade
    return [Message(_cmd(prefix, f"indicators/{number}"), "")]


# --------------------------------------------------------------------------- sound

def play_sound(prefix, name):
    return [Message(_cmd(prefix, "audio/play"), to_json(name))]


def play_rtttl(prefix, rtttl):
    return [Message(_cmd(prefix, "audio/play"), to_json({"rtttl": rtttl}))]


# --------------------------------------------------------------------------- settings, device

def _transition_name(value):
    if isinstance(value, int):
        if 0 <= value < len(TRANSITION_NAMES):
            return TRANSITION_NAMES[value]
        raise ValueError(f"unknown transition effect number {value}")
    return str(value)


# neutral name -> function(value) returning (key, value) for the NG settings payload
_SETTINGS = {
    "app_duration_s": lambda v: ("appDurationMs", _ms(v)),
    "transition_speed_ms": lambda v: ("transitionDurationMs", int(v)),
    "scroll_speed": lambda v: ("scroll", {"speed": int(v)}),
    "volume": lambda v: ("volume", int(v)),  # NG 0-100 (AWTRIX 3 was 0-30)
    "transition_effect": lambda v: ("transitionEffect", _transition_name(v)),
    "auto_transition": lambda v: ("autoTransition", bool(v)),
    "uppercase": lambda v: ("uppercase", bool(v)),
    "auto_brightness": lambda v: ("autoBrightness", bool(v)),
    "use_celsius": lambda v: ("useCelsius", bool(v)),
    "text_color": lambda v: ("textColor", v),
}


def update_settings(prefix, **settings):
    """Change settings given by neutral name (same names as awtrix3). Unknown names raise ValueError."""
    unknown = set(settings) - set(_SETTINGS)
    if unknown:
        raise ValueError(f"unknown setting(s): {sorted(unknown)}")
    payload = {}
    for neutral, convert in _SETTINGS.items():
        if neutral in settings and settings[neutral] is not None:
            key, value = convert(settings[neutral])
            payload[key] = value
    if not payload:
        return []
    return [Message(_cmd(prefix, "settings"), to_json(payload))]


def sleep(prefix, seconds):
    return [Message(_cmd(prefix, "device/sleep"), to_json({"durationMs": _ms(seconds)}))]


def reboot(prefix):
    return [Message(_cmd(prefix, "device/reboot"), "")]


def raw(prefix, topic_suffix, payload):
    """Send payload unchanged to {prefix}/{topic_suffix} (NG commands start with cmd/)."""
    return [Message(f"{prefix}/{topic_suffix}", payload)]


# --------------------------------------------------------------------------- AWTRIX 3 payload translation

# AWTRIX 3 custom-app / notification key -> converter returning a dict of NG keys
_A3_KEYS = {
    "text": lambda v: {"text": _a3_text(v)},
    "icon": lambda v: {"icon": v},
    "color": lambda v: {"textColor": v},
    "duration": lambda v: {"durationMs": _ms(v)},
    "lifetime": lambda v: {"lifetimeMs": _ms(v)} if v and v > 0 else {},
    "rainbow": lambda v: {"palette": "Rainbow", "textColor": "palette"} if v else {},
    "noScroll": lambda v: {"scroll": "static"} if v else {},
    "progress": lambda v: {"progress": v},
    "progressC": lambda v: {"progressColor": v},
    "progressBC": lambda v: {"progressTrackColor": v},
    "background": lambda v: {"backgroundColor": v},
    "blinkText": lambda v: {"textBlinkMs": v},
    "fadeText": lambda v: {"textFadeMs": v},
    "textOffset": lambda v: {"textOffsetX": v},
    "center": lambda v: {"textAlign": "center" if v else "start"},
    "effect": lambda v: {"effect": v},
    "overlay": lambda v: {"overlay": "" if v == "clear" else v},
    "repeat": lambda v: {"repeat": 0 if v == -1 else v},
}
_A3_NOTIFY_ONLY = {
    "hold": lambda v: {"hold": bool(v)},
    "stack": lambda v: {"stack": bool(v)},
    "wakeup": lambda v: {"wakeup": bool(v)},
    "sound": lambda v: {"sound": v},
    "rtttl": lambda v: {"sound": {"rtttl": v}},
}


def _a3_text(text):
    """AWTRIX 3 coloured text pieces [{"t","c"}] -> NG [{"text","color"}]; plain strings unchanged."""
    if isinstance(text, list):
        pieces = []
        for piece in text:
            if isinstance(piece, dict):
                new = {"text": piece.get("t", "")}
                if piece.get("c"):
                    colour = piece["c"]
                    new["color"] = colour if str(colour).startswith("#") else f"#{colour}"
                pieces.append(new)
            else:
                pieces.append(piece)
        return pieces
    return text


def translate_awtrix3_raw(topic_suffix, payload):
    """Translate an AWTRIX 3 raw message for an NG clock.

    Handles custom/<name> and notify (the forms Indigo automations send). Returns
    (topic_suffix, payload, dropped_keys). Returns None when the suffix is not one
    it knows; the caller then sends the message unchanged. Raises ValueError for an
    app name NG would refuse.
    """
    if topic_suffix.startswith("custom/"):
        name = topic_suffix[len("custom/"):]
        _check_app_name(name)
        new_suffix, converters = f"cmd/apps/pushed/{name}", _A3_KEYS
    elif topic_suffix == "notify":
        new_suffix, converters = "cmd/notify", {**_A3_KEYS, **_A3_NOTIFY_ONLY}
        converters.pop("lifetime")
    else:
        return None
    if not payload:
        return new_suffix, "", []
    data = json.loads(payload)
    out, dropped = {}, []
    for key, value in data.items():
        if key in converters:
            out.update(converters[key](value))
        else:
            dropped.append(key)
    return new_suffix, to_json(out), dropped


# --------------------------------------------------------------------------- incoming

STATS = "stats"
SETTINGS = "settings"
CAPABILITIES = "capabilities"
BUTTON = "button"
AVAILABILITY = "availability"
ERROR = "error"
RESULT = "result"

# NG button topic name -> the name the AWTRIX 3 firmware used (kept for Indigo state continuity)
BUTTON_NAMES = {"left": "buttonLeft", "select": "buttonSelect", "right": "buttonRight"}


def classify_topic(topic, payload):
    """Work out what an incoming AWTRIX NG message is.

    Returns (kind, prefix, payload) or None for topics not handled (including the
    plugin's own cmd/... messages echoed back, and button releases). For button
    presses the returned payload is the AWTRIX 3-style button name.
    """
    parts = topic.split("/")
    if len(parts) < 2:
        return None
    prefix, rest = parts[0], parts[1:]
    if rest == ["state", "device"]:
        return STATS, prefix, payload
    if rest == ["state", "settings"]:
        return SETTINGS, prefix, payload
    if rest == ["state", "capabilities"]:
        return CAPABILITIES, prefix, payload
    if len(rest) == 3 and rest[:2] == ["state", "buttons"]:
        if payload.strip() == "1" and rest[2] in BUTTON_NAMES:
            return BUTTON, prefix, BUTTON_NAMES[rest[2]]
        return None
    if rest == ["availability"]:
        return AVAILABILITY, prefix, payload
    if rest == ["event", "error"]:
        return ERROR, prefix, payload
    if len(rest) >= 3 and rest[0] == "cmd" and rest[-1] == "result":
        return RESULT, prefix, payload
    return None


def is_ng_stats(stats):
    """True if a decoded state/device payload comes from AWTRIX NG."""
    return isinstance(stats, dict) and stats.get("boardType") == "awtrixng"


# NG state/device key -> neutral key (neutral names as in awtrix3.STATS_KEYS)
STATS_KEYS = (
    ("batteryPercent", "battery_percent"),
    ("batteryPinMillivolts", "battery_raw_mv"),
    ("temperature", "temperature_c"),
    ("humidity", "humidity"),
    ("lightLevel", "light_level"),
    ("ldrRaw", "ldr_raw"),
    ("wifiRssi", "wifi_rssi"),
    ("freeHeapBytes", "free_ram_bytes"),
    ("uptimeSeconds", "uptime_s"),
    ("version", "firmware_version"),
    ("uid", "uid"),
    ("currentApp", "current_app"),
    ("messageCount", "message_count"),
)


def parse_stats(stats):
    """Turn an NG state/device dict into the same neutral keys awtrix3.parse_stats returns."""
    out = {}
    for key, neutral in STATS_KEYS:
        if key in stats:
            out[neutral] = stats[key]
    if "brightness" in stats:
        out["brightness_255"] = stats["brightness"]
    if "matrixPower" in stats:
        out["matrix_on"] = stats["matrixPower"]
    indicators = stats.get("indicators")
    if isinstance(indicators, list) and indicators:
        out["indicators"] = {i + 1: bool(ind.get("on")) for i, ind in enumerate(indicators[:3])
                             if isinstance(ind, dict)}
    ip = str(stats.get("ipAddress", ""))
    if ip:
        out["ip_address"] = ip
    return out


def parse_settings(settings):
    """Neutral view of NG state/settings.

    Keys (each only if present): app_duration_s, volume, transition_effect (name),
    transition_speed_ms, scroll_speed, auto_transition, auto_brightness, uppercase,
    use_celsius, text_color. Built-in app on/off is not in NG settings; see parse_apps.
    """
    out = {}
    if "appDurationMs" in settings:
        ms = settings["appDurationMs"]
        out["app_duration_s"] = ms // 1000 if ms % 1000 == 0 else ms / 1000
    for key, neutral in (("volume", "volume"), ("transitionEffect", "transition_effect"),
                         ("transitionDurationMs", "transition_speed_ms"), ("autoTransition", "auto_transition"),
                         ("autoBrightness", "auto_brightness"), ("uppercase", "uppercase"),
                         ("useCelsius", "use_celsius"), ("textColor", "text_color")):
        if key in settings:
            out[neutral] = settings[key]
    scroll = settings.get("scroll")
    if isinstance(scroll, dict) and "speed" in scroll:
        out["scroll_speed"] = scroll["speed"]
    return out


def apps_url(ip_address):
    """HTTP URL listing the clock's apps with their on/off state.

    NG has no MQTT topic for built-in app on/off; this is the only place it is reported.
    """
    return f"http://{ip_address}/api/v1/apps"


def parse_apps(apps):
    """Neutral view of GET /api/v1/apps: {"builtin_apps": {name: enabled}}.

    Only built-in apps the clock actually has (present) are included; an app whose
    sensor is missing is left out rather than reported as disabled.
    """
    builtin = {}
    for app in apps if isinstance(apps, list) else []:
        if (isinstance(app, dict) and app.get("origin") == "builtin" and app.get("present", True)
                and app.get("name") in BUILTIN_APPS):
            builtin[app["name"]] = bool(app.get("enabled"))
    return {"builtin_apps": builtin} if builtin else {}


def parse_capabilities(capabilities):
    """Effects and transitions lists from state/capabilities."""
    return {"effects": list(capabilities.get("effects", [])),
            "transitions": list(capabilities.get("transitions", []))}


def parse_error(payload):
    """Decode an event/error or a failed <cmd>/result payload.

    Returns None for {"ok": true}; otherwise a dict with request (may be ""), code,
    message, field (may be ""). Unparseable payloads come back with code "unparsed".
    """
    try:
        data = json.loads(payload)
    except (ValueError, TypeError):
        return {"request": "", "code": "unparsed", "message": str(payload), "field": ""}
    if not isinstance(data, dict) or data.get("ok") is True:
        return None
    error = data.get("error") or {}
    return {
        "request": str(data.get("request", "")),
        "code": str(error.get("code", "")),
        "message": str(error.get("message", "")),
        "field": str(error.get("field", "")),
    }


def format_error(err):
    """One-line description of a parse_error result, for a log."""
    text = f"{err['code']}: {err['message']}" if err["code"] else err["message"]
    if err["field"]:
        text += f" (field '{err['field']}')"
    if err["request"]:
        text += f" [request {err['request']}]"
    return text
