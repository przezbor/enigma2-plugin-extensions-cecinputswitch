# CecInputSwitch

[![Tests](https://github.com/przezbor/enigma2-plugin-extensions-cecinputswitch/actions/workflows/tests.yml/badge.svg)](https://github.com/przezbor/enigma2-plugin-extensions-cecinputswitch/actions/workflows/tests.yml)
[![License: GPL-2.0-or-later](https://img.shields.io/badge/license-GPL--2.0--or--later-blue.svg)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/przezbor/enigma2-plugin-extensions-cecinputswitch)](https://github.com/przezbor/enigma2-plugin-extensions-cecinputswitch/releases/latest)
[![Python 3](https://img.shields.io/badge/python-3.x-3776AB.svg)](https://www.python.org/)

**English** | [Deutsch](README.de.md) | [Detailed German manual](CecInputSwitch/README.txt)

Enigma2 plugin that puts the receiver into **normal standby** when a CEC audio/HDMI switch (soundbar or AVR) routes away from the receiver's HDMI input, without sending any CEC standby commands to the TV or switch. It can optionally wake the receiver again when the switch routes back to our input.

Developed and tested with a **JBL Bar 5.1** (CEC Audio System, logical address 5) between a TV and a **GigaBlue X2** running **openATV**. The routing core is generic for CEC switches; the JBL-specific workarounds are opt-in and configurable.

## Features

- Normal standby only (never deep standby), using the native Enigma2 `hdmi_cec.standby()` path with `tv_skip_messages=True` so no CEC standby messages are sent to the TV or switch.
- Generic routing rules for any sender:
  - awake: `Routing Change` with `old == own` and `new != own` enters normal standby;
  - normal standby (with `wake_on_return=true`): `Routing Change` with `new == own` wakes the receiver.
- Configurable switch parameters:
  - `switch_la` (default `5`, `-1` disables switch-specific evaluation);
  - `switch_pa` (default `auto`, derived as `own & 0xF000`; can be set explicitly, e.g. `2.0.0.0`);
  - `switch_stale_routing` (default `false`): treat any routing change from the switch as leaving our input while awake, even with a stale `old` PA (JBL quirk).
- Optional `setsam_fallback` workaround (default `false`): treats `Set System Audio Mode 1` (`0x72 01`) from the switch as a source switch. In standby it queries the switch with a broadcast `Routing Change` (`0.0.0.0 -> switch_pa`) and wakes only if the switch's `Routing Information` (`0x81`) reports our own PA.
- Guards (`setsam_guard_ms`) and query window (`setsam_query_window_ms`) to suppress wake/startup/reconnect handshake false positives.
- Does not change any Enigma2 or TV settings, and never touches `/etc/enigma2/settings` or `handle_tv_input`.

## Tested setup

| Component | Tested with |
| --- | --- |
| Receiver | GigaBlue X2 |
| Image | openATV |
| CEC switch | JBL Bar 5.1 (LA 5) |
| TV | Toshiba Regza |
| Topology | TV HDMI 1 (`1.0.0.0`) -> JBL Bar 5.1 -> receiver (`1.1.0.0`) |

Other Enigma2 receivers, images and CEC switches may work with the generic routing rules. Feedback from other setups is welcome.

## Installation

### From the release ZIP

Download the latest release from the [releases page](https://github.com/przezbor/enigma2-plugin-extensions-cecinputswitch/releases/latest) and extract `CecInputSwitch/` into:

```
/usr/lib/enigma2/python/Plugins/Extensions/
```

### Manual installation

Copy the `CecInputSwitch` directory to the receiver:

```
/usr/lib/enigma2/python/Plugins/Extensions/CecInputSwitch/
    __init__.py
    plugin.py
    README.txt
```

Optionally copy `cecinputswitch.conf` to `/etc/enigma2/cecinputswitch.conf` and adapt it to your setup. Restart the Enigma2 GUI (or the receiver) to load the plugin.

## Configuration

`/etc/enigma2/cecinputswitch.conf` uses `key=value` lines; `#` starts a comment. Changes are applied at the next evaluated CEC frame. Missing or invalid values fall back to defaults.

| Key | Default | Description |
| --- | --- | --- |
| `enabled` | `true` | Enable the plugin. |
| `delay_seconds` | `0` | Delay before normal standby (0..3600). Returning to our input does not cancel a running timer. |
| `debounce_ms` | `1000` | Ignore repeated triggers/wakes within this window (0..600000). |
| `wake_on_return` | `false` | Wake from normal standby on routing/input returning to our own PA. |
| `switch_la` | `5` | Logical address of the CEC switch (-1..14; `5` = CEC Audio System; `-1` disables switch-specific evaluation). |
| `switch_pa` | `auto` | Physical address of the switch (`auto` = `own & 0xF000`) or an explicit PA such as `2.0.0.0`. `0.0.0.0` is invalid. |
| `switch_stale_routing` | `false` | Treat routing changes from the switch with `old != own` as leaving our input while awake. Recommended for JBL Bar 5.1. |
| `setsam_fallback` | `false` | Treat `Set System Audio Mode 1` from the switch as a source switch; uses a routing query in standby. Recommended for JBL Bar 5.1. |
| `setsam_guard_ms` | `10000` | Guard window for SetSAM fallback in ms (0..600000; `0` disables guards). |
| `setsam_query_window_ms` | `2000` | Timeout in ms for the switch's `Routing Information` answer to the standby query (0..600000; `0` disables SetSAM wake). |

### Example configuration (tested JBL Bar 5.1 setup)

The included [`cecinputswitch.conf`](cecinputswitch.conf) contains the settings used for the JBL Bar 5.1 (receiver on HDMI 1, own PA `1.1.0.0`):

```ini
enabled=true
delay_seconds=0
debounce_ms=1000
wake_on_return=true
switch_la=5
switch_pa=auto
switch_stale_routing=true
setsam_fallback=true
setsam_guard_ms=10000
setsam_query_window_ms=2000
```

With `switch_pa=auto` and own PA `1.1.0.0`, the standby query is sent as `0.0.0.0 -> 1.0.0.0` (`00001000`). For a receiver on HDMI 2 (`own 2.1.0.0`) it derives `2.0.0.0`; an explicit `switch_pa=3.0.0.0` queries `3.0.0.0`.

## How it works

The plugin listens to the existing CEC receive callback (`eHdmiCEC.getInstance().messageReceived`) and evaluates `Routing Change` (`0x80`) frames. For the switch-specific workarounds it also observes `Set System Audio Mode` (`0x72`), `Routing Information` (`0x81`), `Report Physical Address` (`0x84`) and the TV's `Give OSD Name` (`0x46`).

- **Standard routing:** any sender whose `Routing Change` leaves our own PA (`old == own`, `new != own`) triggers normal standby while awake. A `Routing Change` targeting our own PA (`new == own`) wakes from normal standby when `wake_on_return=true`.
- **Stale routing (`switch_stale_routing`):** routing changes from `switch_la` with `new != own` are treated as leaving our input even if `old != own`. This matches observed JBL Bar 5.1 behaviour after receiver restarts.
- **SetSAM fallback (`setsam_fallback`):** `Set System Audio Mode 1` from `switch_la` is treated as leaving our input while awake. In standby it triggers a broadcast routing query to `switch_pa`; the receiver wakes only if the switch answers with our own PA within `setsam_query_window_ms`. Guards suppress startup/reconnect handshakes.
- **No CEC standby commands:** standby uses `hdmi_cec.tv_skip_messages = True` followed by `hdmi_cec.standby()`, matching Enigma2's native path with `handle_tv_input=standby` and delay 0. See [`CecInputSwitch/README.txt`](CecInputSwitch/README.txt) for the detailed analysis.

## Logging

The plugin writes to `/home/root/logs/cecinputswitch.log` with rotation at 256 KiB (2 backups). It logs start/stop, routing frames, evaluated switch frames, guard/pending/answer decisions, config warnings and standby/wake actions.

Example startup log:

```text
plugin started (own PA 1.1.0.0, enabled=True, delay_seconds=0, debounce_ms=1000, wake_on_return=True, switch_la=5, switch_pa=auto, switch_stale_routing=True, setsam_fallback=True, setsam_guard_ms=10000, setsam_query_window_ms=2000)
RX 0x72 Set System Audio Mode from LA 05: len=1 value=1
ignored: switch Set System Audio Mode 1 within switch Report Physical Address guard (133 ms < 10000 ms)
```

## Troubleshooting

- Check the start line in `/home/root/logs/cecinputswitch.log`: it shows the detected `own PA` and all active settings.
- For other switches, start with the defaults (`switch_stale_routing=false`, `setsam_fallback=false`) and verify that the switch sends proper `Routing Change` frames (`0x80`).
- If the log shows the wrong logical or physical switch address, adjust `switch_la` and `switch_pa`.
- If a JBL Bar 5.1 does not report our PA as the old address, enable `switch_stale_routing=true`; if it only sends `Set System Audio Mode 1` instead of routing changes, enable `setsam_fallback=true`.
- Open an issue with your receiver/image, switch model, config and relevant log lines: [bug report](https://github.com/przezbor/enigma2-plugin-extensions-cecinputswitch/issues/new?template=bug_report.yml) / [feature request](https://github.com/przezbor/enigma2-plugin-extensions-cecinputswitch/issues/new?template=feature_request.yml).

## Tests

Offline unit tests use Enigma2 stubs and run on any Python 3. GitHub Actions runs them on Python 3.9, 3.11 and 3.13.

```
python3 -B -m unittest discover -s . -p "test_plugin.py"
```

On Windows, use `py -3 -B -m unittest discover -s . -p "test_plugin.py"`.

## Notes and limitations

- The plugin only listens to CEC control messages; the ARC audio channel itself cannot be monitored by the receiver.
- `setsam_fallback` and `switch_stale_routing` are heuristics derived from observed JBL Bar 5.1 behaviour. Other switches may work with the generic routing rules alone.
- The plugin does not filter or suppress incoming CEC frames from the TV (e.g. a TV sending its own CEC standby); it only avoids sending CEC standby commands itself.
- Deep standby cannot be woken; the plugin only runs while Enigma2 is active.

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## License

GPL-2.0-or-later. See [LICENSE](LICENSE).
