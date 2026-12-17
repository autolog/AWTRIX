"""AWTRIX 3 firmware: outgoing messages and incoming topic/stats/settings parsing.

Every builder takes the clock's MQTT prefix plus plain values and returns a list of
Message. Optional arguments left as None (or False for flags) are omitted from the
payload. Key order in payloads is significant only for byte-for-byte stability and
matches the plugin's historic output.
"""
from .message import Message, to_json

NAME = "AWTRIX 3"

# Built-in apps: neutral name -> AWTRIX 3 settings key
BUILTIN_APP_KEYS = {"Time": "TIM", "Date": "DAT", "Temperature": "TEMP", "Humidity": "HUM", "Battery": "BAT"}
# AWTRIX 3 needs a reboot before built-in app changes take effect
BUILTIN_APP_CHANGE_NEEDS_REBOOT = True

# AWTRIX 3 transition effects; TEFF is the index into this list
TRANSITION_NAMES = ("Random", "Slide", "Dim", "Zoom", "Rotate", "Pixelate", "Curtain", "Ripple",
                    "Blink", "Reload", "Fade")

# Neutral setting name -> AWTRIX 3 settings key, in the order they are emitted
SETTINGS_KEYS = (
    ("app_duration_s", "ATIME"),
    ("transition_speed_ms", "TSPEED"),
    ("scroll_speed", "SSPEED"),
    ("volume", "VOL"),
    ("transition_effect", "TEFF"),
    ("auto_transition", "ATRANS"),
    ("uppercase", "UPPERCASE"),
    ("auto_brightness", "ABRI"),
    ("use_celsius", "CEL"),
    ("text_color", "TCOL"),
)


def _topic(prefix, suffix):
    return f"{prefix}/{suffix}"


# --------------------------------------------------------------------------- display

def power(prefix, on):
    return [Message(_topic(prefix, "power"), to_json({"power": bool(on)}))]


def set_brightness(prefix, brightness_255):
    return [Message(_topic(prefix, "settings"), to_json({"BRI": int(brightness_255)}))]


def mood_light(prefix, brightness, color=None, kelvin=None):
    """Mood light at brightness 0-255, either a kelvin value or a colour."""
    payload = {"brightness": brightness}
    if kelvin is not None:
        payload["kelvin"] = kelvin
    elif color:
        payload["color"] = color
    return [Message(_topic(prefix, "moodlight"), to_json(payload))]


def mood_light_off(prefix):
    return [Message(_topic(prefix, "moodlight"), "")]


# --------------------------------------------------------------------------- notifications

def notify(prefix, text=None, icon=None, color=None, duration_s=None, sound=None, hold=False, rainbow=False):
    payload = {}
    if text:
        payload["text"] = text
    if icon:
        payload["icon"] = icon
    if color:
        payload["color"] = color
    if duration_s is not None:
        payload["duration"] = duration_s
    if sound:
        payload["sound"] = sound
    if hold:
        payload["hold"] = True
    if rainbow:
        payload["rainbow"] = True
    return [Message(_topic(prefix, "notify"), to_json(payload))]


def dismiss_notification(prefix):
    return [Message(_topic(prefix, "notify/dismiss"), "")]


# --------------------------------------------------------------------------- apps

def custom_app(prefix, name, text=None, icon=None, color=None, duration_s=None, lifetime_s=None,
               rainbow=False, no_scroll=False, progress=None, progress_color=None):
    """Create or replace a custom app. lifetime_s <= 0 means no lifetime; progress < 0 means none."""
    payload = {}
    if text:
        payload["text"] = text
    if icon:
        payload["icon"] = icon
    if color:
        payload["color"] = color
    if duration_s is not None:
        payload["duration"] = duration_s
    if lifetime_s is not None and lifetime_s > 0:
        payload["lifetime"] = lifetime_s
    if rainbow:
        payload["rainbow"] = True
    if no_scroll:
        payload["noScroll"] = True
    if progress is not None and progress >= 0:
        payload["progress"] = progress
        if progress_color:
            payload["progressC"] = progress_color
    return [Message(_topic(prefix, f"custom/{name}"), to_json(payload))]


def remove_custom_app(prefix, name):
    return [Message(_topic(prefix, f"custom/{name}"), "")]


def switch_app(prefix, name):
    return [Message(_topic(prefix, "switch"), to_json({"name": name}))]


def next_app(prefix):
    return [Message(_topic(prefix, "nextapp"), "")]


def previous_app(prefix):
    return [Message(_topic(prefix, "previousapp"), "")]


def set_builtin_app(prefix, app, enabled):
    """Enable/disable a built-in app by neutral name (Time, Date, Temperature, Humidity, Battery).

    An unrecognised name is passed through as the settings key unchanged.
    """
    key = BUILTIN_APP_KEYS.get(app, app)
    return [Message(_topic(prefix, "settings"), to_json({key: bool(enabled)}))]


# --------------------------------------------------------------------------- indicators

def set_indicator(prefix, number, color, blink_ms=None, fade_ms=None):
    payload = {"color": color}
    if blink_ms is not None and blink_ms > 0:
        payload["blink"] = blink_ms
    if fade_ms is not None and fade_ms > 0:
        payload["fade"] = fade_ms
    return [Message(_topic(prefix, f"indicator{number}"), to_json(payload))]


