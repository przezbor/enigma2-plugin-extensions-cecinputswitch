# CecInputSwitch

[![Tests](https://github.com/przezbor/enigma2-plugin-extensions-cecinputswitch/actions/workflows/tests.yml/badge.svg)](https://github.com/przezbor/enigma2-plugin-extensions-cecinputswitch/actions/workflows/tests.yml)
[![License: GPL-2.0-or-later](https://img.shields.io/badge/license-GPL--2.0--or--later-blue.svg)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/przezbor/enigma2-plugin-extensions-cecinputswitch)](https://github.com/przezbor/enigma2-plugin-extensions-cecinputswitch/releases/latest)

[English](README.md) | **Deutsch** | [Ausführliches deutsches Handbuch](CecInputSwitch/README.txt)

Enigma2-Plugin, das die Box in den **normalen Standby** versetzt, wenn ein CEC-Audio-/HDMI-Switch (Soundbar oder AVR) per HDMI-CEC von unserem Eingang auf einen anderen Eingang umschaltet. Es werden **keine CEC-Standby-Befehle** an TV oder Switch gesendet. Optional weckt das Plugin die Box wieder, wenn der Switch auf unseren Eingang zurückwechselt.

Entwickelt und getestet mit einer **JBL Bar 5.1** (CEC Audio System, logische Adresse 5) zwischen TV und **GigaBlue X2** unter **openATV**. Der generische Routing-Kern ist für CEC-Switches ausgelegt; die JBL-spezifischen Workarounds sind optional und konfigurierbar.

## Funktionen

- Nur normaler Standby (niemals Deep Standby) über den nativen Enigma2-Pfad `hdmi_cec.standby()` mit `tv_skip_messages=True`, sodass keine CEC-Standby-Meldungen an TV oder Switch gehen.
- Generische Routing-Regeln für jeden Absender:
  - wach: `Routing Change` mit `old == own` und `new != own` löst normalen Standby aus;
  - normaler Standby (mit `wake_on_return=true`): `Routing Change` mit `new == own` weckt die Box.
- Konfigurierbare Switch-Parameter:
  - `switch_la` (Default `5`, `-1` deaktiviert die switch-spezifische Auswertung);
  - `switch_pa` (Default `auto`, abgeleitet als `own & 0xF000`; explizit z. B. `2.0.0.0`);
  - `switch_stale_routing` (Default `false`): jedes Routing Change des Switches mit `new != own` gilt wach als Verlassen unseres Eingangs, auch bei veralteter `old`-PA (JBL-Eigenheit).
- Optionaler `setsam_fallback`-Workaround (Default `false`): `Set System Audio Mode 1` (`0x72 01`) des Switches gilt als Quellenwechsel. Im Standby fragt das Plugin per Broadcast-`Routing Change` (`0.0.0.0 -> switch_pa`) nach; geweckt wird nur, wenn die `Routing Information` (`0x81`) unsere eigene PA meldet.
- Guards (`setsam_guard_ms`) und Abfragefenster (`setsam_query_window_ms`) gegen Fehlauslösungen durch Wake-/Startup-/Reconnect-Handshakes.
- Ändert keine Enigma2- oder TV-Einstellungen und niemals `/etc/enigma2/settings` oder `handle_tv_input`.

## Getestetes Setup

| Komponente | Getestet mit |
| --- | --- |
| Receiver | GigaBlue X2 |
| Image | openATV |
| CEC-Switch | JBL Bar 5.1 (LA 5) |
| TV | Toshiba Regza |
| Topologie | TV HDMI 1 (`1.0.0.0`) -> JBL Bar 5.1 -> Receiver (`1.1.0.0`) |

Andere Enigma2-Receiver, Images und CEC-Switches können mit den generischen Routing-Regeln funktionieren. Rückmeldungen zu anderen Setups sind willkommen.

## Installation

### Aus dem Release-ZIP

Das neueste Release von der [Releases-Seite](https://github.com/przezbor/enigma2-plugin-extensions-cecinputswitch/releases/latest) herunterladen und `CecInputSwitch/` nach

```
/usr/lib/enigma2/python/Plugins/Extensions/
```

entpacken.

### Manuelle Installation

Das Verzeichnis `CecInputSwitch` auf den Receiver kopieren:

```
/usr/lib/enigma2/python/Plugins/Extensions/CecInputSwitch/
    __init__.py
    plugin.py
    README.txt
```

Optional `cecinputswitch.conf` nach `/etc/enigma2/cecinputswitch.conf` kopieren und an das eigene Setup anpassen. Danach die Enigma2-GUI (oder den Receiver) neu starten.

## Konfiguration

`/etc/enigma2/cecinputswitch.conf` verwendet `key=value`-Zeilen; `#` beginnt einen Kommentar. Änderungen greifen beim nächsten ausgewerteten CEC-Frame. Fehlende oder ungültige Werte fallen auf die Defaults zurück.

| Schlüssel | Default | Beschreibung |
| --- | --- | --- |
| `enabled` | `true` | Plugin aktivieren. |
| `delay_seconds` | `0` | Verzögerung vor dem normalen Standby (0..3600). Rückkehr auf unseren Eingang storniert einen laufenden Timer nicht. |
| `debounce_ms` | `1000` | Wiederholte Trigger/Wakes innerhalb dieses Fensters ignorieren (0..600000). |
| `wake_on_return` | `false` | Aus normalem Standby wecken, wenn das Routing/der Eingang auf unsere eigene PA zurückkehrt. |
| `switch_la` | `5` | Logische Adresse des CEC-Switches (-1..14; `5` = CEC Audio System; `-1` deaktiviert die switch-spezifische Auswertung). |
| `switch_pa` | `auto` | Physische Adresse des Switches (`auto` = `own & 0xF000`) oder explizit z. B. `2.0.0.0`. `0.0.0.0` ist ungültig. |
| `switch_stale_routing` | `false` | Routing Changes des Switches mit `old != own` wach als Verlassen unseres Eingangs werten. Für JBL Bar 5.1 empfohlen. |
| `setsam_fallback` | `false` | `Set System Audio Mode 1` des Switches als Quellenwechsel werten; nutzt im Standby eine Routing-Abfrage. Für JBL Bar 5.1 empfohlen. |
| `setsam_guard_ms` | `10000` | Guard-Fenster in ms (0..600000; `0` deaktiviert die Guards). |
| `setsam_query_window_ms` | `2000` | Timeout in ms für die `Routing Information`-Antwort auf die Standby-Abfrage (0..600000; `0` deaktiviert SetSAM-Wake). |

### Beispielkonfiguration (getestetes JBL Bar 5.1 Setup)

Die mitgelieferte [`cecinputswitch.conf`](cecinputswitch.conf) enthält die Einstellungen für die JBL Bar 5.1 (Receiver auf HDMI 1, eigene PA `1.1.0.0`):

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

Mit `switch_pa=auto` und eigener PA `1.1.0.0` wird die Standby-Abfrage als `0.0.0.0 -> 1.0.0.0` (`00001000`) gesendet. Bei einem Receiver auf HDMI 2 (`own 2.1.0.0`) wird `2.0.0.0` abgeleitet; mit `switch_pa=3.0.0.0` wird `3.0.0.0` abgefragt.

## Funktionsweise

Das Plugin hängt sich an den bestehenden CEC-Empfang (`eHdmiCEC.getInstance().messageReceived`) und wertet `Routing Change`-Frames (`0x80`) aus. Für die switch-spezifischen Workarounds beobachtet es zusätzlich `Set System Audio Mode` (`0x72`), `Routing Information` (`0x81`), `Report Physical Address` (`0x84`) und das `Give OSD Name` (`0x46`) des TVs.

- **Standard-Routing:** Jeder Absender, dessen `Routing Change` unsere eigene PA verlässt (`old == own`, `new != own`), löst wach normalen Standby aus. Ein `Routing Change` auf unsere eigene PA (`new == own`) weckt bei `wake_on_return=true` aus dem normalen Standby.
- **Stale-Routing (`switch_stale_routing`):** Routing Changes von `switch_la` mit `new != own` gelten wach als Verlassen unseres Eingangs, auch wenn `old != own` ist. Das entspricht dem beobachteten Verhalten der JBL Bar 5.1 nach Receiver-Neustarts.
- **SetSAM-Fallback (`setsam_fallback`):** `Set System Audio Mode 1` von `switch_la` gilt wach als Verlassen unseres Eingangs. Im Standby löst es eine Broadcast-Routing-Abfrage an `switch_pa` aus; geweckt wird nur, wenn der Switch innerhalb von `setsam_query_window_ms` mit unserer eigenen PA antwortet. Guards unterdrücken Startup-/Reconnect-Handshakes.
- **Keine CEC-Standby-Befehle:** Für den Standby wird `hdmi_cec.tv_skip_messages = True` gesetzt und anschließend `hdmi_cec.standby()` aufgerufen – identisch zum nativen Enigma2-Pfad mit `handle_tv_input=standby` und Delay 0. Die ausführliche Analyse steht in [`CecInputSwitch/README.txt`](CecInputSwitch/README.txt).

## Logging

Das Plugin schreibt nach `/home/root/logs/cecinputswitch.log` mit Rotation bei 256 KiB (2 Backups). Geloggt werden Start/Stopp, Routing-Frames, ausgewertete Switch-Frames, Guard-/Pending-/Antwort-Entscheidungen, Konfigurationswarnungen sowie Standby-/Wake-Aktionen.

Beispiel-Startlog:

```text
plugin started (own PA 1.1.0.0, enabled=True, delay_seconds=0, debounce_ms=1000, wake_on_return=True, switch_la=5, switch_pa=auto, switch_stale_routing=True, setsam_fallback=True, setsam_guard_ms=10000, setsam_query_window_ms=2000)
RX 0x72 Set System Audio Mode from LA 05: len=1 value=1
ignored: switch Set System Audio Mode 1 within switch Report Physical Address guard (133 ms < 10000 ms)
```

## Fehlerbehebung

- Die Startzeile in `/home/root/logs/cecinputswitch.log` prüfen: Sie zeigt die erkannte `own PA` und alle aktiven Einstellungen.
- Bei anderen Switches mit den Defaults beginnen (`switch_stale_routing=false`, `setsam_fallback=false`) und prüfen, ob der Switch korrekte `Routing Change`-Frames (`0x80`) sendet.
- Bei falscher logischer oder physischer Switch-Adresse `switch_la` und `switch_pa` anpassen.
- Meldet eine JBL Bar 5.1 unsere PA nicht als alte Adresse, `switch_stale_routing=true` aktivieren; sendet sie nur `Set System Audio Mode 1` statt Routing Changes, `setsam_fallback=true` aktivieren.
- Issue mit Receiver/Image, Switch-Modell, Konfiguration und relevanten Logzeilen öffnen: [Bug Report](https://github.com/przezbor/enigma2-plugin-extensions-cecinputswitch/issues/new?template=bug_report.yml) / [Feature Request](https://github.com/przezbor/enigma2-plugin-extensions-cecinputswitch/issues/new?template=feature_request.yml).

## Tests

Die Offline-Unit-Tests verwenden Enigma2-Stubs und laufen auf jedem Python 3. GitHub Actions führt sie auf Python 3.9, 3.11 und 3.13 aus.

```
python3 -B -m unittest discover -s . -p "test_plugin.py"
```

Unter Windows: `py -3 -B -m unittest discover -s . -p "test_plugin.py"`.

## Hinweise und Grenzen

- Das Plugin wertet nur CEC-Kontrollnachrichten aus; der ARC-Audiokanal selbst ist an der Box nicht lesbar.
- `setsam_fallback` und `switch_stale_routing` sind Heuristiken aus dem beobachteten Verhalten der JBL Bar 5.1. Andere Switches kommen möglicherweise mit den generischen Routing-Regeln allein aus.
- Das Plugin filtert oder unterdrückt keine eingehenden CEC-Frames des TVs (z. B. einen TV-eigenen CEC-Standby); es vermeidet nur eigene CEC-Standby-Befehle.
- Deep Standby kann nicht geweckt werden; das Plugin läuft nur, solange Enigma2 aktiv ist.

## Changelog

Siehe [CHANGELOG.md](CHANGELOG.md).

## Lizenz

GPL-2.0-or-later. Siehe [LICENSE](LICENSE).
