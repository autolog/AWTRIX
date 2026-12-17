# Tests

No network, no Indigo, no clock. Standard-library `unittest`, so they also run under pytest.

```bash
python3 -m unittest discover -s tests -v
```

| File | What it covers |
|---|---|
| `test_awtrix_fw_awtrix3.py` | `awtrix_fw.awtrix3` message builders and stats/settings/topic parsing (imports nothing from Indigo) |
| `test_awtrix_fw_awtrix_ng.py` | `awtrix_fw.awtrix_ng` builders, AWTRIX 3 raw translation, parsing of the recorded NG messages, same interface as `awtrix3` |
| `test_awtrix_ng_plugin.py` | The plugin driving an NG clock: every recorded action scenario must send only documented NG topics and keys; NG stats/settings/errors/availability handling |
| `test_device_comm_props.py` | Saving a clock's address or version (written by the plugin) does not restart the device; other prop changes do |
| `test_clock_states.py` | `clock_states`: neutral clock data to Indigo state updates |
| `test_regression_awtrix3.py` | The whole plugin, run through stand-in `indigo`/`paho`/`cryptography` modules (`indigo_harness.py`), must reproduce `golden/awtrix3_behaviour.json` exactly |

`golden/awtrix3_behaviour.json` was recorded from plugin 2026.0.18 before the firmware
refactor (`record_golden.py`, scenarios in `regression_cases.py`). Do not re-record it to
make a failing test pass. Deliberate behaviour changes are listed (and excluded) at the top of
`test_regression_awtrix3.py`, each with the test that covers the new behaviour.

Fixtures: `fixtures/awtrix_ng/` are real (sanitised) NG 1.3.0 messages; `fixtures/awtrix3/`
are synthesised (see each README).
