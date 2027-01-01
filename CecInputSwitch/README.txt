CecInputSwitch - Enigma2-Plugin fuer CEC-Audio-/HDMI-Switches
=============================================================

Zweck
-----
Versetzt die Box in den normalen Standby, wenn ein HDMI-CEC-Switch (z. B.
Soundbar oder AVR) per HDMI-CEC von unserem Eingang auf einen anderen Eingang
umschaltet. Es werden KEINE CEC-Standby-Befehle an TV oder Switch gesendet.
Es wird ausschliesslich normaler Standby ausgeloest, niemals Deep Standby.

Entwickelt und getestet mit einer JBL Bar 5.1 (CEC Audio System, logische
Adresse 5) zwischen TV und GigaBlue X2 (openATV). Die Grundfunktion ist
generisch fuer CEC-Switches ausgelegt; die Geraete-spezifischen Workarounds
sind optional und konfigurierbar.

Optional (wake_on_return=true) weckt das Plugin die Box aus dem normalen
Standby, wenn ein CEC-Switch per Routing Change auf unseren Eingang
zurueckwechselt.

Zusaetzlich gibt es zwei optionale Workarounds (Default jeweils false), weil
manche Switches - beobachtet bei der JBL Bar 5.1 - nicht immer ein
Routing Change senden und/oder als alte Adresse nicht zuverlaessig unsere
eigene PA melden:

- switch_stale_routing=true: Solange die Box wach ist, gilt jedes Routing
  Change des Switches mit new != own als Verlassen unseres Eingangs, auch
  wenn old nicht own ist.
- setsam_fallback=true: "Set System Audio Mode 1" (0x72 01) des Switches
  wird als Quellenwechsel gewertet. Im Standby fragt das Plugin per
  Broadcast-Routing-Change den Switch nach seinem aktuell gewaehlten Eingang
  und weckt nur, wenn die Antwort (Routing Information 0x81) unsere eigene PA
  meldet.

Dateien
-------
/usr/lib/enigma2/python/Plugins/Extensions/CecInputSwitch/__init__.py
/usr/lib/enigma2/python/Plugins/Extensions/CecInputSwitch/plugin.py
/usr/lib/enigma2/python/Plugins/Extensions/CecInputSwitch/README.txt
/etc/enigma2/cecinputswitch.conf   (Konfiguration, optional; Defaults gelten ohne Datei)
/home/root/logs/cecinputswitch.log (Log, Rotation: 256 KiB, 2 Backups)

Es werden keine Systemdateien und keine bestehenden Enigma2-Einstellungen
(insbesondere /etc/enigma2/settings, handle_tv_input, Lautstaerke-
Weiterleitung, TV-CEC-Verhalten) veraendert.

Ausloesebedingung
-----------------
Das Plugin haengt sich zusaetzlich an den bestehenden CEC-Empfang
(eHdmiCEC.getInstance().messageReceived) und wertet Routing Change
(Opcode 0x80) mit mindestens 4 Nutzbytes aus (fuer den optionalen
SetSAM-Workaround zusaetzlich 0x72, 0x81, 0x46 und 0x84, siehe unten):

  old = Byte 0/1 (alte physische Adresse)
  new = Byte 2/3 (neue physische Adresse)
  own = eHdmiCEC.getInstance().getPhysicalAddress()  (z. B. 1.1.0.0)

Allgemeine Routing-Regel (fuer jeden Absender):
- Box wach: Ein Routing Change mit old == own und new != own loest normalen
  Standby aus. new == own loest keinen Standby aus. Frames mit old != own
  werden ignoriert, sofern nicht die optionale Stale-Regel greift (s. u.).
- Box im normalen Standby und wake_on_return=true: Ein Routing Change mit
  new == own weckt die Box. Routing zu einem anderen Eingang weckt nicht.
- Jeder 0x80-Frame wird mit Absender, alten/neuen Adressen und Rohdaten
  geloggt.

Switch-spezifische Regeln (nur fuer Absender == switch_la):
- switch_la (Default 5 = CEC Audio System) legt die logische Adresse des
  Switches fest. Mit switch_la=-1 ist die switch-spezifische Auswertung
  komplett deaktiviert (es gelten nur die allgemeinen Routing-Regeln).
