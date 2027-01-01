# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""CecInputSwitch - normal standby when CEC routing leaves our input.

Listens for HDMI-CEC Routing Change (0x80) messages. When the routing leaves
the receiver's own physical address (for example 1.1.0.0), the native Enigma2
normal standby is entered without sending CEC standby/inactive-source messages
to the TV or audio switch.

Designed for a receiver connected to an HDMI/CEC switch such as a soundbar or
AVR, developed and tested with a JBL Bar 5.1 (CEC Audio System, LA 5) between
the TV and the receiver. The switch logical address (switch_la, default 5) and
its physical address (switch_pa, default auto = derived from our own PA) are
configurable.

Some switches (including the JBL Bar 5.1) do not always report our own
physical address as the old address, and sometimes they do not send Routing
Change at all when switching sources. Two opt-in workarounds exist:

- switch_stale_routing=true: while awake, any Routing Change from the switch
  whose new address is not our own address counts as leaving our input, even
  if the old address is not our own address (stale old PA quirk).
- setsam_fallback=true: Set System Audio Mode 1 (0x72 01) from the switch is
  treated as a source switch. While awake it counts as leaving our input
  (with guards against wake/startup/reconnect handshakes). While in standby it
  triggers a broadcast Routing Change query (0.0.0.0 -> switch_pa); a CEC
  switch at that address answers with Routing Information (0x81) containing
  its currently selected input physical address. The receiver is woken only
  when that address is our own. The ARC audio channel itself cannot be
  monitored by the receiver; only CEC control messages are evaluated.

Optionally (wake_on_return=true), the receiver is woken from normal standby
when a Routing Change targets our own physical address (and, unless disabled,
when a Routing Information from the switch reports our own PA). Routing to
another address such as 1.2.0.0 -> 1.3.0.0 (HDMI 3) does not wake the receiver.

