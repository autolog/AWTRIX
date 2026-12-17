# AWTRIX 3 vs AWTRIX NG — what differs

Reference for the Indigo plugin. Written 17 Dec 2026.

Sources: the NG migration guide and the NG ESP32 reference pages for MQTT, payload,
settings, device and system (https://blueforcer.github.io/awtrix-ng/esp32/...), the
AWTRIX 3 API page, and a real capture from clock A running **NG 1.3.0** on a Ulanzi TC001.

Legend: **[seen]** = confirmed on the real clock; **[docs]** = from the NG docs only,
not yet confirmed on hardware.

## 1. Telling the firmwares apart

| Signal | AWTRIX 3 | AWTRIX NG |
|---|---|---|
| Stats topic | `{p}/stats` | `{p}/state/device` (retained) **[seen]** |
| Firmware field | `version` e.g. `"0.98"` | `boardType: "awtrixng"` plus `version` e.g. `"1.3.0"` **[seen]** |
| Availability | none | `{p}/availability` = `online` / `offline`, retained, LWT **[seen]** |
| Prefix echo | none | `{p}/state/prefix` = the prefix, retained **[seen]** |

Rule: a message on `{p}/state/device` whose JSON has `boardType == "awtrixng"` means NG;
a message on `{p}/stats` means AWTRIX 3. A subscription to `{p}/#` sees both, and NG's
retained topics arrive the moment you subscribe.

## 2. Topics published by the clock

| AWTRIX 3 | AWTRIX NG | Notes |
|---|---|---|
| `{p}/stats` (every ~10 s) | `{p}/state/device` | Every `statsInterval` (default 10 s) **[seen]**, plus immediately on power/indicator change **[docs]** |
| `{p}/stats/currentApp` | `{p}/state/apps/active` | Plain string, retained **[seen]** |
| `{p}/stats/buttonLeft` etc. | `{p}/state/buttons/left` / `select` / `right` | Payload `"1"` press, `"0"` release; not retained **[seen]** (left, right) |
| `{p}/stats/effects`, `/transitions` | `{p}/state/capabilities` | One retained JSON with effects, transitions, overlays, palettes, fonts, audio support **[seen]** |
| — | `{p}/state/settings` | Retained JSON of all display settings **[seen]**. No MQTT read command; this is it |
| — | `{p}/state/audio` | Retained JSON of radio/app/alert playback state **[seen]** |
| — | `{p}/state/screen` | Reply to `cmd/screen/get` **[docs]** |
| — | `<cmd topic>/result` | `{"ok":true}` or an error body, for every command **[docs]** |
| — | `{p}/event/error` | Rejected commands **[docs]** |

## 3. Stats keys (`stats` → `state/device`)

| AWTRIX 3 | NG | Notes |
|---|---|---|
| `bat` | `batteryPercent` | Left out if the board has no battery pin. Clock A reported 8% at 3.66 V, which looks under-calibrated; check before relying on it **[seen]** |
| `bat_raw` | `batteryPinMillivolts` | Pin voltage after the divider; real voltage is `batteryVoltage` (V) **[seen]** |
| — | `lowBattery` | bool **[seen]** |
| `lux` | `lightLevel` | Relative percentage, not lux (float) **[seen]** |
| `ldr_raw` | `ldrRaw` | 0–4095 **[seen]** |
| `ram` | `freeHeapBytes` | Also `minFreeHeapBytes`, `largestFreeBlockBytes` **[seen]** |
| `bri` | `brightness` | 0–255 **[seen]** |
| `temp` | `temperature` | Always °C, float **[seen]** |
| `hum` | `humidity` | **[seen]** |
| `uptime` | `uptimeSeconds` | **[seen]** |
| `wifi_signal` | `wifiRssi` | dBm **[seen]** |
| `messages` | `messageCount` | **[seen]** |
| `version` | `version` | **[seen]** |
| `indicator1`..`3` | `indicators` | Array of 3 `{on, color, blinkMs, fadeMs}` **[seen]** |
| `app` | `currentApp` | **[seen]** |
| `matrix` | `matrixPower` | **[seen]** |
| `uid` | `uid` | Now the bare MAC-derived id (12 hex), not `awtrix_xxxxxx` **[seen]** |
| `ip_address` | `ipAddress` | **[seen]** |

New in NG **[seen]**: `boardType`, `soc`, `updateImage`, `macAddress`, `hostname`,
`resetReason`, `fps`, `scriptingRunning`, `scriptHeapPool`, `scriptHeapBudgetBytes`,
and nested `wifi`, `mqtt`, `mirror` status objects. Note `wifi.host` holds the
**Wi-Fi network name** and `mqtt.host` the broker name: blank both in logs and fixtures.

## 4. Commands sent to the clock

All under `{p}/cmd/`. **[docs]** throughout until tested.

| AWTRIX 3 | AWTRIX NG |
|---|---|
| `notify` | `cmd/notify` |
| `notify/dismiss` | `cmd/notify/dismiss` (also `cmd/notify/dismiss/<name>`) |
| `custom/<app>` | `cmd/apps/pushed/<app>`; name `[A-Za-z0-9_-]{1,32}`; empty payload or `{}` deletes |
| `switch` | `cmd/apps/switch` (bare name, or `{"name":..,"fast":bool}`) |
| `nextapp` / `previousapp` | `cmd/apps/next` / `cmd/apps/previous` |
| `indicator1`..`3` | `cmd/indicators/1`..`3` (`color`, `blinkMs`, `fadeMs`) |
| `moodlight` | `cmd/display/moodlight` |
| `power` | `cmd/display` with `{"power": bool}` |
| `settings` | `cmd/settings` (partial JSON; all-or-nothing) |
| `sleep` (seconds) | `cmd/device/sleep` with `{"durationMs": ms}` |
| `sound`, `rtttl` | `cmd/audio/play` (name string, or `{"rtttl":..}`, `{"file":..}`, `{"track":n}`) |
| `reboot` | `cmd/device/reboot` |
| `sendscreen` | `cmd/screen/get` (reply on `state/screen`) |
| built-in app toggles via settings `TIM`/`DAT`/`TEMP`/`HUM`/`BAT` | `cmd/apps/<name>/enabled` |
| — | `cmd/apps/order`, `cmd/apps/<name>/config`, `cmd/settings/reset`, `cmd/audio/stop` |

Built-in app names on the real clock **[seen]**: `Time`, `Date`, `Temperature`,
`Humidity`, `Battery`.

Behaviour: an unknown topic gets no reply at all (a typo fails silently); commands are
capped at 8192 bytes; messages over 64 KiB make the clock reconnect.

## 5. App and notification payload keys

**NG rejects the whole payload (422) if it contains any unknown key.** AWTRIX 3 ignored
unknown keys. **[docs]**

| AWTRIX 3 | AWTRIX NG |
|---|---|
| `text` (string or `[{"t":..,"c":..}]`) | `text` (string or `[{"text":..,"color":..}]`; a piece without `color` is white) |
| `color` | `textColor` |
| `rainbow` | `palette: "Rainbow"` + `textColor: "palette"` |
| `gradient` | `palette` + `textColor: "palette"` |
| `duration` (s) | `durationMs` (ms; 0 = global `appDurationMs`) |
| `lifetime` (s) / `lifetimeMode` | `lifetimeMs` (ms; 0 = forever) / `lifetimeExpiry` `remove` (default) or `mark` |
| `repeat` (-1 = off) | `repeat` (0 = off) |
| `noScroll`, `scrollSpeed` | `scroll` object: `mode`, `direction`, `entry`, `whenFits`, `speed`, `gap`, `holdMs` |
| `pushIcon` 0/1/2 | `iconMode` `fixed` / `pushOnce` / `push` |
| `center` | `textAlign` `start` / `center` / `end` |
| `textCase` 0/1/2 | `textCase` `inherit` / `upper` / `asTyped` |
| `textOffset` | `textOffsetX` |
| `blinkText` / `fadeText` | `textBlinkMs` / `textFadeMs` |
| `background` | `backgroundColor` |
| `progressC` / `progressBC` | `progressColor` / `progressTrackColor` |
| `bar` / `line` / `autoscale` | `barChart` / `lineChart` / `chartAutoscale` |
| `effectSettings.speed` / `.palette` / `.blend` | `effectSpeed` / `palette` / `paletteBlend` |
| `overlay` `"clear"` | `overlay` `""` |
| `draw` `dp`,`dl`,`dr`,`df`,`dc`,`dfc`,`dt`,`db` | `pixel`, `line`, `rect`, `rectFill`, `circle`, `circleFill`, `text`, `bitmap` (+ `pixels`) |
| `rtttl` / `loopSound` | `sound: {"rtttl":..}` / `sound: {"loop":true,..}` |
| `pos` | `cmd/apps/order` (once, for all apps) |
| `save`, `clients`, `topText`, `barBC` | removed. **Pushed apps do not survive a reboot.** |

Unchanged: `icon`, `progress`, `effect` (but names differ, see capabilities),
`overlay` names, `hold`, `stack`, `wakeup` (notifications only), `sound` as a name.
New: `name`, `font`, `textInFront`, `icons`, `iconGap`, `paletteSpan`, `paletteSpeed`.
Notification-only keys sent to a pushed app are an error. Icons must be GIF or JPEG.

## 6. Settings keys

Real `state/settings` from clock A is in `tests/fixtures/awtrix_ng/state_settings.json`.

| AWTRIX 3 | AWTRIX NG |
|---|---|
| `BRI` | `brightness` (0–255) **[seen]** |
| `ABRI` | `autoBrightness` **[seen]** |
| `ATIME` (s) | `appDurationMs` (ms) **[seen]** |
| `TEFF` (number) | `transitionEffect` (name, e.g. `"Rain"`; numbers rejected) **[seen]** |
| `TSPEED` | `transitionDurationMs` **[seen]** |
| `ATRANS` | `autoTransition` **[seen]** |
| `TCOL` | `textColor` (`"#RRGGBB"`) **[seen]** |
| `TMODE` | `timeMode` **[seen]** |
| `VOL` | `volume`, plus `appVolume`, `alertVolume`, `radioVolume` **[seen]** |
| `CEL` | `useCelsius` **[seen]** |
| `UPPERCASE` | `uppercase` **[seen]** |
| `BLOCKN` | `blockNavigation` **[seen]** |
| `SSPEED` | `scroll.speed` **[seen]** |
| `SOM`, `WD`, `WDCA`, `WDCI` | `weekdayBar.startOnMonday` / `.show` / `.activeColor` / `.inactiveColor` **[seen]** |
| `TIME_COL` etc. | `timeColor`, `dateColor`, `temperatureColor`, `humidityColor`, `batteryColor` (null = default) **[seen]** |
| `CHCOL`/`CBCOL`/`CTCOL` | `calendarHeaderColor` / `calendarBodyColor` / `calendarTextColor` **[seen]** |
| `TFORMAT` / `DFORMAT` | `time24h`, `timeLeadingZero`, `timeShowSeconds`, `timeShowAmPm`, `timeSeparatorMode`, `dateOrder`, `dateSeparator`, `dateYearMode`, ... **[seen]** |
| `CCORRECTION` / `CTEMP` | `colorCorrection` / `colorTint` (RGB, not Kelvin) **[seen]** |
| `TIM`, `DAT`, `TEMP`, `HUM`, `BAT` | not settings: set with `cmd/apps/<name>/enabled`, read with HTTP `GET /api/v1/apps` **[seen]** |
| — | `saturation`, `gamma`, `dateWeekdayBar`, `dateShowWeekday`, `dateMonthNames` **[seen]** |

## 7. HTTP

All routes move under `/api/v1/` (e.g. `/api/stats` → `/api/v1/device`,
`/api/settings` → `GET`/`PATCH /api/v1/settings`), with optional HTTP Basic auth.
**Recommendation: MQTT for NG, except one read.** Settings are retained on `state/settings`,
but built-in app on/off is only available from `GET /api/v1/apps` (optional HTTP Basic auth;
clock A has none).

## 8. Setup differences that bite

- MQTT is **off by default** after a fresh install; the prefix defaults to the uid.
- Converting from AWTRIX 3 needs a USB **Fresh install**, which wipes Wi-Fi, settings,
  icons and melodies. No documented OTA path from AWTRIX 3, and no way back without a
  full flash backup taken first.
- Default time zone is Berlin; set it (UK: `GMT0BST,M3.5.0/1,M10.5.0`).
- Licence: PolyForm Noncommercial 1.0.0.

## How the plugin handles it (2026.0.20)

- `awtrix_fw/awtrix_ng.py` has the same builder and parser names as `awtrix3.py`.
  `awtrix_fw.classify_topic` recognises either firmware's topics; a clock's firmware is
  detected from its first stats message and kept in the new `firmware` device state
  (so it is known straight after a restart). Until then AWTRIX 3 is assumed. From 2026.0.21
  the device list's Firmware column (`dev.version`) shows e.g. "AWTRIX NG 1.3.0" / "AWTRIX 3 0.98".
- Values the Indigo actions still give in AWTRIX 3 units are converted: seconds to ms,
  transition-effect numbers 0-10 to names (same order in both firmwares), rainbow to
  `palette: "Rainbow"` + `textColor: "palette"`, "no scroll" to `scroll: "static"`.
- Built-in app on/off uses `cmd/apps/<name>/enabled`; no reboot is sent for NG.
- Settings come from retained `state/settings`. NG reports built-in app on/off **only** over
  HTTP `GET /api/v1/apps` (no MQTT topic exists; confirmed in the MQTT reference's complete
  topic list), so from 2026.0.23 the plugin reads it once per clock on the first stats, the
  same way it reads `/api/settings` from AWTRIX 3. Apps with `present: false` (no sensor) are
  left out rather than shown as disabled. **[seen]** on clock A: all five built-ins present.
- From 2026.0.24 NG settings also fill the states `transitionEffect`, `transitionSpeed`,
  `scrollSpeed`, `autoTransition`, `autoBrightness`, `uppercase`, `useCelsius`, `textColor`
  (one per Update Settings control). AWTRIX 3 clocks leave them empty for now: their HTTP
  settings use different formats that have not been checked against a real clock.
- From 2026.0.25 the Update Settings "Transition Effect" menu is built per clock: an NG
  clock lists the names from its `state/capabilities`; AWTRIX 3 (or an NG clock not yet
  heard from) gets the numbered list. Numbers still work on NG and names on AWTRIX 3.
- `event/error` is logged as a warning naming the clock, code, message and field.
  `<cmd>/result` is logged only in debug. `availability = offline` marks the clock offline.
- Send Raw JSON to an NG clock: an AWTRIX 3 `custom/<name>` or `notify` message is
  translated (keys, units, coloured text pieces `{"t","c"}` to `{"text","color"}` with
  `#` added); keys NG has no equivalent for are left out with a warning. Other non-`cmd/`
  topics are sent unchanged with a warning that NG ignores them. This keeps existing
  automations that push custom apps through Raw JSON working when a clock moves to NG.
  **[seen]** on clock B: an existing `custom/<name>` automation, translated to
  `cmd/apps/pushed/<name>`, displays as it did on AWTRIX 3.
- Volume: AWTRIX 3 is 0-30, NG 0-100. Passed through unchanged; NG rejects out-of-range.

## Still to confirm on hardware

Confirmed 17 Dec 2026: firmware detection, NG stats/settings parsing, and `cmd/settings`
`{"brightness": n}` (accepted, no `event/error`), and the button topics
`state/buttons/left|right` (one press logged per press; the release "0" is ignored as intended), and `cmd/notify`
from the Send Notification action (shown on the clock, no `event/error`).


Every other `cmd/...` topic and payload, the `<cmd>/result` and `event/error`
shapes, coloured text pieces, built-in app enable/disable, and battery calibration.