- switch_stale_routing (Default false): Solange die Box wach ist, loest jedes
  Routing Change des Switches mit new != own den Standby aus - auch wenn old
  nicht own ist. Grund (bei JBL Bar 5.1 beobachtet): Nach einem Neustart der
  Box/des Plugins meldet der Switch als old nicht zuverlaessig unsere Adresse,
  sondern z. B. 1.2.0.0 -> 1.3.0.0 oder 1.0.0.0 -> 1.3.0.0 beim Verlassen
  unseres Eingangs. Bei einem anderen Switch, der Routing Changes zwischen
  seinen eigenen Eingaengen meldet, kann diese Regel ohne Pruefung zu
  Fehl-Standbys fuehren, daher ist sie standardmaessig aus.
- switch_pa (Default auto): Physische Adresse des Switches. "auto" leitet sie
  aus der eigenen PA ab: own & 0xF000, z. B. own 1.1.0.0 -> 1.0.0.0,
  own 2.1.0.0 -> 2.0.0.0. Bei abweichender Topologie kann sie explizit
  gesetzt werden (z. B. switch_pa=2.0.0.0). 0.0.0.0 ist nicht zulaessig.

Zusaetzlich beobachtet das Plugin den CEC-Kontrollkanal:
  0x84 Report Physical Address von LA switch_la -> Zeitstempel fuer Guards
  0x46 Give OSD Name von LA 00 (TV)             -> Zeitstempel fuer Guards
  0x81 Routing Information von LA switch_la     -> meldet den aktuell vom
                                                   Switch gewaehlten Eingang;
                                                   dient als Antwort auf die
                                                   Routing-Abfrage und als
                                                   Wake-Signal, wenn die PA
                                                   gleich own ist
Der ARC-Audiokanal selbst ist an der Box nicht direkt lesbar (kein
HDMI-Eingang/ARC-Monitor vorhanden); auswertbar ist nur der CEC-Bus.

Wichtig - Rueckwechsel auf den eigenen Eingang / Delay
------------------------------------------------------
Ein laufender Verzoegerungs-Timer (delay_seconds > 0) wird durch einen
Rueckwechsel auf den eigenen Eingang nicht storniert. Wer sofortiges Standby
ohne diese Wartezeit will, laesst delay_seconds=0 (Default). Bei
delay_seconds > 0 erfolgt das Standby nach Ablauf der Zeit auch dann, wenn
zwischendurch zurueckgeschaltet wurde.

Wakeup bei Rueckkehr (wake_on_return=true)
------------------------------------------
Mit wake_on_return=true (Default: false) weckt das Plugin die Box aus dem
normalen Standby, sobald ein Routing Change mit new == own eintrifft (z. B.
1.0.0.0 -> 1.1.0.0 oder 1.2.0.0 -> 1.1.0.0). Routing-Frames auf andere
Eingaenge (z. B. 1.2.0.0 -> 1.3.0.0 = HDMI 3 oder 1.0.0.0 -> 1.2.0.0 =
HDMI 2) wecken nicht. Das Plugin ruft dann die native Funktion
hdmi_cec.wakeup() auf (Screens.Standby.inStandby.Power()), wodurch Enigma2
normal startet und seine ueblichen Wakeup-CEC-Meldungen sendet.

Ebenso weckt eine Routing Information (0x81 von LA switch_la), die unsere
eigene PA meldet (Antwort auf die Routing-Abfrage oder unaufgefordert, z. B.
nach einem Routing Change des TVs). Im Deep Standby laeuft das Plugin nicht
und kann nicht wecken.

Workaround SetSAM-Fallback (setsam_fallback=true)
-------------------------------------------------
Hintergrund (bei JBL Bar 5.1 beobachtet): Der Switch sendet beim Wechsel
unseres Eingangs auf einen anderen sowie bei der Rueckkehr oft kein Routing
Change (0x80), sondern nur Set System Audio Mode 1 (0x72 01 von LA 05) -
manchmal auch beides. Der Workaround ist standardmaessig aus
(setsam_fallback=false) und wertet dieses Frame nur von LA switch_la mit
Wert 1 aus; Set System Audio Mode 0 wird ignoriert.

Solange die Box wach ist:
- Set System Audio Mode 1 des Switches gilt als Verlassen des eigenen
  Eingangs und loest normalen Standby aus (wie ein Routing Change, inkl.
  Delay/Debounce).
