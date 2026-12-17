"""Saving a clock's address/version (written by the plugin) must not restart the device."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import indigo_harness as H  # noqa: E402

Plugin = H.plugin_module.Plugin
BASE = {"awtrix_prefix": "awtrix_a", "awtrix_coordinator_dev_id": "1", "address": "192.0.2.10",
        "SupportsBatteryLevel": True}


class CommPropsChanged(unittest.TestCase):
    def test_address_and_version_changes_do_not_restart(self):
        self.assertFalse(Plugin.comm_props_changed(BASE, {**BASE, "version": "AWTRIX NG 1.3.0"}))
        self.assertFalse(Plugin.comm_props_changed(BASE, {**BASE, "address": "192.0.2.11"}))
        self.assertFalse(Plugin.comm_props_changed({**BASE, "version": "AWTRIX 3 0.98"},
                                                   {**BASE, "address": "192.0.2.11", "version": "AWTRIX NG 1.3.0"}))
        self.assertFalse(Plugin.comm_props_changed(BASE, dict(BASE)))

    def test_other_changes_restart(self):
        self.assertTrue(Plugin.comm_props_changed(BASE, {**BASE, "awtrix_prefix": "awtrix_b"}))
        self.assertTrue(Plugin.comm_props_changed(BASE, {**BASE, "awtrix_coordinator_dev_id": "2"}))
        self.assertTrue(Plugin.comm_props_changed(BASE, {**BASE, "version": "x", "mqtt_broker_port": "1885"}))
        self.assertTrue(Plugin.comm_props_changed(BASE, {k: v for k, v in BASE.items() if k != "awtrix_prefix"}))

    def test_indigo_callback_uses_device_props(self):
        p = H.make_plugin()
        orig, new = H.FakeDevice(), H.FakeDevice()
        orig.pluginProps, new.pluginProps = dict(BASE), {**BASE, "version": "AWTRIX NG 1.3.0"}
        self.assertFalse(p.did_device_comm_property_change(orig, new))
        self.assertFalse(p.didDeviceCommPropertyChange(orig, new))
        new.pluginProps["awtrix_prefix"] = "awtrix_z"
        self.assertTrue(p.did_device_comm_property_change(orig, new))


if __name__ == "__main__":
    unittest.main()
