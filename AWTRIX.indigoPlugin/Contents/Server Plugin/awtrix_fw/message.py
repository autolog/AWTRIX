"""The value every message builder returns."""
import json
from collections import namedtuple

# topic: full MQTT topic; payload: the exact string to publish ("" for an empty message)
Message = namedtuple("Message", ["topic", "payload"])


def to_json(obj):
    """Serialise a payload exactly as the plugin always has (json.dumps defaults)."""
    return json.dumps(obj)
