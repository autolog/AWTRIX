#! /usr/bin/env python
# -*- coding: utf-8 -*-
#
# AWTRIX 3 - Plugin © Autolog 2026
#

try:
    # noinspection PyUnresolvedReferences
    import indigo
except ImportError:
    pass

import json
import logging
import queue
import sys
import time
import threading
import traceback
import urllib.request
from datetime import datetime

from constants import *
import awtrix_fw
from awtrix_fw import awtrix3 as fw_awtrix3, awtrix_ng as fw_ng
import clock_states


# noinspection PyPep8Naming
class ThreadAwtrixHandler(threading.Thread):

    # This class handles AWTRIX message processing

    def __init__(self, pluginGlobals, event, coordinator_dev_id):
        try:
            threading.Thread.__init__(self)

            self.globals = pluginGlobals
            self.coordinator_dev_id = coordinator_dev_id

            self.awtrixLogger = logging.getLogger("Plugin.AWTRIX")

            self.threadStop = event

        except Exception as exception_error:
            self.exception_handler(exception_error, True)

    def exception_handler(self, exception_error_message, log_failing_statement):
        filename, line_number, method, statement = traceback.extract_tb(sys.exc_info()[2])[-1]
        module = filename.split('/')
        log_message = f"'{exception_error_message}' in module '{module[-1]}', method '{method} [{self.globals[PLUGIN_INFO][PLUGIN_VERSION]}]'"
        if log_failing_statement:
            log_message = log_message + f"\n   Failing statement [line {line_number}]: '{statement}'"
        else:
            log_message = log_message + f" at line {line_number}"
        self.awtrixLogger.error(log_message)

    def run(self):
        try:
            while not self.threadStop.is_set():
                try:
                    mqtt_message_sequence, process_command, coordinator_dev_id, awtrix_prefix, topic, payload = \
                        self.globals[QUEUES][AWTRIX_QUEUE][self.coordinator_dev_id].get(True, 5)

                    if process_command == HANDLE_AWTRIX_STATS:
                        self.handle_stats(awtrix_prefix, payload)
                    elif process_command == HANDLE_AWTRIX_EFFECTS_LIST:
                        self.handle_effects_list(awtrix_prefix, payload)
                    elif process_command == HANDLE_AWTRIX_TRANSITIONS_LIST:
                        self.handle_transitions_list(awtrix_prefix, payload)
                    elif process_command == HANDLE_AWTRIX_LOOP_INFO:
                        self.handle_loop_info(awtrix_prefix, payload)
                    elif process_command == HANDLE_AWTRIX_BUTTON_PRESS:
                        self.handle_button_press(awtrix_prefix, payload)
                    elif process_command == HANDLE_NG_STATS:
                        self.handle_stats(awtrix_prefix, payload, awtrix_fw.FIRMWARE_AWTRIX_NG)
                    elif process_command == HANDLE_NG_SETTINGS:
                        self.handle_ng_settings(awtrix_prefix, payload)
                    elif process_command == HANDLE_NG_CAPABILITIES:
                        self.handle_ng_capabilities(awtrix_prefix, payload)
                    elif process_command == HANDLE_NG_AVAILABILITY:
                        self.handle_ng_availability(awtrix_prefix, payload)
                    elif process_command == HANDLE_NG_ERROR:
                        self.handle_ng_error(awtrix_prefix, payload)
                    elif process_command == HANDLE_NG_RESULT:
                        self.handle_ng_result(awtrix_prefix, topic, payload)

                except queue.Empty:
                    self._check_stats_staleness()
                except Exception as exception_error:
                    self.exception_handler(exception_error, True)

        except Exception as exception_error:
            self.exception_handler(exception_error, True)

    def _get_clock_dev_id_for_prefix(self, awtrix_prefix):
        """Look up the Indigo device ID for a given AWTRIX prefix."""
        return self.globals[AX_PREFIX_TO_DEV_ID].get(awtrix_prefix, None)

    def _format_uptime(self, uptime_seconds):
        """Format uptime seconds into a human-readable string."""
        return clock_states.format_uptime(uptime_seconds)

    def _fetch_settings(self, clock_dev_id, ip_address, key_value_list, firmware=awtrix_fw.FIRMWARE_AWTRIX3):
        """Read over HTTP what the clock does not publish by MQTT, once per clock.

        AWTRIX 3: /api/settings (built-in apps, app duration, volume).
        AWTRIX NG: /api/v1/apps (built-in app on/off; NG settings arrive on state/settings).
        """
        if firmware == awtrix_fw.FIRMWARE_AWTRIX_NG:
            url, parse = fw_ng.apps_url(ip_address), fw_ng.parse_apps
        else:
            url, parse = fw_awtrix3.settings_url(ip_address), fw_awtrix3.parse_settings
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=5) as response:
                body = json.loads(response.read().decode("utf-8"))

            key_value_list.extend(clock_states.settings_to_states(parse(body)))

            self.globals[AX_CLOCKS][clock_dev_id][SETTINGS_FETCHED] = True
            if self.globals[DEBUG]:
                self.awtrixLogger.debug(f"Fetched settings from {url}")

        except Exception as exception_error:
            self.awtrixLogger.warning(f"Could not fetch settings from {url}: {exception_error}")

    def _check_stats_staleness(self):
        """Check if any clock devices have stale stats and mark them accordingly."""
        try:
            now = time.time()
            for clock_dev_id, clock_details in list(self.globals[AX_CLOCKS].items()):
                if clock_details.get(AWTRIX_COORDINATOR_DEV_ID) != self.coordinator_dev_id:
                    continue
                last_ts = clock_details.get(LAST_STATS_TIMESTAMP, 0)
                if last_ts == 0:
                    continue  # Never received stats yet
                elapsed = now - last_ts
                if elapsed > STATS_STALE_THRESHOLD:
                    try:
                        clock_dev = indigo.devices[clock_dev_id]
                        current_status = clock_dev.states.get("status", "")
                        if current_status != "offline":
                            key_value_list = [
                                {"key": "status", "value": "offline"},
                                {"key": "onOffState", "value": False},
                                {"key": "brightnessLevel", "value": 0, "uiValue": "offline"},
                            ]
                            clock_dev.updateStatesOnServer(key_value_list)
                            clock_dev.updateStateImageOnServer(indigo.kStateImageSel.TimerOff)
                            self.awtrixLogger.warning(
                                f"No stats received from '{clock_dev.name}' for {int(elapsed)} seconds"
                            )
                    except Exception:
                        pass
        except Exception as exception_error:
            self.exception_handler(exception_error, True)

    def handle_button_press(self, awtrix_prefix, payload):
        """Process a button press from the AWTRIX device."""
        try:
            clock_dev_id = self._get_clock_dev_id_for_prefix(awtrix_prefix)
            if clock_dev_id is None:
                return

            # payload contains the button identifier (e.g. "buttonLeft", "buttonMiddle", "buttonRight")
            button_name = payload
            clock_dev = indigo.devices[clock_dev_id]
            clock_dev.updateStateOnServer(key="lastButtonPress", value=button_name)
            self.awtrixLogger.info(f"Button press '{button_name}' on '{clock_dev.name}'")

        except Exception as exception_error:
            self.exception_handler(exception_error, True)

    def handle_stats(self, awtrix_prefix, payload, firmware=awtrix_fw.FIRMWARE_AWTRIX3):
        """Process stats JSON from AWTRIX device and update Indigo device states."""
        try:
            clock_dev_id = self._get_clock_dev_id_for_prefix(awtrix_prefix)
            if clock_dev_id is None:
                if self.globals[DEBUG]:
                    self.awtrixLogger.debug(f"No clock device found for AWTRIX prefix: {awtrix_prefix}")
                return

            try:
                stats = json.loads(payload)
            except json.JSONDecodeError as json_error:
                self.awtrixLogger.warning(f"Invalid JSON in stats payload: {json_error}")
                return

            # Record stats timestamp for staleness detection
            self.globals[AX_CLOCKS][clock_dev_id][LAST_STATS_TIMESTAMP] = time.time()

            clock_dev = indigo.devices[clock_dev_id]
            key_value_list = []

            # Add last stats time
            key_value_list.append({"key": "lastStatsTime", "value": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})

            # Map AWTRIX stats to Indigo states
            fw = awtrix_fw.module_for(firmware)
            neutral_stats = fw.parse_stats(stats)
            stats_states, warnings = clock_states.stats_to_states(neutral_stats)
            key_value_list.extend(stats_states)
            for warning in warnings:
                self.awtrixLogger.warning(warning)

            # Fetch settings via HTTP on first connect to get app enable/disable states
            ip_address = neutral_stats.get("ip_address", "")
            if ip_address and not self.globals[AX_CLOCKS].get(clock_dev_id, {}).get(SETTINGS_FETCHED, False):
                self._fetch_settings(clock_dev_id, ip_address, key_value_list, firmware)

            # Update connection status
            key_value_list.append({"key": "status", "value": "connected"})

            # Batch update all states
            if key_value_list:
                clock_dev.updateStatesOnServer(key_value_list)

            # Update state image based on matrix on/off
            if "matrix_on" in neutral_stats:
                if neutral_stats["matrix_on"]:
                    clock_dev.updateStateImageOnServer(indigo.kStateImageSel.TimerOn)
                else:
                    clock_dev.updateStateImageOnServer(indigo.kStateImageSel.TimerOff)

            # Update device address and the device list's Firmware column (dev.version), both
            # held in pluginProps; after the state update to avoid disruption from device restart
            new_address = ip_address if ip_address and clock_dev.address != ip_address else None
            firmware_version = neutral_stats.get("firmware_version", "")
            version_text = f"{fw.NAME} {firmware_version}" if firmware_version else ""
            new_version = version_text if version_text and getattr(clock_dev, "version", "") != version_text else None
            if new_address or new_version:
                props = clock_dev.pluginProps
                if new_address:
                    props["address"] = new_address
                if new_version:
                    props["version"] = new_version
                clock_dev.replacePluginPropsOnServer(props)
                clock_dev.refreshFromServer()

            self._note_firmware(clock_dev, firmware, neutral_stats.get("firmware_version", ""))

            if self.globals[DEBUG]:
                self.awtrixLogger.debug(f"Updated stats for '{clock_dev.name}': {len(key_value_list)} states")

        except Exception as exception_error:
            self.exception_handler(exception_error, True)

    def _note_firmware(self, clock_dev, firmware, version):
        """Record which firmware a clock runs; log and update the state when it changes."""
        clock_details = self.globals[AX_CLOCKS].get(clock_dev.id)
        if clock_details is None:
            return
        name = awtrix_fw.module_for(firmware).NAME
        if clock_details.get(CLOCK_FIRMWARE) != firmware:
            clock_details[CLOCK_FIRMWARE] = firmware
            self.awtrixLogger.info(f"'{clock_dev.name}' is running {name} {version}".rstrip())
        if clock_dev.states.get("firmware", "") != name:
            clock_dev.updateStateOnServer(key="firmware", value=name)

    def _clock_for_prefix(self, awtrix_prefix):
        """(clock_dev_id, clock_dev) for a prefix, or (None, None)."""
        clock_dev_id = self._get_clock_dev_id_for_prefix(awtrix_prefix)
        if clock_dev_id is None:
            return None, None
        return clock_dev_id, indigo.devices[clock_dev_id]

    def handle_ng_settings(self, awtrix_prefix, payload):
        """AWTRIX NG publishes its settings (retained) on state/settings."""
        try:
            clock_dev_id, clock_dev = self._clock_for_prefix(awtrix_prefix)
            if clock_dev is None:
                return
            try:
                settings = json.loads(payload)
            except json.JSONDecodeError as json_error:
                self.awtrixLogger.warning(f"Invalid JSON in settings from '{clock_dev.name}': {json_error}")
                return
            self.globals[AX_CLOCKS][clock_dev_id]["cached_settings"] = settings
            key_value_list = clock_states.settings_to_states(fw_ng.parse_settings(settings))
            if key_value_list:
                clock_dev.updateStatesOnServer(key_value_list)
            if self.globals[DEBUG]:
                self.awtrixLogger.debug(f"Updated settings for '{clock_dev.name}'")
        except Exception as exception_error:
            self.exception_handler(exception_error, True)

    def handle_ng_capabilities(self, awtrix_prefix, payload):
        """AWTRIX NG publishes effects, transitions etc. (retained) on state/capabilities."""
        try:
            clock_dev_id, clock_dev = self._clock_for_prefix(awtrix_prefix)
            if clock_dev is None:
                return
            try:
                capabilities = fw_ng.parse_capabilities(json.loads(payload))
            except (json.JSONDecodeError, AttributeError):
                return
            self.globals[AX_CLOCKS][clock_dev_id]["cached_effects"] = capabilities["effects"]
            self.globals[AX_CLOCKS][clock_dev_id]["cached_transitions"] = capabilities["transitions"]
            if self.globals[DEBUG]:
                self.awtrixLogger.debug(f"Cached {len(capabilities['effects'])} effects and "
                                        f"{len(capabilities['transitions'])} transitions for '{clock_dev.name}'")
        except Exception as exception_error:
            self.exception_handler(exception_error, True)

    def handle_ng_availability(self, awtrix_prefix, payload):
        """AWTRIX NG availability (retained, also its MQTT last will): online / offline."""
        try:
            clock_dev_id, clock_dev = self._clock_for_prefix(awtrix_prefix)
            if clock_dev is None:
                return
            if payload.strip() == "offline":
                if clock_dev.states.get("status", "") != "offline":
                    clock_dev.updateStatesOnServer([
                        {"key": "status", "value": "offline"},
                        {"key": "onOffState", "value": False},
                        {"key": "brightnessLevel", "value": 0, "uiValue": "offline"},
                    ])
                    clock_dev.updateStateImageOnServer(indigo.kStateImageSel.TimerOff)
                    self.awtrixLogger.warning(f"'{clock_dev.name}' reports it is offline")
            elif self.globals[DEBUG]:
                self.awtrixLogger.debug(f"'{clock_dev.name}' availability: {payload}")
        except Exception as exception_error:
            self.exception_handler(exception_error, True)

    def handle_ng_error(self, awtrix_prefix, payload):
        """AWTRIX NG reports every rejected command on event/error."""
        try:
            clock_dev_id, clock_dev = self._clock_for_prefix(awtrix_prefix)
            if clock_dev is None:
                return
            error = fw_ng.parse_error(payload)
            if error is not None:
                self.awtrixLogger.warning(f"'{clock_dev.name}' rejected a command: {fw_ng.format_error(error)}")
        except Exception as exception_error:
            self.exception_handler(exception_error, True)

    def handle_ng_result(self, awtrix_prefix, topic, payload):
        """Reply to each command on <cmd topic>/result. Failures are also sent on event/error,
        which logs them, so results are only logged in debug."""
        try:
            if self.globals[DEBUG]:
                clock_dev_id, clock_dev = self._clock_for_prefix(awtrix_prefix)
                if clock_dev is None:
                    return
                error = fw_ng.parse_error(payload)
                outcome = "ok" if error is None else fw_ng.format_error(error)
                command = topic[len(awtrix_prefix) + 1:-len("/result")]
                self.awtrixLogger.debug(f"'{clock_dev.name}' {command}: {outcome}")
        except Exception as exception_error:
            self.exception_handler(exception_error, True)

    def handle_effects_list(self, awtrix_prefix, payload):
        """Cache the list of available effects."""
        try:
            clock_dev_id = self._get_clock_dev_id_for_prefix(awtrix_prefix)
            if clock_dev_id is None:
                return

            try:
                effects = json.loads(payload)
                if clock_dev_id in self.globals[AX_CLOCKS]:
                    self.globals[AX_CLOCKS][clock_dev_id]["cached_effects"] = effects
                    if self.globals[DEBUG]:
                        self.awtrixLogger.debug(f"Cached {len(effects)} effects for device {clock_dev_id}")
            except json.JSONDecodeError:
                pass

        except Exception as exception_error:
            self.exception_handler(exception_error, True)

    def handle_transitions_list(self, awtrix_prefix, payload):
        """Cache the list of available transitions."""
        try:
            clock_dev_id = self._get_clock_dev_id_for_prefix(awtrix_prefix)
            if clock_dev_id is None:
                return

            try:
                transitions = json.loads(payload)
                if clock_dev_id in self.globals[AX_CLOCKS]:
                    self.globals[AX_CLOCKS][clock_dev_id]["cached_transitions"] = transitions
                    if self.globals[DEBUG]:
                        self.awtrixLogger.debug(f"Cached {len(transitions)} transitions for device {clock_dev_id}")
            except json.JSONDecodeError:
                pass

        except Exception as exception_error:
            self.exception_handler(exception_error, True)

    def handle_loop_info(self, awtrix_prefix, payload):
        """Cache the current app loop list."""
        try:
            clock_dev_id = self._get_clock_dev_id_for_prefix(awtrix_prefix)
            if clock_dev_id is None:
                return

            try:
                loop_info = json.loads(payload)
                if clock_dev_id in self.globals[AX_CLOCKS]:
                    self.globals[AX_CLOCKS][clock_dev_id]["cached_loop"] = loop_info
                    if self.globals[DEBUG]:
                        self.awtrixLogger.debug(f"Cached app loop for device {clock_dev_id}")
            except json.JSONDecodeError:
                pass

        except Exception as exception_error:
            self.exception_handler(exception_error, True)