Only normal standby and normal wakeup are used (never deep standby).
"""

import os
import time
import traceback

from enigma import eHdmiCEC, eTimer
from Plugins.Plugin import PluginDescriptor

CONF_FILE = "/etc/enigma2/cecinputswitch.conf"
LOG_FILE = "/home/root/logs/cecinputswitch.log"
LOG_MAX_BYTES = 256 * 1024
LOG_BACKUPS = 2

DEFAULT_ENABLED = True
DEFAULT_DELAY_SECONDS = 0
DEFAULT_DEBOUNCE_MS = 1000
DEFAULT_WAKE_ON_RETURN = False
DEFAULT_SWITCH_LA = 5  # CEC Audio System logical address
DEFAULT_SWITCH_PA = None  # auto: derive from own PA (own & 0xF000)
DEFAULT_SWITCH_STALE_ROUTING = False
DEFAULT_SETSAM_FALLBACK = False
DEFAULT_SETSAM_GUARD_MS = 10000
DEFAULT_SETSAM_QUERY_WINDOW_MS = 2000
MIN_SWITCH_LA = -1
MAX_SWITCH_LA = 14
MAX_DELAY_SECONDS = 3600
MAX_DEBOUNCE_MS = 600000
MAX_SETSAM_GUARD_MS = 600000

ROUTING_CHANGE = 0x80
ROUTING_INFORMATION = 0x81
GIVE_OSD_NAME = 0x46
SET_SYSTEM_AUDIO_MODE = 0x72
REPORT_PHYSICAL_ADDRESS = 0x84
TV_LOGICAL_ADDRESS = 0
BROADCAST_LOGICAL_ADDRESS = 0x0F

_instance = None


def _timestamp():
	now = time.time()
	return "%s.%03d" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)), int((now % 1) * 1000))


def _rotate_log():
	try:
		oldest = "%s.%d" % (LOG_FILE, LOG_BACKUPS)
		if os.path.exists(oldest):
			os.remove(oldest)
		for idx in range(LOG_BACKUPS - 1, 0, -1):
			src = "%s.%d" % (LOG_FILE, idx)
			dst = "%s.%d" % (LOG_FILE, idx + 1)
			if os.path.exists(src):
				os.replace(src, dst)
		if os.path.exists(LOG_FILE):
			os.replace(LOG_FILE, "%s.1" % LOG_FILE)
	except OSError:
		pass


def log(message):
	line = "%s %s\n" % (_timestamp(), message)
	try:
		directory = os.path.dirname(LOG_FILE)
		if directory and not os.path.isdir(directory):
			os.makedirs(directory, exist_ok=True)
		try:
			size = os.path.getsize(LOG_FILE)
		except OSError:
			size = 0
		if size > 0 and size + len(line.encode("utf-8", "replace")) > LOG_MAX_BYTES:
			_rotate_log()
		with open(LOG_FILE, "a", encoding="utf-8") as handle:
			handle.write(line)
	except Exception:
		pass


def pa_text(value):
	value = int(value) & 0xFFFF
	return "%x.%x.%x.%x" % ((value >> 12) & 0xF, (value >> 8) & 0xF, (value >> 4) & 0xF, value & 0xF)


def _parse_physical_address(text):
	parts = text.strip().split(".")
	if len(parts) != 4:
		raise ValueError("expected auto or physical address like 1.0.0.0")
	value = 0
	for part in parts:
		if len(part) != 1 or part.lower() not in "0123456789abcdef":
			raise ValueError("expected auto or physical address like 1.0.0.0")
		value = (value << 4) | int(part, 16)
	if value == 0:
		raise ValueError("switch_pa must not be 0.0.0.0")
	return value


def derive_switch_pa(own):
	"""Default switch PA for a switch at TV HDMI input n and box at n.1.0.0."""
	return int(own) & 0xF000


def resolve_switch_pa(settings, own):
	if settings["switch_pa"] is not None:
		return settings["switch_pa"] & 0xFFFF
	return derive_switch_pa(own)


def routing_query_data(switch_pa):
	"""Routing Change operands: old PA 0.0.0.0 -> new PA switch_pa."""
	switch_pa = int(switch_pa) & 0xFFFF
	return "0000%02X%02X" % ((switch_pa >> 8) & 0xFF, switch_pa & 0xFF)


def _parse_bool(text):
	value = text.strip().lower()
	if value in ("1", "true", "yes", "on", "ja", "ein"):
		return True
	if value in ("0", "false", "no", "off", "nein", "aus"):
		return False
	raise ValueError("expected true/false")


def load_config():
	"""Read cecinputswitch.conf fresh; return (settings dict, warnings list)."""
	settings = {
		"enabled": DEFAULT_ENABLED,
		"delay_seconds": DEFAULT_DELAY_SECONDS,
		"debounce_ms": DEFAULT_DEBOUNCE_MS,
		"wake_on_return": DEFAULT_WAKE_ON_RETURN,
		"switch_la": DEFAULT_SWITCH_LA,
		"switch_pa": DEFAULT_SWITCH_PA,
		"switch_stale_routing": DEFAULT_SWITCH_STALE_ROUTING,
		"setsam_fallback": DEFAULT_SETSAM_FALLBACK,
		"setsam_guard_ms": DEFAULT_SETSAM_GUARD_MS,
		"setsam_query_window_ms": DEFAULT_SETSAM_QUERY_WINDOW_MS,
	}
	warnings = []
	try:
		with open(CONF_FILE, "r", encoding="utf-8", errors="replace") as handle:
			lines = handle.readlines()
	except FileNotFoundError:
		return settings, warnings
	except OSError as exc:
		warnings.append("cannot read %s: %r (using defaults)" % (CONF_FILE, exc))
		return settings, warnings

	for lineno, raw in enumerate(lines, 1):
		line = raw.split("#", 1)[0].strip()
		if not line:
			continue
		if "=" not in line:
			warnings.append("%s:%d: expected key=value, ignoring line" % (CONF_FILE, lineno))
			continue
		key, value = line.split("=", 1)
		key = key.strip().lower()
		value = value.strip()
		try:
			if key == "enabled":
				settings["enabled"] = _parse_bool(value)
			elif key == "delay_seconds":
				number = int(value, 10)
				if number < 0 or number > MAX_DELAY_SECONDS:
					raise ValueError("must be between 0 and %d" % MAX_DELAY_SECONDS)
				settings["delay_seconds"] = number
			elif key == "debounce_ms":
				number = int(value, 10)
				if number < 0 or number > MAX_DEBOUNCE_MS:
					raise ValueError("must be between 0 and %d" % MAX_DEBOUNCE_MS)
				settings["debounce_ms"] = number
			elif key == "wake_on_return":
				settings["wake_on_return"] = _parse_bool(value)
			elif key == "switch_la":
				number = int(value, 10)
				if number < MIN_SWITCH_LA or number > MAX_SWITCH_LA:
					raise ValueError("must be between %d and %d (-1 disables switch-specific evaluation)" % (
						MIN_SWITCH_LA, MAX_SWITCH_LA))
				settings["switch_la"] = number
			elif key == "switch_pa":
				if value.lower() == "auto":
					settings["switch_pa"] = None
				else:
					settings["switch_pa"] = _parse_physical_address(value)
			elif key == "switch_stale_routing":
				settings["switch_stale_routing"] = _parse_bool(value)
			elif key == "setsam_fallback":
				settings["setsam_fallback"] = _parse_bool(value)
			elif key == "setsam_guard_ms":
				number = int(value, 10)
				if number < 0 or number > MAX_SETSAM_GUARD_MS:
					raise ValueError("must be between 0 and %d" % MAX_SETSAM_GUARD_MS)
				settings["setsam_guard_ms"] = number
			elif key == "setsam_query_window_ms":
				number = int(value, 10)
				if number < 0 or number > MAX_SETSAM_GUARD_MS:
					raise ValueError("must be between 0 and %d" % MAX_SETSAM_GUARD_MS)
				settings["setsam_query_window_ms"] = number
			else:
				warnings.append("%s:%d: unknown option %r, ignoring" % (CONF_FILE, lineno, key))
		except ValueError as exc:
			warnings.append("%s:%d: invalid value for %s (%r: %s), using default" % (CONF_FILE, lineno, key, value, exc))
	return settings, warnings


def in_standby():
	import Screens.Standby
	return bool(Screens.Standby.inStandby)


class CecInputSwitch:

	def __init__(self):
		self._timer = eTimer()
		self._timer.callback.append(self._on_timer)
		self._message_cb = self._on_message_received
		self._registered = False
		self._last_trigger = None
		self._last_wake = None
		self._pending = None
		self._pending_wake = None
		self._last_switch_report_pa = None
		self._last_tv_osd = None
		self._last_switch_routing = None
		self._last_plugin_standby = None
		self._hdmi_cec = None

	def start(self):
		if self._hdmi_cec is None:
			# Importing Components.HdmiCec also ensures the native listener is
			# registered before ours; both listen on the same eHdmiCEC signal.
			from Components.HdmiCec import hdmi_cec
			self._hdmi_cec = hdmi_cec
		if not self._registered:
			callbacks = eHdmiCEC.getInstance().messageReceived.get()
			if self._message_cb not in callbacks:
				callbacks.append(self._message_cb)
			self._registered = True
		settings, warnings = load_config()
		for warning in warnings:
			log("config warning: " + warning)
		own = eHdmiCEC.getInstance().getPhysicalAddress()
		switch_la = settings["switch_la"]
		switch_pa = "auto" if settings["switch_pa"] is None else pa_text(settings["switch_pa"])
		log("plugin started (own PA %s, enabled=%s, delay_seconds=%d, debounce_ms=%d, wake_on_return=%s, "
			"switch_la=%s, switch_pa=%s, switch_stale_routing=%s, "
			"setsam_fallback=%s, setsam_guard_ms=%d, setsam_query_window_ms=%d)" % (
				pa_text(own), settings["enabled"], settings["delay_seconds"], settings["debounce_ms"],
				settings["wake_on_return"], "disabled" if switch_la < 0 else str(switch_la), switch_pa,
				settings["switch_stale_routing"], settings["setsam_fallback"], settings["setsam_guard_ms"],
				settings["setsam_query_window_ms"]))

	def stop(self):
		if self._timer.isActive():
			self._timer.stop()
		self._pending = None
		self._pending_wake = None
		if self._registered:
			try:
				callbacks = eHdmiCEC.getInstance().messageReceived.get()
				if self._message_cb in callbacks:
					callbacks.remove(self._message_cb)
			except Exception as exc:
				log("stop: could not unregister listener: %r" % (exc,))
			self._registered = False
			log("plugin stopped")

	def _on_message_received(self, message):
		try:
			cmd = message.getCommand()
			if cmd == REPORT_PHYSICAL_ADDRESS:
				self._on_report_physical_address(message)
				return
			if cmd == GIVE_OSD_NAME:
				self._on_give_osd_name(message)
				return
			if cmd == SET_SYSTEM_AUDIO_MODE:
				self._on_set_system_audio_mode(message)
				return
			if cmd == ROUTING_INFORMATION:
				self._on_routing_information(message)
				return
			if cmd != ROUTING_CHANGE:
				return
			length = message.getDataLength()
			sender = message.getAddress()
			if length < 4:
				log("RX 0x80 Routing Change from LA %02X: len=%d (<4) ignored" % (sender & 0xFF, length))
				return
			ctrl0 = message.getControl0() & 0xFF
			ctrl1 = message.getControl1() & 0xFF
			ctrl2 = message.getControl2() & 0xFF
			ctrl3 = message.getControl3() & 0xFF
			old = (ctrl0 << 8) | ctrl1
			new = (ctrl2 << 8) | ctrl3
			own = eHdmiCEC.getInstance().getPhysicalAddress() & 0xFFFF
			log("RX 0x80 Routing Change from LA %02X: len=%d old=%s new=%s own=%s raw=[80 %02X %02X %02X %02X]" % (
				sender & 0xFF, length, pa_text(old), pa_text(new), pa_text(own), ctrl0, ctrl1, ctrl2, ctrl3))
			settings, warnings = load_config()
			for warning in warnings:
				log("config warning: " + warning)
			switch_la = settings["switch_la"]
			is_switch = switch_la >= 0 and (sender & 0xFF) == switch_la
			now = time.monotonic()
			if is_switch:
				self._last_switch_routing = now
				self._clear_pending_wake("switch Routing Change")
			if not settings["enabled"]:
				log("ignored: plug-in disabled in %s" % CONF_FILE)
				return
			if own == 0:
				log("ignored: own physical address is unavailable (%s)" % pa_text(own))
				return
			if in_standby():
				if new == own:
					self._handle_routing_return(settings, old, new, sender, own)
				elif is_switch and settings["switch_stale_routing"]:
					log("ignored: receiver is in standby and switch routing %s -> %s does not target own PA %s" % (
						pa_text(old), pa_text(new), pa_text(own)))
				elif old == own:
					log("ignored: receiver is already in standby")
				else:
					log("ignored: old PA %s is not own PA %s" % (pa_text(old), pa_text(own)))
				return
			if new == own:
				log("ignored: new PA equals own PA %s" % pa_text(own))
				return
			stale_switch_routing = is_switch and settings["switch_stale_routing"] and old != own
			if old != own and not stale_switch_routing:
				log("ignored: old PA %s is not own PA %s" % (pa_text(old), pa_text(own)))
				return
			if stale_switch_routing:
				log("switch routing old PA %s is stale; treating new PA %s != own PA %s as leaving our input" % (
					pa_text(old), pa_text(new), pa_text(own)))
			if self._timer.isActive():
				log("ignored: standby delay timer is already pending")
				return
			debounce_seconds = settings["debounce_ms"] / 1000.0
			if self._last_trigger is not None and debounce_seconds > 0:
				elapsed = now - self._last_trigger
				if elapsed < debounce_seconds:
					log("ignored: debounce active (%d ms < %d ms)" % (int(elapsed * 1000), settings["debounce_ms"]))
					return
			self._last_trigger = now
			delay = settings["delay_seconds"]
			if delay > 0:
				self._pending = {"old": old, "new": new, "delay": delay, "source": "routing"}
				self._timer.startLongTimer(delay)
				log("TRIGGER: routing %s -> %s; normal standby scheduled in %d s (debounce_ms=%d). "
					"NOTE: return routing is not matched to this timer, so it cannot be cancelled by switching back." % (
						pa_text(old), pa_text(new), delay, settings["debounce_ms"]))
			else:
				self._execute_standby(old, new, "immediate")
		except Exception:
			log("ERROR in message handler: " + traceback.format_exc().replace("\n", " | "))

	def _clear_pending_wake(self, reason):
		if self._pending_wake is not None:
			self._pending_wake = None
			log("pending SetSAM wake cancelled: %s" % reason)

	def _on_report_physical_address(self, message):
		sender = message.getAddress() & 0xFF
		settings, warnings = load_config()
		for warning in warnings:
			log("config warning: " + warning)
		switch_la = settings["switch_la"]
		if switch_la < 0 or sender != switch_la:
			return
		self._last_switch_report_pa = time.monotonic()
		self._clear_pending_wake("switch Report Physical Address")

	def _on_give_osd_name(self, message):
		sender = message.getAddress() & 0xFF
		if sender != TV_LOGICAL_ADDRESS:
			return
		self._last_tv_osd = time.monotonic()
		if self._pending_wake is not None and not in_standby():
			self._clear_pending_wake("receiver is awake")

	def _on_routing_information(self, message):
		sender = message.getAddress() & 0xFF
		settings, warnings = load_config()
		for warning in warnings:
			log("config warning: " + warning)
		switch_la = settings["switch_la"]
		if switch_la < 0 or sender != switch_la:
			return
		length = message.getDataLength()
		if length < 2:
			log("RX 0x81 Routing Information from LA %02X: len=%d (<2) ignored" % (sender, length))
			return
		ctrl0 = message.getControl0() & 0xFF
		ctrl1 = message.getControl1() & 0xFF
		reported = (ctrl0 << 8) | ctrl1
		own = eHdmiCEC.getInstance().getPhysicalAddress() & 0xFFFF
		log("RX 0x81 Routing Information from LA %02X: len=%d input=%s own=%s raw=[81 %02X %02X]" % (
			sender, length, pa_text(reported), pa_text(own), ctrl0, ctrl1))
		now = time.monotonic()
		pending = self._pending_wake
		if pending is not None:
			if not in_standby():
				self._clear_pending_wake("receiver is awake")
			else:
				window_ms = settings["setsam_query_window_ms"]
				if now > pending["deadline"]:
					self._pending_wake = None
					log("pending SetSAM wake expired before switch Routing Information (%.3f s > %d ms)" % (
						now - pending["started"], window_ms))
				else:
					if not settings["enabled"]:
						self._pending_wake = None
						log("ignored: plug-in disabled in %s" % CONF_FILE)
						return
					if own == 0:
						self._pending_wake = None
						log("ignored: own physical address is unavailable (%s)" % pa_text(own))
						return
					if not settings["wake_on_return"]:
						self._pending_wake = None
						log("ignored: switch Routing Information while in standby (wake_on_return disabled)")
						return
					self._pending_wake = None
					if reported == own:
						log("switch Routing Information reports own PA %s after routing query; waking" % pa_text(own))
						self._perform_wake(settings, "switch Routing Information from LA %02X reports own PA %s after routing query" % (
							sender, pa_text(own)))
					else:
						log("switch Routing Information reports input %s != own PA %s after routing query; no wake" % (
							pa_text(reported), pa_text(own)))
					return
		if own == 0 or not in_standby():
			return
		if not settings["enabled"]:
			log("ignored: plug-in disabled in %s" % CONF_FILE)
			return
		if not settings["wake_on_return"]:
			log("ignored: switch Routing Information while in standby (wake_on_return disabled)")
			return
		if reported != own:
			log("ignored: switch Routing Information reports input %s != own PA %s while in standby" % (
				pa_text(reported), pa_text(own)))
			return
		guard_ms = settings["setsam_guard_ms"]
		guard_seconds = guard_ms / 1000.0
		if guard_seconds > 0:
			for label, timestamp in (
				("plugin standby", self._last_plugin_standby),
				("switch Report Physical Address", self._last_switch_report_pa),
				("switch Routing Change", self._last_switch_routing),
			):
				if timestamp is None:
					continue
				elapsed = now - timestamp
				if elapsed < guard_seconds:
					log("ignored: switch Routing Information own PA within %s guard (%d ms < %d ms)" % (
						label, int(elapsed * 1000), guard_ms))
					return
		log("switch Routing Information from LA %02X reports own PA %s while in standby (unsolicited); waking" % (
			sender, pa_text(own)))
		self._perform_wake(settings, "switch Routing Information from LA %02X reports own PA %s" % (sender, pa_text(own)))

	def _on_set_system_audio_mode(self, message):
		sender = message.getAddress() & 0xFF
		settings, warnings = load_config()
		for warning in warnings:
			log("config warning: " + warning)
		switch_la = settings["switch_la"]
		if switch_la < 0 or sender != switch_la:
			return
		length = message.getDataLength()
		if length < 1:
			log("RX 0x72 Set System Audio Mode from LA %02X: len=%d (<1) ignored" % (sender, length))
			return
		value = message.getControl0() & 0xFF
		if not settings["setsam_fallback"]:
			return
		log("RX 0x72 Set System Audio Mode from LA %02X: len=%d value=%d" % (sender, length, value))
		if value != 1:
			self._clear_pending_wake("switch Set System Audio Mode %d" % value)
			log("ignored: switch Set System Audio Mode value=%d (only value 1 is evaluated)" % value)
			return
		if not settings["enabled"]:
			log("ignored: plug-in disabled in %s" % CONF_FILE)
			return
		own = eHdmiCEC.getInstance().getPhysicalAddress() & 0xFFFF
		if own == 0:
			log("ignored: own physical address is unavailable (%s)" % pa_text(own))
			return
		now = time.monotonic()
		if in_standby():
			self._handle_setsam_standby(settings, now, own)
		else:
			self._handle_setsam_awake(settings, now)

	def _handle_setsam_awake(self, settings, now):
		self._clear_pending_wake("receiver is awake")
		guard_ms = settings["setsam_guard_ms"]
		guard_seconds = guard_ms / 1000.0
		if guard_seconds > 0:
			for label, timestamp in (
				("switch Report Physical Address", self._last_switch_report_pa),
				("TV Give OSD Name", self._last_tv_osd),
				("plugin wake action", self._last_wake),
			):
				if timestamp is None:
					continue
				elapsed = now - timestamp
				if elapsed < guard_seconds:
					log("ignored: switch Set System Audio Mode 1 within %s guard (%d ms < %d ms)" % (
						label, int(elapsed * 1000), guard_ms))
					return
		if self._timer.isActive():
			log("ignored: standby delay timer is already pending")
			return
		debounce_seconds = settings["debounce_ms"] / 1000.0
		if self._last_trigger is not None and debounce_seconds > 0:
			elapsed = now - self._last_trigger
			if elapsed < debounce_seconds:
				log("ignored: debounce active (%d ms < %d ms)" % (int(elapsed * 1000), settings["debounce_ms"]))
				return
		self._last_trigger = now
		delay = settings["delay_seconds"]
		if delay > 0:
			self._pending = {"old": None, "new": None, "delay": delay, "source": "setsam"}
			self._timer.startLongTimer(delay)
			log("TRIGGER: switch Set System Audio Mode 1 treated as leaving our input; normal standby scheduled in %d s (debounce_ms=%d). "
				"NOTE: return routing is not matched to this timer, so it cannot be cancelled by switching back." % (
					delay, settings["debounce_ms"]))
		else:
			log("TRIGGER: switch Set System Audio Mode 1 treated as leaving our input (setsam_fallback)")
			self._execute_standby(None, None, "setsam")

	def _handle_setsam_standby(self, settings, now, own):
		if not settings["wake_on_return"]:
			log("ignored: switch Set System Audio Mode 1 while in standby (wake_on_return disabled)")
			return
		guard_ms = settings["setsam_guard_ms"]
		guard_seconds = guard_ms / 1000.0
		if guard_seconds > 0:
			for label, timestamp in (
				("plugin standby", self._last_plugin_standby),
				("switch Report Physical Address", self._last_switch_report_pa),
				("switch Routing Change", self._last_switch_routing),
			):
				if timestamp is None:
					continue
				elapsed = now - timestamp
				if elapsed < guard_seconds:
					log("ignored: SetSAM wake suppressed by %s guard (%d ms < %d ms)" % (
						label, int(elapsed * 1000), guard_ms))
					return
		window_ms = settings["setsam_query_window_ms"]
		window_seconds = window_ms / 1000.0
		if window_seconds <= 0:
			log("ignored: SetSAM wake requires switch Routing Information from routing query but setsam_query_window_ms=0")
			return
		if self._pending_wake is not None:
			pending = self._pending_wake
			if now <= pending["deadline"]:
				log("ignored: SetSAM wake already pending (waiting for switch Routing Information, %d ms left)" % int((pending["deadline"] - now) * 1000))
				return
			self._pending_wake = None
			log("pending SetSAM wake expired before next SetSAM 1 (%.3f s > %d ms)" % (
				now - pending["started"], window_ms))
		query_pa = resolve_switch_pa(settings, own)
		if query_pa == 0:
			log("ignored: cannot derive switch PA from own PA %s; set switch_pa explicitly" % pa_text(own))
			return
		query_data = routing_query_data(query_pa)
		self._pending_wake = {"started": now, "deadline": now + window_seconds}
		log("PENDING: switch Set System Audio Mode 1 while in standby; querying switch input via broadcast Routing Change 0.0.0.0 -> %s, waiting up to %d ms for switch Routing Information" % (
			pa_text(query_pa), window_ms))
		try:
			eHdmiCEC.getInstance().sendMessageBytes(BROADCAST_LOGICAL_ADDRESS, ROUTING_CHANGE, query_data)
			log("SENT: broadcast Routing Change to query switch current input [80 00 00 %02X %02X]" % (
				(query_pa >> 8) & 0xFF, query_pa & 0xFF))
		except Exception:
			self._pending_wake = None
			log("ERROR while sending routing query: " + traceback.format_exc().replace("\n", " | "))

	def _perform_wake(self, settings, action):
		now = time.monotonic()
		debounce_seconds = settings["debounce_ms"] / 1000.0
		if self._last_wake is not None and debounce_seconds > 0:
			elapsed = now - self._last_wake
			if elapsed < debounce_seconds:
				log("ignored: wake debounce active (%d ms < %d ms)" % (int(elapsed * 1000), settings["debounce_ms"]))
				return False
		self._last_wake = now
		self._clear_pending_wake("wake action")
		try:
			if self._hdmi_cec is None:
				from Components.HdmiCec import hdmi_cec
				self._hdmi_cec = hdmi_cec
			log("ACTION: waking receiver from normal standby (%s); calling native hdmi_cec.wakeup()" % action)
			self._hdmi_cec.wakeup()
			if in_standby():
				log("wakeup requested via native hdmi_cec.wakeup(); Standby screen not active yet")
			return True
		except Exception:
			log("ERROR while waking receiver: " + traceback.format_exc().replace("\n", " | "))
			return False

	def _handle_routing_return(self, settings, old, new, sender, own):
		if not settings["wake_on_return"]:
			log("ignored: routing %s -> %s from LA %02X targets own PA %s while in standby (wake_on_return disabled)" % (
				pa_text(old), pa_text(new), sender & 0xFF, pa_text(own)))
			return
		self._perform_wake(settings, "routing %s -> %s from LA %02X targets own PA %s" % (
			pa_text(old), pa_text(new), sender & 0xFF, pa_text(own)))

	def _on_timer(self):
		pending = self._pending or {}
		self._pending = None
		try:
			settings, warnings = load_config()
			for warning in warnings:
				log("config warning: " + warning)
			if not settings["enabled"]:
				log("delayed normal standby cancelled: plug-in disabled in %s" % CONF_FILE)
				return
			self._last_trigger = time.monotonic()
			self._execute_standby(pending.get("old"), pending.get("new"), "delayed")
		except Exception:
			log("ERROR in standby timer: " + traceback.format_exc().replace("\n", " | "))

	def _execute_standby(self, old, new, mode):
		try:
			if in_standby():
				log("ignored: receiver is already in standby")
				return
			import Screens.InfoBar
			infobar = getattr(Screens.InfoBar, "InfoBar", None)
			if not infobar or not getattr(infobar, "instance", None):
				log("ERROR: InfoBar instance unavailable; normal standby not triggered")
				return
			if self._hdmi_cec is None:
				from Components.HdmiCec import hdmi_cec
				self._hdmi_cec = hdmi_cec
			hdmi = self._hdmi_cec
			# Same sequence as native handleTVRequest("activesource") with
			# handle_tv_input=standby and delay 0, but without changing any
			# existing hdmicec configuration option.
			hdmi.tv_skip_messages = True
			old_text = pa_text(old) if old is not None else "?"
			new_text = pa_text(new) if new is not None else "?"
			log("ACTION: entering normal standby (mode=%s, old=%s -> new=%s); "
				"tv_skip_messages=True, calling native hdmi_cec.standby(); no CEC standby messages to TV/switch" % (
					mode, old_text, new_text))
			try:
				hdmi.standby()
			except Exception:
				hdmi.tv_skip_messages = False
				raise
			self._last_plugin_standby = time.monotonic()
			self._clear_pending_wake("plugin standby")
			if not in_standby():
				log("standby requested via native hdmi_cec.standby(); Standby screen not active yet")
		except Exception:
			log("ERROR while triggering standby: " + traceback.format_exc().replace("\n", " | "))


def autostart(reason, **kwargs):
	global _instance
	if reason == 0:
		try:
			if _instance is None:
				_instance = CecInputSwitch()
			_instance.start()
		except Exception:
			log("ERROR in autostart start: " + traceback.format_exc().replace("\n", " | "))
	elif reason == 1:
		if _instance is not None:
			try:
				_instance.stop()
			except Exception:
				log("ERROR in autostart stop: " + traceback.format_exc().replace("\n", " | "))


def Plugins(**kwargs):
	return [
		PluginDescriptor(
			name="CecInputSwitch",
			description="Normal standby when CEC routing leaves the receiver input",
			where=PluginDescriptor.WHERE_AUTOSTART,
			fnc=autostart,
		),
	]