- Ignoriert wird das Frame innerhalb von setsam_guard_ms (Default 10000 ms)
  nach Report Physical Address (0x84) des Switches, nach TV Give OSD Name
  (0x46 von LA 00) sowie nach einer eigenen Wake-Aktion des Plugins.
  Ausserdem wird es ignoriert, solange ein Delay-Timer laeuft oder das
  Debounce-Fenster aktiv ist. Diese Guards verhindern Fehlausloesungen durch
  die SetSAM-1-Cluster, die Switches direkt nach Wake/Startup/Reconnect oder
  nach einem Routing Change senden.

Solange die Box im normalen Standby ist (zusaetzlich wake_on_return=true):
- Set System Audio Mode 1 loest eine Routing-Abfrage aus: Das Plugin sendet
  einen Broadcast-Routing-Change 0.0.0.0 -> switch_pa (wie ihn der TV beim
  Umschalten auf den ARC-/Switch-Eingang senden wuerde). Der Switch
  antwortet mit Routing Information (0x81 von LA switch_la) und meldet darin
  seinen aktuell gewaehlten Eingang (bei JBL Bar 5.1 z. B. 1.1.0.0 = HDMI 1,
  1.2.0.0 = HDMI 2, 1.3.0.0 = HDMI 3).
  Mit den Defaults (switch_la=5, switch_pa=auto, own=1.1.0.0) lautet die
  Abfrage 0.0.0.0 -> 1.0.0.0 ([80 00 00 10 00]); bei own=2.1.0.0 wird
  0.0.0.0 -> 2.0.0.0 ([80 00 00 20 00]) gesendet; mit switch_pa=3.0.0.0
  entsprechend 0.0.0.0 -> 3.0.0.0 ([80 00 00 30 00]).
- Geweckt wird nur, wenn diese Antwort innerhalb von setsam_query_window_ms
  (Default 2000 ms) eintrifft und unsere eigene PA meldet. Meldet der Switch
  einen anderen Eingang, bleibt die Box im Standby. Ein TV Give OSD Name
  (0x46) bestaetigt keinen Wake, sondern dient nur noch als Guard waehrend
  der Wachphase.
- Ignoriert wird Set System Audio Mode 1 innerhalb von setsam_guard_ms nach
  einem Plugin-Standby, nach Report Physical Address des Switches oder nach
  einem Routing Change des Switches. Ein bereits laufendes Pending ignoriert
  weitere SetSAM-1-Frames bis zum Antwortzeitpunkt; nach Ablauf sendet ein
  erneutes SetSAM 1 eine neue Abfrage.
- Ein ausstehender Wake wird storniert durch Report Physical Address des
  Switches, Routing Change des Switches, Set System Audio Mode 0 des
  Switches, Plugin-Standby, eigene Wake-Aktion oder wenn die Box
  zwischenzeitlich extern aufwacht.
- Ein Routing Change auf unsere eigene PA weckt weiterhin sofort. Eine
  unaufgeforderte Routing Information (0x81 von LA switch_la) mit eigener PA
  weckt im Standby ebenfalls, sofern die Guards nach Plugin-Standby, Report
  Physical Address und Routing Change des Switches nicht aktiv sind. Im Deep
  Standby laeuft das Plugin nicht.

Grenzen: Der Workaround ist eine Heuristik. Ein echter Quellenwechsel
innerhalb des Guard-Fensters nach TV Give OSD Name/Report PA kann das
Standby verzoegern oder auslassen. Antwortet der Switch nicht auf die
Routing-Abfrage (z. B. belegter CEC-Bus), bleibt die Box im Standby, bis ein
weiteres SetSAM 1 oder ein Routing Change eintrifft. Die Werte sind
konfigurierbar; setsam_guard_ms=0 deaktiviert die Guards,
setsam_query_window_ms=0 deaktiviert den SetSAM-Wake. Das Log zeigt jede
Guard-/Pending-/Antwort-Entscheidung an, damit die Werte bei Bedarf
angepasst werden koennen.

Verhalten bei Mehrfachausloesung (Debounce)
-------------------------------------------
- Laeuft bereits ein Verzoegerungs-Timer, werden weitere Trigger ignoriert.
- Innerhalb des Debounce-Fensters (debounce_ms, Default 1000 ms) werden
  weitere Trigger ignoriert; das gilt auch fuer mehrfache Wake-Frames.
