"""Firmware-facing logic for AWTRIX clocks, independent of Indigo.

Builds the MQTT messages a clock understands and interprets what it publishes.
Nothing here imports `indigo` or an MQTT client: every function takes and returns
plain Python values, so the package can be reused outside the Indigo plugin.

Modules:
    message    - the Message type returned by every builder
    awtrix3    - AWTRIX 3 firmware (topics under {prefix}/..., stats on {prefix}/stats)
    awtrix_ng  - AWTRIX NG firmware (commands under {prefix}/cmd/..., state under {prefix}/state/...)

Both firmware modules expose the same builder and parser names, so a caller picks one
per clock with module_for() and calls it the same way.
"""
from .message import Message  # noqa: F401
from . import awtrix3, awtrix_ng

FIRMWARE_AWTRIX3 = "awtrix3"
FIRMWARE_AWTRIX_NG = "awtrix_ng"

_MODULES = {FIRMWARE_AWTRIX3: awtrix3, FIRMWARE_AWTRIX_NG: awtrix_ng}


def module_for(firmware):
    """Firmware module for a firmware id; unknown or empty ids give awtrix3."""
    return _MODULES.get(firmware, awtrix3)


def classify_topic(topic, payload):
    """Classify an incoming message from either firmware.

    Returns (firmware, kind, prefix, payload) or None. Topic shapes do not overlap:
    AWTRIX 3 publishes under {prefix}/stats..., NG under {prefix}/state/...,
    {prefix}/availability, {prefix}/event/error and {prefix}/cmd/.../result.
    """
    result = awtrix3.classify_topic(topic, payload)
    if result is not None:
        return (FIRMWARE_AWTRIX3,) + result
    result = awtrix_ng.classify_topic(topic, payload)
    if result is not None:
        return (FIRMWARE_AWTRIX_NG,) + result
    return None