def clear_indicator(prefix, number):
    return [Message(_topic(prefix, f"indicator{number}"), to_json({"color": "0"}))]


# --------------------------------------------------------------------------- sound

def play_sound(prefix, name):
    return [Message(_topic(prefix, "sound"), to_json({"sound": name}))]


def play_rtttl(prefix, rtttl):
    return [Message(_topic(prefix, "rtttl"), rtttl)]


# --------------------------------------------------------------------------- settings, device

def update_settings(prefix, **settings):
    """Change settings given by neutral name (see SETTINGS_KEYS). Unknown names raise ValueError."""
    known = {neutral for neutral, _ in SETTINGS_KEYS}
    unknown = set(settings) - known
    if unknown:
        raise ValueError(f"unknown setting(s): {sorted(unknown)}")
    payload = {}
    for neutral, key in SETTINGS_KEYS:
        if neutral in settings and settings[neutral] is not None:
            value = settings[neutral]
            if neutral == "transition_effect" and isinstance(value, str):
                if value not in TRANSITION_NAMES:
                    raise ValueError(f'AWTRIX 3 has no transition effect "{value}"')
                value = TRANSITION_NAMES.index(value)
            payload[key] = value
    if not payload:
        return []
    return [Message(_topic(prefix, "settings"), to_json(payload))]


def sleep(prefix, seconds):
    return [Message(_topic(prefix, "sleep"), to_json({"sleep": seconds}))]


def reboot(prefix):
    return [Message(_topic(prefix, "reboot"), "")]


def raw(prefix, topic_suffix, payload):
    """Send payload unchanged to {prefix}/{topic_suffix}."""
    return [Message(_topic(prefix, topic_suffix), payload)]


# --------------------------------------------------------------------------- incoming

# Kinds returned by classify_topic
STATS = "stats"
EFFECTS = "effects"
TRANSITIONS = "transitions"
LOOP = "loop"
BUTTON = "button"


def classify_topic(topic, payload):
    """Work out what an incoming AWTRIX 3 message is.

    Returns (kind, prefix, payload) or None for topics the plugin does not handle.
    For button presses the returned payload is the button name, e.g. "buttonLeft".
    """
    parts = topic.split("/")
    if len(parts) < 2:
        return None
    prefix = parts[0]
    if len(parts) == 2 and parts[1] == "stats":
        return STATS, prefix, payload
    if len(parts) == 3 and parts[1] == "stats":
        if parts[2] == "effects":
            return EFFECTS, prefix, payload
        if parts[2] == "transitions":
            return TRANSITIONS, prefix, payload
        if parts[2] == "loop":
            return LOOP, prefix, payload
        if parts[2].startswith("button"):
            return BUTTON, prefix, parts[2]
    return None


# AWTRIX 3 stats key -> neutral key, in the order the plugin has always applied them
STATS_KEYS = (
    ("bat", "battery_percent"),
    ("bat_raw", "battery_raw_mv"),
    ("temp", "temperature_c"),
    ("hum", "humidity"),
    ("lux", "light_level"),
    ("ldr_raw", "ldr_raw"),
    ("wifi_signal", "wifi_rssi"),
    ("ram", "free_ram_bytes"),
    ("uptime", "uptime_s"),
    ("version", "firmware_version"),
    ("uid", "uid"),
    ("app", "current_app"),
    ("messages", "message_count"),
)


def _indicator_active(value):
    return bool(value) and value != {"color": [0, 0, 0]}


def parse_stats(stats):
    """Turn an AWTRIX 3 stats dict into neutral keys. Only keys present in stats appear.

    Neutral keys (insertion order matters to the plugin): those in STATS_KEYS, then
    brightness_255 (from bri/BRI, raw), matrix_on, indicators (dict {1..3: bool} for
    indicators present), ip_address.
    """
    out = {}
    for key, neutral in STATS_KEYS:
        if key in stats:
            out[neutral] = stats[key]
    bri = stats.get("bri", stats.get("BRI", None))
    if bri is not None:
        out["brightness_255"] = bri
    if "matrix" in stats:
        out["matrix_on"] = stats["matrix"]
    indicators = {}
    for i in range(1, 4):
        if f"indicator{i}" in stats:
            indicators[i] = _indicator_active(stats[f"indicator{i}"])
    if indicators:
        out["indicators"] = indicators
    ip = str(stats.get("ip_address", ""))
    if ip:
        out["ip_address"] = ip
    return out


def settings_url(ip_address):
    """HTTP URL returning the clock's settings (AWTRIX 3 does not publish them by MQTT)."""
    return f"http://{ip_address}/api/settings"


def parse_settings(settings):
    """Neutral view of AWTRIX 3 settings: built-in app flags, app duration (s), volume."""
    out = {}
    apps = {}
    for app, key in BUILTIN_APP_KEYS.items():
        if key in settings:
            apps[app] = bool(settings[key])
    if apps:
        out["builtin_apps"] = apps
    if "ATIME" in settings:
        out["app_duration_s"] = settings["ATIME"]
    if "VOL" in settings:
        out["volume"] = settings["VOL"]
    return out