- Ist die Box bereits im Standby, wird kein Standby-Trigger ausgefuehrt.

Native Standby-Funktion und keine CEC-Meldungen
-----------------------------------------------
Geprueft am installierten Enigma2-Code (Components/HdmiCec.pyc,
Screens/Standby.pyc):

- handleTVRequest("activesource") setzt tv_skip_messages nur dann auf True
  und plant Standby, wenn config.hdmicec.handle_tv_input != "disabled" ist.
  Auf der Testbox steht handle_tv_input auf "disabled" (Default, nicht in
  /etc/enigma2/settings ueberschrieben). Ein Aufruf von
  handleTVRequest("activesource") wuerde daher nichts tun; die Einstellung
  wird vom Plugin nicht veraendert.
- Das Plugin macht stattdessen exakt die gleiche Sequenz wie der native
  Standby-Zweig bei handle_tv_input=standby und Delay 0:
      hdmi_cec.tv_skip_messages = True
      hdmi_cec.standby()
- hdmi_cec.standby() setzt NavigationInstance.instance.skipWakeup = True und
  oeffnet Screens.Standby.Standby (normaler Standby, kein Deep Standby).
  Beim Eintritt in den Standby wird onEnterStandby -> standbyMessages()
  aufgerufen. Dort wird tv_skip_messages=True erkannt, das Flag zurueckgesetzt
  und die Funktion kehrt sofort zurueck, ohne CEC-Nachrichten an TV oder
  Switch zu senden (Log: "[HdmiCec] Skip turning off TV").
- Es wird kein handleTVRequest, kein deepstandby und kein wakeup aufgerufen,
  ausser wake_on_return ist aktiv und ein Routing Change meldet unsere eigene
  physische Adresse, eine Routing Information (0x81 von LA switch_la) meldet
  unsere PA oder (mit setsam_fallback=true) eine Routing Information meldet
  unsere PA als Antwort auf die Routing-Abfrage nach Set System Audio Mode 1.

Konfiguration /etc/enigma2/cecinputswitch.conf
----------------------------------------------
Format: key=value, Zeilen mit # sind Kommentare. Die Datei wird bei jedem
ausgewerteten CEC-Frame neu eingelesen (0x80 sowie bei passender logischer
Adresse 0x72, 0x81, 0x84) und beim Plugin-Start fuer das Start-Log. Fehlt
sie, gelten die Defaults. Ungueltige Werte werden geloggt und durch den
jeweiligen Default ersetzt.

  enabled=true              Plugin aktiv (true/false)
  delay_seconds=0           Wartezeit vor dem Standby in Sekunden (0..3600)
  debounce_ms=1000          Debounce-Fenster in Millisekunden (0..600000)
  wake_on_return=false      Aus normalem Standby aufwecken, wenn ein Routing
                            Change auf die eigene PA zeigt, eine Routing
                            Information (0x81 von LA switch_la) die eigene PA
                            meldet oder eine Routing-Abfrage nach SetSAM 1
                            die eigene PA liefert (true/false)
  switch_la=5               Logische Adresse des CEC-Switches (5 = CEC Audio
                            System; -1..14; -1 deaktiviert die
                            switch-spezifische Auswertung)
  switch_pa=auto            Physische Adresse des Switches: "auto" leitet
                            own & 0xF000 ab (z. B. 1.1.0.0 -> 1.0.0.0) oder
                            explizit z. B. 2.0.0.0 (nicht 0.0.0.0)
  switch_stale_routing=false
                            Routing Changes von LA switch_la mit new != own
                            auch bei old != own als Verlassen des eigenen
                            Eingangs werten (true/false; fuer JBL Bar 5.1
                            empfohlen)
  setsam_fallback=false     Workaround: Set System Audio Mode 1 (0x72 01)
                            von LA switch_la als Quellenwechsel werten
                            (true/false; fuer JBL Bar 5.1 empfohlen)
  setsam_guard_ms=10000     Guard-Fenster fuer SetSAM-Fallback in ms
                            (0..600000; 0 = Guards aus)
  setsam_query_window_ms=2000
                            Zeitfenster in ms fuer die Antwort (Routing
                            Information von LA switch_la) auf die
                            Routing-Abfrage im Standby (0..600000; 0 =
                            SetSAM-Wake aus)

