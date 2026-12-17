# AWTRIX NG fixtures

Recorded from a Ulanzi TC001 running AWTRIX NG 1.3.0 (clock A, prefix `awtrix_a`) on
17 Dec 2026, one file per topic (latest message seen in a 25-second capture).

Sanitised: `uid`, `ipAddress`, `macAddress`, `hostname`, every `host` (Wi-Fi network
name, broker name) and `endpoint` are replaced with placeholder values
(documentation addresses 192.0.2.x, all-zero MAC/uid). Everything else is verbatim.

`http_apps.json`: `GET /api/v1/apps` from clock A (NG 1.3.0), 17 Dec 2026. The body holds no
identifiers; only the URL's address is replaced. NG reports built-in app on/off only here
(no MQTT topic), so the plugin reads it once per clock, like AWTRIX 3's `/api/settings`.
