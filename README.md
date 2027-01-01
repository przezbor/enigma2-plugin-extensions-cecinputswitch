# CecInputSwitch

Enigma2 plugin that puts the receiver into normal standby when a CEC audio/HDMI switch (soundbar or AVR) routes away from the receiver's HDMI input, without sending any CEC standby commands to the TV or switch. It can optionally wake the receiver again when the switch routes back to our input.

Developed and tested with a **JBL Bar 5.1** (CEC Audio System, logical address 5) between a TV and a GigaBlue X2 running openATV. The routing core is generic for CEC switches; the JBL-specific workarounds are opt-in and configurable.

A detailed German manual is included in [`CecInputSwitch/README.txt`](CecInputSwitch/README.txt).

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

## Installation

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

## Logging

The plugin writes to `/home/root/logs/cecinputswitch.log` with rotation at 256 KiB (2 backups). It logs start/stop, routing frames, evaluated switch frames, guard/pending/answer decisions, config warnings and standby/wake actions.

## Tests

Offline unit tests use Enigma2 stubs and run on any Python 3:

```
py -3 -B -m unittest discover -s . -p "test_plugin.py"
```

(or `python3 -B -m unittest discover -s . -p "test_plugin.py"` on Linux/macOS).

## Notes and limitations

- The plugin only listens to CEC control messages; the ARC audio channel itself cannot be monitored by the receiver.
- `setsam_fallback` and `switch_stale_routing` are heuristics derived from observed JBL Bar 5.1 behaviour. Other switches may work with the generic routing rules alone.
- The plugin does not filter or suppress incoming CEC frames from the TV (e.g. a TV sending its own CEC standby); it only avoids sending CEC standby commands itself.
- Deep standby cannot be woken; the plugin only runs while Enigma2 is active.

## License

GPL-2.0-or-later. See [LICENSE](LICENSE).