Beispielkonfiguration fuer die getestete JBL Bar 5.1 (HDMI 1, own 1.1.0.0):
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

Aenderungen an der Konfiguration wirken ohne Neustart ab dem naechsten
ausgewerteten CEC-Frame. Ein bereits laufender Delay-Timer wird davon nicht
beeinflusst (ausser enabled=false beim Ablauf des Timers: dann wird
abgebrochen).

Logging
-------
/home/root/logs/cecinputswitch.log, Rotation bei 256 KiB (cecinputswitch.log.1,
cecinputswitch.log.2). Geloggt werden Start/Stopp, jeder 0x80-Frame, mit
setsam_fallback/aktiver Switch-LA auch ausgewertete 0x72-, 0x81- und
0x84-Frames, alle Ignorier-/Abbruchgruende, Guard-/Pending-/Antwort-
Entscheidungen, die Routing-Abfrage selbst, Konfigurationswarnungen sowie
die ausgeloeste Standby- oder Wake-Aktion. Die separate CEC-Debug-Logdatei
von Enigma2 bleibt unberuehrt.

Hinweis zu TV-Standby
---------------------
Sendet der TV (z. B. Toshiba Regza mit "Autom. Bereitschaftsbetrieb") selbst
CEC-<Standby>, folgt dem der Switch ggf. eigenstaendig. Das Plugin kann
eingehende CEC-Frames des TVs nicht filtern oder unterdruecken; es sendet in
diesem Fall keine CEC-Standby-Befehle. Die Routing-Abfrage des
SetSAM-Fallbacks im Standby bleibt davon unberuehrt. Solche TV-Automatiken
sind separate TV-Einstellungen und werden vom Plugin nicht veraendert.

Zielarchitektur (langfristig)
-----------------------------
Das Plugin ist mit dem spaeteren Vorhaben vereinbar, die Box als zentrale
CEC-Steuerung zu nutzen und am TV die automatische Ein-/Ausschaltung sowie
den automatischen Standby zu deaktivieren, waehrend HDMI-CEC und Amplifier
Control fuer die Lautstaerkeregelung ueber die TV-Fernbedienung aktiv
bleiben:
- Das Plugin aendert keine TV-/CEC-Einstellungen und keine Lautstaerke-
  Weiterleitung; es nutzt die 0x80-Routing-Change-Frames und optional die
  SetSAM-/OSD-Name-/Report-PA-Frames des CEC-Kontrollkanals.
- Die Standby-Ausloesung ist unabhaengig davon, ob der TV spaeter selbst
  CEC-Standby-/Power-Automatiken sendet oder nicht.
- wake_on_return laesst sich jederzeit in cecinputswitch.conf auf false
  setzen, falls kein automatisches Aufwecken bei Rueckkehr gewuenscht ist.
- tv_skip_messages=True unterdrueckt nur die CEC-Meldungen, die Enigma2 beim
  Eintritt in den Standby sonst an TV/Switch senden wuerde. Die Lautstaerke-
  Weiterleitung (System Audio Mode) bleibt unveraendert.

Installation / Aktivierung / Entfernen
--------------------------------------
- Plugin-Verzeichnis nach /usr/lib/enigma2/python/Plugins/Extensions/
  CecInputSwitch kopieren, Dateien lesbar (z. B. 0644/0755) setzen.
- Optional die Beispielkonfiguration nach /etc/enigma2/cecinputswitch.conf
  kopieren und an die eigene Topologie anpassen (switch_la, switch_pa).
- Aktivierung ohne Box-Neustart: Enigma2-GUI neu starten (Menue Standby /
  Neu starten -> GUI neu starten bzw. Enigma2 neu starten).
- Entfernen: Plugin-Verzeichnis loeschen und Enigma2-GUI neu starten;
  optional /etc/enigma2/cecinputswitch.conf und das Log loeschen.
- Update-Sicherheit: alle Dateien liegen im eigenen Plugin-Verzeichnis bzw.
  in /etc/enigma2; es werden keine Dateien des Enigma2-Systems gepatcht.

Lizenz
------
GPL-2.0-or-later (GNU General Public License, Version 2 oder spaeter).
Siehe LICENSE im Projektverzeichnis.
