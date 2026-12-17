"""Load the AWTRIX plugin's modules outside Indigo, with stand-in modules.

Used only by the regression tests. Stubs `indigo`, `paho` and `cryptography` so
plugin.py, mqttHandler.py and awtrixHandler.py import cleanly, and provides fake
device / action objects that record what the handlers do.
"""
import json
import logging
import os
import sys
import types

SERVER_PLUGIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "AWTRIX.indigoPlugin", "Contents", "Server Plugin")


def _install_stubs():
    if "indigo" in sys.modules and getattr(sys.modules["indigo"], "_is_stub", False):
        return
    indigo = types.ModuleType("indigo")
    indigo._is_stub = True

    class PluginBase:
        def __init__(self, *args, **kwargs):
            pass

        def __del__(self):
            pass

        def substitute(self, text, validateOnly=False):
            return text

    class _Enum:
        def __init__(self, *names):
            for n in names:
                setattr(self, n, n)

    indigo.PluginBase = PluginBase
    indigo.kDeviceAction = _Enum("TurnOn", "TurnOff", "Toggle", "SetBrightness", "BrightenBy", "DimBy")
    indigo.kStateImageSel = _Enum("TimerOn", "TimerOff", "SensorOn", "SensorOff")
    indigo.Dict = dict
    indigo.List = list
    indigo.devices = {}
    sys.modules["indigo"] = indigo

    for name in ("paho", "paho.mqtt", "paho.mqtt.client", "paho.mqtt.enums"):
        sys.modules.setdefault(name, types.ModuleType(name))
    if not hasattr(sys.modules["paho.mqtt.enums"], "CallbackAPIVersion"):
        sys.modules["paho.mqtt.enums"].CallbackAPIVersion = _Enum("VERSION1", "VERSION2")
    crypto_names = ("cryptography", "cryptography.fernet", "cryptography.hazmat",
                    "cryptography.hazmat.primitives", "cryptography.hazmat.primitives.kdf",
                    "cryptography.hazmat.primitives.kdf.pbkdf2")
    for name in crypto_names:
        sys.modules.setdefault(name, types.ModuleType(name))
    sys.modules["cryptography.fernet"].Fernet = object
    sys.modules["cryptography.hazmat.primitives"].hashes = types.SimpleNamespace()
    sys.modules["cryptography.hazmat.primitives.kdf.pbkdf2"].PBKDF2HMAC = object


_install_stubs()
logging.getLogger("test").addHandler(logging.NullHandler())
logging.getLogger("test").propagate = False
logging.getLogger("Plugin").addHandler(logging.NullHandler())
logging.getLogger("Plugin").propagate = False
if SERVER_PLUGIN not in sys.path:
    sys.path.insert(0, SERVER_PLUGIN)

import indigo  # noqa: E402  (the stub)
import constants as C  # noqa: E402
import plugin as plugin_module  # noqa: E402
import awtrixHandler as awtrix_handler_module  # noqa: E402
import mqttHandler as mqtt_handler_module  # noqa: E402


class FakeDevice:
    def __init__(self, dev_id=1001, name="Test Clock", on_state=True, brightness=50,
                 device_type_id="awtrixClock", address="", states=None):
        self.id = dev_id
        self.name = name
        self.enabled = True
        self.deviceTypeId = device_type_id
        self.onState = on_state
        self.brightness = brightness
        self.address = address
        self.states = dict(states or {})
        self.pluginProps = {"address": address}
        self.state_updates = []
        self.image_updates = []
        self.props_replaced = []

    def updateStateOnServer(self, key, value, uiValue=None, **kw):
        entry = {"key": key, "value": value}
        if uiValue is not None:
            entry["uiValue"] = uiValue
        self.state_updates.append(entry)

    def updateStatesOnServer(self, key_value_list):
        self.state_updates.extend(key_value_list)

    def updateStateImageOnServer(self, image):
        self.image_updates.append(image)

    def replacePluginPropsOnServer(self, props):
        self.props_replaced.append(dict(props))
        self.address = props.get("address", self.address)

    def refreshFromServer(self):
        pass


class FakeAction:
    def __init__(self, props=None, device_action=None, action_value=None):
        self.props = dict(props or {})
        self.deviceAction = device_action
        self.actionValue = action_value


PREFIX = "awtrix_t"


def make_plugin():
    """A Plugin instance without running __init__, with publish captured."""
    p = plugin_module.Plugin.__new__(plugin_module.Plugin)
    p.globals = {
        C.DEBUG: False,
        C.PLUGIN_INFO: {C.PLUGIN_VERSION: "test"},
        C.AX: {},
        C.AX_CLOCKS: {},
        C.AX_PREFIX_TO_DEV_ID: {},
    }
    p.logger = logging.getLogger("test.plugin")
    p.published = []

    def publish(clock_dev_id, topic, payload):
        p.published.append({"topic": topic, "payload": payload})
        return True

    p.publish_mqtt = publish
    return p


def register_clock(p, dev):
    p.globals[C.AX_CLOCKS][dev.id] = {C.AWTRIX_PREFIX: PREFIX, C.AWTRIX_COORDINATOR_DEV_ID: 1}
    p.globals[C.AX_PREFIX_TO_DEV_ID][PREFIX] = dev.id
    indigo.devices[dev.id] = dev


def run_action(handler_name, props=None, device_action=None, action_value=None, dev_kwargs=None):
    """Run one plugin action handler; return (published messages, state updates)."""
    p = make_plugin()
    dev = FakeDevice(**(dev_kwargs or {}))
    register_clock(p, dev)
    action = FakeAction(props, device_action, action_value)
    getattr(p, handler_name)(action, dev)
    return p.published, dev.state_updates


def make_awtrix_handler():
    globals_ = {
        C.DEBUG: False,
        C.PLUGIN_INFO: {C.PLUGIN_VERSION: "test"},
        C.AX_CLOCKS: {},
        C.AX_PREFIX_TO_DEV_ID: {},
        C.QUEUES: {C.AWTRIX_QUEUE: {1: None}},
    }
    h = awtrix_handler_module.ThreadAwtrixHandler(globals_, None, 1)
    return h


def load_json(path):
    with open(path) as f:
        return json.load(f)
