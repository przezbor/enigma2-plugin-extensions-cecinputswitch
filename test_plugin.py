# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline tests for CecInputSwitch/plugin.py with Enigma2 stubs (unittest)."""

import importlib.util
import os
import shutil
import sys
import tempfile
import time as real_time
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN_PATH = os.path.join(HERE, "CecInputSwitch", "plugin.py")


class FakeSignal:
    def __init__(self):
        self._callbacks = []

    def get(self):
        return self._callbacks


class FakeTimer:
    def __init__(self):
        self.callback = []
        self.active = False
        self.last_ms = None
        self.last_seconds = None

    def isActive(self):
        return self.active

    def startLongTimer(self, seconds):
        self.active = True
        self.last_seconds = seconds

    def start(self, ms, once=False):
        self.active = True
        self.last_ms = ms

    def stop(self):
        self.active = False

    def fire(self):
        self.active = False
        for cb in list(self.callback):
            cb()


class FakeInfoBarInstance:
    def __init__(self):
        self.opened = []

    def openInfoBarSession(self, screen, option=None):
        self.opened.append((screen, option))


class FakeInfoBarClass:
    def __init__(self, instance):
        self.instance = instance


class FakeStandbyModule(types.ModuleType):
    def __init__(self):
        super().__init__("Screens.Standby")
        self.inStandby = None


def make_fake_message(cmd=0x80, controls=(0x11, 0x00, 0x12, 0x00), length=None, sender=5):
    class FakeMessage:
        def getCommand(self):
            return cmd

        def getDataLength(self):
            return len(controls) if length is None else length

        def getControl0(self):
            return controls[0] if len(controls) > 0 else 0

        def getControl1(self):
            return controls[1] if len(controls) > 1 else 0

        def getControl2(self):
            return controls[2] if len(controls) > 2 else 0

        def getControl3(self):
            return controls[3] if len(controls) > 3 else 0

        def getAddress(self):
            return sender

        def getDataByte(self, idx):
            return controls[idx] if idx < len(controls) else 0

    return FakeMessage()


class Env:
    pass


def setup_env(tmpdir):
    env = Env()
    env.standby = FakeStandbyModule()
    env.infobar_instance = FakeInfoBarInstance()
    env.infobar = types.ModuleType("Screens.InfoBar")
    env.infobar.InfoBar = FakeInfoBarClass(env.infobar_instance)
    env.screens = types.ModuleType("Screens")
    env.screens.__path__ = []
    env.screens.Standby = env.standby
    env.screens.InfoBar = env.infobar

    env.signal = FakeSignal()
    env.last_timer = None

    class FakeEHdmiCEC:
        def __init__(self):
            self.pa = 0x1100
            self.messageReceived = env.signal
            self.sent_cec = []
            self.raise_on_send = False

        def getPhysicalAddress(self):
            return self.pa

        def sendMessageBytes(self, address, cmd, hexdata):
            self.sent_cec.append((address, cmd, hexdata))
            if self.raise_on_send:
                raise RuntimeError("simulated send failure")
            return 0

    env.ehdmi = FakeEHdmiCEC()

    class FakeEHdmiCECClass:
        @staticmethod
        def getInstance():
            return env.ehdmi

    def timer_factory():
        t = FakeTimer()
        env.last_timer = t
        return t

    env.fake_timer_class = timer_factory
    env.enigma = types.ModuleType("enigma")
    env.enigma.eHdmiCEC = FakeEHdmiCECClass
    env.enigma.eTimer = timer_factory

    env.plugin_desc = []

    class FakePluginDescriptor:
        WHERE_AUTOSTART = 2

        def __init__(self, **kwargs):
            self.kwargs = kwargs
            env.plugin_desc.append(self)

    env.plugins_plugin = types.ModuleType("Plugins.Plugin")
    env.plugins_plugin.PluginDescriptor = FakePluginDescriptor
    env.plugins = types.ModuleType("Plugins")
    env.plugins.__path__ = []
    env.plugins.Plugin = env.plugins_plugin

    class FakeHdmiCec:
        def __init__(self):
            self.tv_skip_messages = False
            self.standby_calls = 0
            self.deepstandby_calls = 0
            self.wakeup_calls = 0
            self.handleTVRequest_calls = 0
            self.skip_seen_before = None
            self.skip_consumed = False
            self.cec_messages_sent = 0
            self.raise_on_standby = False
            self.raise_on_wakeup = False
            self.simulate_enter = True

        def standby(self):
            self.standby_calls += 1
            self.skip_seen_before = self.tv_skip_messages
            if self.raise_on_standby:
                raise RuntimeError("simulated standby failure")
            if env.standby.inStandby:
                return
            if not env.infobar.InfoBar.instance:
                return
            if self.simulate_enter:
                env.standby.inStandby = object()
                # Simulate native onEnterStandby -> standbyMessages()
                if self.tv_skip_messages:
                    self.tv_skip_messages = False
                    self.skip_consumed = True
                else:
                    self.cec_messages_sent += 1

        def deepstandby(self):
            self.deepstandby_calls += 1
            raise AssertionError("deepstandby must never be called")

        def wakeup(self):
            self.wakeup_calls += 1
            if self.raise_on_wakeup:
                raise RuntimeError("simulated wakeup failure")
            if env.standby.inStandby:
                env.standby.inStandby = None

        def handleTVRequest(self, request):
            self.handleTVRequest_calls += 1
            raise AssertionError("handleTVRequest must not be called")

    env.hdmi = FakeHdmiCec()
    env.components = types.ModuleType("Components")
    env.components.__path__ = []
    env.components_config = types.ModuleType("Components.config")
    env.components_config.config = types.SimpleNamespace()
    env.components_hdmicec = types.ModuleType("Components.HdmiCec")
    env.components_hdmicec.hdmi_cec = env.hdmi
    env.components.config = env.components_config
    env.components.HdmiCec = env.components_hdmicec

    stubs = {
        "enigma": env.enigma,
        "Plugins": env.plugins,
        "Plugins.Plugin": env.plugins_plugin,
        "Components": env.components,
        "Components.config": env.components_config,
        "Components.HdmiCec": env.components_hdmicec,
        "Screens": env.screens,
        "Screens.Standby": env.standby,
        "Screens.InfoBar": env.infobar,
    }
    for name, mod in stubs.items():
        sys.modules[name] = mod

    name = "cecinputswitch_plugin_test_%d" % id(env)
    spec = importlib.util.spec_from_file_location(name, PLUGIN_PATH)
    plugin = importlib.util.module_from_spec(spec)
    sys.modules[name] = plugin
    spec.loader.exec_module(plugin)
    env.plugin = plugin
    env.tmpdir = tmpdir
    env.conf_path = os.path.join(tmpdir, "cecinputswitch.conf")
    env.log_path = os.path.join(tmpdir, "logs", "cecinputswitch.log")
    plugin.CONF_FILE = env.conf_path
    plugin.LOG_FILE = env.log_path
    plugin._instance = None
    return env


class CecInputSwitchTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="cecinputswitch-test-")
        self.env = setup_env(self.tmpdir)
        self.plugin = self.env.plugin
        self.env.plugin.autostart(0)
        self.make_triggered = False
        self.orig_monotonic = real_time.monotonic
        self.clock = [1000.0]
        real_time.monotonic = lambda: self.clock[0]

    def tearDown(self):
        real_time.monotonic = self.orig_monotonic
        try:
            self.plugin.autostart(1)
        except Exception:
            pass
        sys.modules.pop(self.plugin.__name__, None)
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def write_config(self, text):
        with open(self.env.conf_path, "w", encoding="utf-8") as f:
            f.write(text)

    def log_text(self):
        try:
            with open(self.env.log_path, "r", encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    def send(self, message):
        for cb in list(self.env.signal.get()):
            cb(message)

    def trigger_frame(self, old=0x1100, new=0x1200, sender=5):
        controls = ((old >> 8) & 0xFF, old & 0xFF, (new >> 8) & 0xFF, new & 0xFF)
        self.send(make_fake_message(cmd=0x80, controls=controls, sender=sender))

    def send_set_sam(self, value=1, sender=5):
        self.send(make_fake_message(cmd=0x72, controls=(value,), sender=sender))

    def send_tv_osd(self, sender=0):
        self.send(make_fake_message(cmd=0x46, controls=(), sender=sender))

    def send_report_pa(self, sender=5):
        self.send(make_fake_message(cmd=0x84, controls=(0x10, 0x00, 0x05), sender=sender))

    def send_routing_info(self, pa=0x1100, sender=5, length=None):
        controls = ((pa >> 8) & 0xFF, pa & 0xFF)
        self.send(make_fake_message(cmd=0x81, controls=controls, sender=sender, length=length))

    def test_start_stop_registration_and_descriptor(self):
        self.assertEqual(len(self.env.signal.get()), 1)
        self.assertIn("plugin started", self.log_text())
        self.assertIn("own PA 1.1.0.0", self.log_text())
        self.assertIn("switch_la=5, switch_pa=auto, switch_stale_routing=False", self.log_text())
        # start twice is idempotent
        self.plugin._instance.start()
        self.assertEqual(len(self.env.signal.get()), 1)
        descriptors = self.plugin.Plugins()
        self.assertEqual(len(descriptors), 1)
        self.assertEqual(descriptors[0].kwargs["where"], 2)
        self.assertIs(descriptors[0].kwargs["fnc"], self.plugin.autostart)
        self.plugin.autostart(1)
        self.assertEqual(len(self.env.signal.get()), 0)
        self.assertFalse(self.env.last_timer.isActive())
        self.assertIn("plugin stopped", self.log_text())

    def test_immediate_standby_defaults(self):
        self.trigger_frame()
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.assertTrue(self.env.hdmi.skip_seen_before)
        self.assertTrue(self.env.hdmi.skip_consumed)
        self.assertFalse(self.env.hdmi.tv_skip_messages)
        self.assertEqual(self.env.hdmi.cec_messages_sent, 0)
        self.assertEqual(self.env.hdmi.deepstandby_calls, 0)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(self.env.hdmi.handleTVRequest_calls, 0)
        log = self.log_text()
        self.assertIn("RX 0x80 Routing Change from LA 05", log)
        self.assertIn("old=1.1.0.0 new=1.2.0.0 own=1.1.0.0", log)
        self.assertIn("raw=[80 11 00 12 00]", log)
        self.assertIn("ACTION: entering normal standby", log)
        self.assertIn("tv_skip_messages=True", log)

    def test_other_routing_changes_ignored(self):
        # Non-switch sender (e.g. TV) with old PA != own is still ignored.
        self.trigger_frame(old=0x0000, new=0x1000, sender=0)
        self.assertIn("ignored: old PA 0.0.0.0 is not own PA 1.1.0.0", self.log_text())
        # Routing that targets our own PA never triggers standby.
        self.trigger_frame(old=0x1100, new=0x1100, sender=5)
        self.assertIn("ignored: new PA equals own PA 1.1.0.0", self.log_text())
        self.trigger_frame(old=0x1000, new=0x1100, sender=5)
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertFalse(self.env.hdmi.tv_skip_messages)
        self.assertEqual(self.env.hdmi.handleTVRequest_calls, 0)
        # Unavailable own PA is ignored.
        self.env.ehdmi.pa = 0
        self.trigger_frame(old=0x1000, new=0x1200)
        self.assertIn("ignored: own physical address is unavailable", self.log_text())
        self.assertEqual(self.env.hdmi.standby_calls, 0)

    def test_switch_stale_old_pa_triggers_standby(self):
        # Observed after an Enigma2 restart: the switch reports 1.2->1.3 and
        # 1.0->1.3 instead of 1.1->1.2 when leaving our input.
        self.write_config("enabled=true\nswitch_stale_routing=true\n")
        self.trigger_frame(old=0x1200, new=0x1300, sender=5)
        self.assertIn("switch routing old PA 1.2.0.0 is stale; treating new PA 1.3.0.0 != own PA 1.1.0.0 as leaving our input", self.log_text())
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.assertTrue(self.env.hdmi.skip_consumed)
        self.assertEqual(self.env.hdmi.cec_messages_sent, 0)
        self.env.standby.inStandby = None
        self.clock[0] += 2
        self.trigger_frame(old=0x1000, new=0x1300, sender=5)
        self.assertEqual(self.env.hdmi.standby_calls, 2)
        self.assertEqual(self.env.hdmi.cec_messages_sent, 0)
        # TV reporting a routing change with old != own must not trigger.
        self.env.standby.inStandby = None
        self.clock[0] += 2
        self.trigger_frame(old=0x0000, new=0x1000, sender=0)
        self.assertEqual(self.env.hdmi.standby_calls, 2)

    def test_switch_stale_routing_default_false_ignores_stale_old_pa(self):
        # Default: only routing whose old PA is our own PA leaves our input.
        self.trigger_frame(old=0x1200, new=0x1300, sender=5)
        self.assertIn("ignored: old PA 1.2.0.0 is not own PA 1.1.0.0", self.log_text())
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        # A non-switch sender is never exempted, even with stale routing enabled.
        self.write_config("enabled=true\nswitch_stale_routing=true\n")
        self.trigger_frame(old=0x1200, new=0x1300, sender=0)
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertIn("ignored: old PA 1.2.0.0 is not own PA 1.1.0.0", self.log_text())

    def test_switch_la_configurable_and_disable(self):
        self.write_config(
            "enabled=true\ndelay_seconds=0\ndebounce_ms=0\n"
            "switch_la=6\nswitch_stale_routing=true\nsetsam_fallback=true\n"
        )
        # Old default LA 5 is no longer treated as the switch.
        self.trigger_frame(old=0x1200, new=0x1300, sender=5)
        self.send_set_sam(1, sender=5)
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        # Configured LA 6 is evaluated.
        self.trigger_frame(old=0x1200, new=0x1300, sender=6)
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.assertIn("switch routing old PA 1.2.0.0 is stale", self.log_text())
        self.env.standby.inStandby = None
        self.clock[0] += 2
        self.send_set_sam(1, sender=6)
        self.assertEqual(self.env.hdmi.standby_calls, 2)
        # switch_la=-1 disables switch-specific evaluation entirely.
        self.env.standby.inStandby = None
        self.write_config(
            "enabled=true\ndelay_seconds=0\ndebounce_ms=0\n"
            "switch_la=-1\nswitch_stale_routing=true\nsetsam_fallback=true\n"
        )
        rx_before = self.log_text().count("RX 0x72 Set System Audio Mode")
        self.trigger_frame(old=0x1200, new=0x1300, sender=6)
        self.send_set_sam(1, sender=6)
        self.assertEqual(self.env.hdmi.standby_calls, 2)
        self.assertEqual(self.log_text().count("RX 0x72 Set System Audio Mode"), rx_before)
        self.clock[0] += 2
        self.trigger_frame(old=0x1100, new=0x1200, sender=6)
        self.assertEqual(self.env.hdmi.standby_calls, 3)

    def test_non_routing_and_short_frames(self):
        self.send(make_fake_message(cmd=0x82, controls=(0x11, 0x00)))
        self.assertNotIn("RX 0x80", self.log_text())
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.send(make_fake_message(cmd=0x80, controls=(0x11, 0x00, 0x12), length=3))
        self.assertIn("len=3 (<4) ignored", self.log_text())
        self.assertEqual(self.env.hdmi.standby_calls, 0)

    def test_debounce(self):
        self.trigger_frame()
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.env.standby.inStandby = None  # simulate manual wakeup
        self.clock[0] = 1000.5
        self.trigger_frame(new=0x1300)
        self.assertIn("ignored: debounce active (500 ms < 1000 ms)", self.log_text())
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.clock[0] = 1001.2
        self.trigger_frame(new=0x1300)
        self.assertEqual(self.env.hdmi.standby_calls, 2)

    def test_debounce_zero_and_disabled_window(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=0\n")
        self.trigger_frame()
        self.env.standby.inStandby = None
        self.trigger_frame()
        self.assertEqual(self.env.hdmi.standby_calls, 2)

    def test_already_in_standby(self):
        self.env.standby.inStandby = object()
        self.trigger_frame()
        self.assertIn("ignored: receiver is already in standby", self.log_text())
        # switch_stale_routing adds a dedicated standby log for non-own targets.
        self.write_config("enabled=true\nswitch_stale_routing=true\n")
        self.trigger_frame(old=0x1200, new=0x1300, sender=5)
        self.assertIn("ignored: receiver is in standby and switch routing 1.2.0.0 -> 1.3.0.0 does not target own PA 1.1.0.0", self.log_text())
        self.trigger_frame(old=0x1100, new=0x1200, sender=0)
        self.assertIn("ignored: receiver is already in standby", self.log_text())
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertFalse(self.env.hdmi.tv_skip_messages)

    def test_delay_timer_pending_and_fire(self):
        self.write_config("enabled=true\ndelay_seconds=2\ndebounce_ms=1000\n")
        self.trigger_frame()
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertTrue(self.env.last_timer.isActive())
        self.assertEqual(self.env.last_timer.last_seconds, 2)
        self.assertIn("normal standby scheduled in 2 s", self.log_text())
        self.assertIn("cannot be cancelled by switching back", self.log_text())
        self.assertIn("return routing is not matched", self.log_text())
        self.trigger_frame(new=0x1300)
        self.assertIn("ignored: standby delay timer is already pending", self.log_text())
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.env.last_timer.fire()
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.assertTrue(self.env.hdmi.skip_seen_before)
        self.assertTrue(self.env.hdmi.skip_consumed)
        self.assertIn("mode=delayed", self.log_text())
        self.assertFalse(self.env.last_timer.isActive())

    def test_delay_cancelled_if_disabled_before_fire(self):
        self.write_config("enabled=false\n")
        self.trigger_frame()
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertIn("ignored: plug-in disabled", self.log_text())
        self.write_config("enabled=true\ndelay_seconds=2\n")
        self.trigger_frame()
        self.assertTrue(self.env.last_timer.isActive())
        self.write_config("enabled=false\n")
        self.env.last_timer.fire()
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertIn("delayed normal standby cancelled", self.log_text())

    def test_config_errors_fall_back_to_defaults(self):
        self.write_config(
            "enabled=maybe\n"
            "delay_seconds=abc\n"
            "debounce_ms=-5\n"
            "unknown_key=1\n"
            "wake_on_return=maybe\n"
            "this is broken\n"
        )
        self.trigger_frame()
        log = self.log_text()
        self.assertIn("config warning:", log)
        self.assertIn("invalid value for enabled", log)
        self.assertIn("invalid value for delay_seconds", log)
        self.assertIn("invalid value for debounce_ms", log)
        self.assertIn("invalid value for wake_on_return", log)
        self.assertIn("unknown option 'unknown_key'", log)
        self.assertIn("expected key=value", log)
        # defaults: enabled, delay 0, debounce 1000 -> immediate standby
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.assertFalse(self.env.last_timer.isActive())

    def test_config_reloaded_on_each_frame(self):
        self.trigger_frame()
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.env.standby.inStandby = None
        self.clock[0] += 5
        self.write_config("enabled=false\n")
        self.trigger_frame()
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.assertIn("ignored: plug-in disabled", self.log_text())
        self.write_config("enabled=true\ndelay_seconds=5\ndebounce_ms=0\n")
        self.trigger_frame()
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.assertTrue(self.env.last_timer.isActive())
        self.env.last_timer.fire()
        self.assertEqual(self.env.hdmi.standby_calls, 2)

    def test_infobar_missing_does_not_arm_skip_flag(self):
        self.env.infobar.InfoBar.instance = None
        self.trigger_frame()
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertFalse(self.env.hdmi.tv_skip_messages)
        self.assertIn("InfoBar instance unavailable", self.log_text())

    def test_standby_exception_resets_skip_flag(self):
        self.env.hdmi.raise_on_standby = True
        self.trigger_frame()
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.assertFalse(self.env.hdmi.tv_skip_messages)
        self.assertIn("ERROR while triggering standby", self.log_text())

    def test_message_exception_is_caught_and_logged(self):
        class BrokenMessage:
            def getCommand(self):
                raise RuntimeError("broken cec message")

        self.send(BrokenMessage())
        self.assertIn("ERROR in message handler", self.log_text())

    def test_skip_up_to_date_on_standby_entry(self):
        self.trigger_frame()
        self.assertTrue(self.env.hdmi.skip_consumed)
        self.assertEqual(self.env.hdmi.cec_messages_sent, 0)
        # second trigger after wake beyond debounce window
        self.env.standby.inStandby = None
        self.clock[0] += 2
        self.trigger_frame()
        self.assertEqual(self.env.hdmi.standby_calls, 2)
        self.assertEqual(self.env.hdmi.cec_messages_sent, 0)

    def test_wake_on_return_disabled_by_default(self):
        self.env.standby.inStandby = object()
        self.trigger_frame(old=0x1000, new=0x1100, sender=5)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertIsNotNone(self.env.standby.inStandby)
        self.assertIn("targets own PA 1.1.0.0 while in standby (wake_on_return disabled)", self.log_text())

    def test_wake_on_return_from_normal_standby(self):
        for old in (0x1000, 0x1200, 0x1300):
            self.write_config("enabled=true\nwake_on_return=true\n")
            self.env.standby.inStandby = object()
            self.clock[0] += 2
            before = self.env.hdmi.wakeup_calls
            self.trigger_frame(old=old, new=0x1100, sender=5)
            self.assertEqual(self.env.hdmi.wakeup_calls, before + 1)
            self.assertIsNone(self.env.standby.inStandby)
            log = self.log_text()
            self.assertIn("ACTION: waking receiver from normal standby", log)
            self.assertIn("from LA 05 targets own PA 1.1.0.0", log)
            self.assertIn("calling native hdmi_cec.wakeup()", log)
        self.assertEqual(self.env.hdmi.standby_calls, 0)

    def test_wake_on_return_requires_standby_and_own_target(self):
        self.write_config("wake_on_return=true\nswitch_stale_routing=true\n")
        # Awake and switch switches to our PA: no standby and no wake call.
        self.trigger_frame(old=0x1000, new=0x1100, sender=5)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertIn("ignored: new PA equals own PA 1.1.0.0", self.log_text())
        # In standby: switch routing to another input (e.g. 1.2->1.3 or
        # 1.0->1.2 when powered on to HDMI 2) must not wake.
        self.env.standby.inStandby = object()
        self.trigger_frame(old=0x1200, new=0x1300, sender=5)
        self.trigger_frame(old=0x1000, new=0x1200, sender=5)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertIn("does not target own PA 1.1.0.0", self.log_text())
        # Any sender whose routing targets our own PA wakes from normal standby.
        self.trigger_frame(old=0x1200, new=0x1100, sender=0)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)
        self.assertIsNone(self.env.standby.inStandby)
        # switch routing that targets our PA wakes from normal standby as well.
        self.env.standby.inStandby = object()
        self.clock[0] += 2
        self.trigger_frame(old=0x1300, new=0x1100, sender=5)
        self.assertEqual(self.env.hdmi.wakeup_calls, 2)
        self.assertIsNone(self.env.standby.inStandby)

    def test_wake_on_return_respects_enabled_and_logs_errors(self):
        self.write_config("enabled=false\nwake_on_return=true\n")
        self.env.standby.inStandby = object()
        self.trigger_frame(old=0x1000, new=0x1100, sender=5)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertIn("ignored: plug-in disabled", self.log_text())
        self.write_config("enabled=true\nwake_on_return=true\n")
        self.env.hdmi.raise_on_wakeup = True
        self.trigger_frame(old=0x1000, new=0x1100, sender=5)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)
        self.assertIn("ERROR while waking receiver", self.log_text())

    def test_wake_debounce(self):
        self.write_config("enabled=true\nwake_on_return=true\ndebounce_ms=1000\n")
        self.env.standby.inStandby = object()
        self.trigger_frame(old=0x1000, new=0x1100, sender=5)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)
        self.env.standby.inStandby = object()  # wake not completed yet
        self.clock[0] += 0.5
        self.trigger_frame(old=0x1000, new=0x1100, sender=5)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)
        self.assertIn("wake debounce active (500 ms < 1000 ms)", self.log_text())
        self.clock[0] += 0.6
        self.trigger_frame(old=0x1000, new=0x1100, sender=5)
        self.assertEqual(self.env.hdmi.wakeup_calls, 2)

    def test_setsam_awake_trigger_and_disabled_default(self):
        # Default: setsam_fallback is off, so SetSAM 1 alone does nothing.
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertNotIn("RX 0x72", self.log_text())
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=1000\nsetsam_fallback=true\n")
        self.send_set_sam(0)
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertIn("ignored: switch Set System Audio Mode value=0 (only value 1 is evaluated)", self.log_text())
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.assertTrue(self.env.hdmi.skip_seen_before)
        self.assertTrue(self.env.hdmi.skip_consumed)
        self.assertEqual(self.env.hdmi.cec_messages_sent, 0)
        self.assertEqual(self.env.hdmi.deepstandby_calls, 0)
        log = self.log_text()
        self.assertIn("RX 0x72 Set System Audio Mode from LA 05: len=1 value=1", log)
        self.assertIn("TRIGGER: switch Set System Audio Mode 1 treated as leaving our input (setsam_fallback)", log)
        self.assertIn("ACTION: entering normal standby (mode=setsam, old=? -> new=?)", log)
        self.assertIn("tv_skip_messages=True", log)

    def test_setsam_short_frame_and_non_switch_sender_ignored(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=0\nsetsam_fallback=true\n")
        self.send(make_fake_message(cmd=0x72, controls=(), sender=5))
        self.assertIn("RX 0x72 Set System Audio Mode from LA 05: len=0 (<1) ignored", self.log_text())
        self.send_set_sam(1, sender=0)
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertNotIn("RX 0x72 Set System Audio Mode from LA 05: len=1", self.log_text())

    def test_setsam_awake_guard_switch_report_pa(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=0\nsetsam_fallback=true\nsetsam_guard_ms=10000\n")
        self.send_report_pa()
        self.clock[0] += 5
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertIn("ignored: switch Set System Audio Mode 1 within switch Report Physical Address guard (5000 ms < 10000 ms)", self.log_text())
        self.clock[0] += 5.001
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.standby_calls, 1)

    def test_setsam_awake_guard_tv_osd(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=0\nsetsam_fallback=true\nsetsam_guard_ms=10000\n")
        self.send_tv_osd()
        self.clock[0] += 5
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertIn("ignored: switch Set System Audio Mode 1 within TV Give OSD Name guard (5000 ms < 10000 ms)", self.log_text())
        self.clock[0] += 5.001
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.standby_calls, 1)

    def test_setsam_awake_guard_plugin_wake_action(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=1000\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=10000\n")
        self.env.standby.inStandby = object()
        self.trigger_frame(old=0x1000, new=0x1100, sender=5)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)
        self.assertIsNone(self.env.standby.inStandby)
        self.clock[0] += 2
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertIn("ignored: switch Set System Audio Mode 1 within plugin wake action guard (2000 ms < 10000 ms)", self.log_text())
        self.clock[0] += 8.5
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.assertIn("mode=setsam", self.log_text())

    def test_setsam_awake_delay_timer_and_debounce(self):
        self.write_config("enabled=true\ndelay_seconds=2\ndebounce_ms=1000\nsetsam_fallback=true\n")
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertTrue(self.env.last_timer.isActive())
        self.assertEqual(self.env.last_timer.last_seconds, 2)
        self.assertIn("TRIGGER: switch Set System Audio Mode 1 treated as leaving our input; normal standby scheduled in 2 s", self.log_text())
        self.send_set_sam(1)
        self.assertIn("ignored: standby delay timer is already pending", self.log_text())
        self.env.last_timer.fire()
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.assertIn("mode=delayed", self.log_text())
        self.env.standby.inStandby = None
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=1000\nsetsam_fallback=true\n")
        self.clock[0] += 0.5
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.assertIn("ignored: debounce active (500 ms < 1000 ms)", self.log_text())
        self.clock[0] += 0.7
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.standby_calls, 2)

    def test_setsam_awake_guards_can_be_disabled_with_zero(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=0\nsetsam_fallback=true\nsetsam_guard_ms=0\n")
        self.send_report_pa()
        self.send_tv_osd()
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.assertNotIn("guard (", self.log_text())

    def test_setsam_non_switch_events_do_not_arm_guards_or_confirm(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=0\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=10000\nsetsam_query_window_ms=2000\n")
        self.send_report_pa(sender=0)
        self.send_tv_osd(sender=5)
        self.clock[0] += 1
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        # Standby: non-switch Routing Information is ignored, switch response decides.
        self.env.standby.inStandby = object()
        self.clock[0] = 2000.0
        self.send_set_sam(1)
        self.assertIn("PENDING: switch Set System Audio Mode 1 while in standby", self.log_text())
        self.assertEqual(self.env.ehdmi.sent_cec, [(0x0F, 0x80, "00001000")])
        self.clock[0] += 0.2
        self.send(make_fake_message(cmd=0x81, controls=(0x11, 0x00), sender=0))
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertIsNotNone(self.plugin._instance._pending_wake)
        self.clock[0] += 0.2
        self.send(make_fake_message(cmd=0x81, controls=(0x11, 0x00), sender=5))
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)
        self.assertIsNone(self.env.standby.inStandby)

    def test_setsam_standby_query_wakes_on_own_pa(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=1000\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=10000\nsetsam_query_window_ms=2000\n")
        self.env.standby.inStandby = object()
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(self.env.ehdmi.sent_cec, [(0x0F, 0x80, "00001000")])
        self.clock[0] += 0.3
        self.send_routing_info(0x1100)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertIsNone(self.env.standby.inStandby)
        log = self.log_text()
        self.assertIn("PENDING: switch Set System Audio Mode 1 while in standby; querying switch input via broadcast Routing Change 0.0.0.0 -> 1.0.0.0, waiting up to 2000 ms for switch Routing Information", log)
        self.assertIn("SENT: broadcast Routing Change to query switch current input [80 00 00 10 00]", log)
        self.assertIn("RX 0x81 Routing Information from LA 05: len=2 input=1.1.0.0 own=1.1.0.0 raw=[81 11 00]", log)
        self.assertIn("switch Routing Information reports own PA 1.1.0.0 after routing query; waking", log)
        self.assertIn("ACTION: waking receiver from normal standby (switch Routing Information from LA 05 reports own PA 1.1.0.0 after routing query); calling native hdmi_cec.wakeup()", log)
        # Subsequent SetSAM 1 right after the wake must not immediately re-enter standby.
        self.clock[0] += 0.338
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertIn("ignored: switch Set System Audio Mode 1 within plugin wake action guard", self.log_text())
        self.assertFalse(self.env.hdmi.tv_skip_messages)

    def test_setsam_standby_query_non_own_pa_does_not_wake(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=1000\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=10000\nsetsam_query_window_ms=2000\n")
        self.env.standby.inStandby = object()
        self.send_set_sam(1)
        self.assertEqual(len(self.env.ehdmi.sent_cec), 1)
        self.clock[0] += 0.4
        self.send_routing_info(0x1200)  # HDMI 2
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertIsNone(self.plugin._instance._pending_wake)
        self.assertIn("switch Routing Information reports input 1.2.0.0 != own PA 1.1.0.0 after routing query; no wake", self.log_text())
        # Next SetSAM 1 sends a fresh query; HDMI 3 also does not wake.
        self.clock[0] += 1.0
        self.send_set_sam(1)
        self.assertEqual(len(self.env.ehdmi.sent_cec), 2)
        self.clock[0] += 0.4
        self.send_routing_info(0x1300)  # HDMI 3
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertIn("switch Routing Information reports input 1.3.0.0 != own PA 1.1.0.0 after routing query; no wake", self.log_text())
        self.assertIsNotNone(self.env.standby.inStandby)

    def test_setsam_standby_pending_blocks_duplicate_and_wakes_later(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=1000\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=10000\nsetsam_query_window_ms=2000\n")
        self.env.standby.inStandby = object()
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(len(self.env.ehdmi.sent_cec), 1)
        self.clock[0] += 0.5
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(len(self.env.ehdmi.sent_cec), 1)
        self.assertIn("ignored: SetSAM wake already pending (waiting for switch Routing Information, 1500 ms left)", self.log_text())
        self.clock[0] += 0.4
        self.send_routing_info(0x1100)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)
        self.assertEqual(self.env.hdmi.standby_calls, 0)
        self.assertIsNone(self.env.standby.inStandby)

    def test_setsam_standby_pending_expiry_before_response_and_next_setsam(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=1000\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=10000\nsetsam_query_window_ms=2000\n")
        self.env.standby.inStandby = object()
        self.send_set_sam(1)
        self.clock[0] += 2.1
        self.send_routing_info(0x1200)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        log = self.log_text()
        self.assertIn("pending SetSAM wake expired before switch Routing Information (2.100 s > 2000 ms)", log)
        self.assertIn("ignored: switch Routing Information reports input 1.2.0.0 != own PA 1.1.0.0 while in standby", log)
        # Next SetSAM 1 logs expiry and sends a fresh query.
        self.clock[0] = 1010.0
        self.send_set_sam(1)
        self.clock[0] = 1015.0
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertIn("pending SetSAM wake expired before next SetSAM 1 (5.000 s > 2000 ms)", self.log_text())
        self.assertEqual(len(self.env.ehdmi.sent_cec), 3)
        self.clock[0] = 1015.4
        self.send_routing_info(0x1100)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)

    def test_setsam_standby_tv_osd_does_not_confirm_wake(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=1000\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=10000\nsetsam_query_window_ms=2000\n")
        self.env.standby.inStandby = object()
        self.send_tv_osd()
        self.clock[0] += 0.6
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(len(self.env.ehdmi.sent_cec), 1)
        self.clock[0] += 0.5
        self.send_tv_osd()
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertIsNotNone(self.plugin._instance._pending_wake)
        self.clock[0] += 0.5
        self.send_routing_info(0x1100)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)

    def test_setsam_standby_requires_wake_on_return_and_fallback(self):
        self.env.standby.inStandby = object()
        self.send_tv_osd()
        self.clock[0] += 0.5
        # fallback disabled by default
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(self.env.ehdmi.sent_cec, [])
        self.write_config("enabled=true\nwake_on_return=false\nsetsam_fallback=true\n")
        self.clock[0] += 10
        self.send_tv_osd()
        self.clock[0] += 0.5
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(self.env.ehdmi.sent_cec, [])
        self.assertIn("ignored: switch Set System Audio Mode 1 while in standby (wake_on_return disabled)", self.log_text())
        self.assertIsNotNone(self.env.standby.inStandby)

    def test_setsam_standby_window_zero_disables_wake(self):
        self.write_config("enabled=true\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=0\nsetsam_query_window_ms=0\n")
        self.env.standby.inStandby = object()
        self.clock[0] += 0.5
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(self.env.ehdmi.sent_cec, [])
        self.assertIn("ignored: SetSAM wake requires switch Routing Information from routing query but setsam_query_window_ms=0", self.log_text())

    def test_setsam_standby_guard_plugin_standby(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=1000\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=10000\nsetsam_query_window_ms=2000\n")
        self.trigger_frame(old=0x1100, new=0x1200, sender=5)
        self.assertEqual(self.env.hdmi.standby_calls, 1)
        self.assertIsNotNone(self.env.standby.inStandby)
        self.clock[0] = 1002.0
        self.send_tv_osd()
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(self.env.ehdmi.sent_cec, [])
        self.assertIn("ignored: SetSAM wake suppressed by plugin standby guard (2000 ms < 10000 ms)", self.log_text())
        self.clock[0] = 1010.1
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(len(self.env.ehdmi.sent_cec), 1)
        self.assertIn("PENDING: switch Set System Audio Mode 1 while in standby", self.log_text())
        self.clock[0] = 1010.5
        self.send_routing_info(0x1100)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)
        self.assertEqual(self.env.hdmi.standby_calls, 1)

    def test_setsam_standby_guard_switch_report_pa(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=1000\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=10000\nsetsam_query_window_ms=2000\n")
        self.env.standby.inStandby = object()
        self.send_report_pa()
        self.clock[0] = 1001.0
        self.send_tv_osd()
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(self.env.ehdmi.sent_cec, [])
        self.assertIn("ignored: SetSAM wake suppressed by switch Report Physical Address guard (1000 ms < 10000 ms)", self.log_text())
        self.clock[0] = 1010.1
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(len(self.env.ehdmi.sent_cec), 1)
        self.assertIn("PENDING: switch Set System Audio Mode 1 while in standby", self.log_text())
        self.clock[0] = 1010.5
        self.send_routing_info(0x1100)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)

    def test_setsam_standby_switch_routing_cancels_and_guards(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=1000\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=10000\nsetsam_query_window_ms=2000\n")
        self.env.standby.inStandby = object()
        self.send_set_sam(1)
        self.clock[0] = 1001.0
        self.trigger_frame(old=0x1000, new=0x1200, sender=5)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertIn("pending SetSAM wake cancelled: switch Routing Change", self.log_text())
        self.assertIsNone(self.plugin._instance._pending_wake)
        self.clock[0] = 1002.5
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(len(self.env.ehdmi.sent_cec), 1)
        self.assertIn("ignored: SetSAM wake suppressed by switch Routing Change guard (1500 ms < 10000 ms)", self.log_text())
        self.clock[0] = 1011.1
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(len(self.env.ehdmi.sent_cec), 2)
        self.assertIn("PENDING: switch Set System Audio Mode 1 while in standby", self.log_text())
        self.clock[0] = 1011.5
        self.send_routing_info(0x1100)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)

    def test_setsam_standby_switch_report_cancels_pending(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=1000\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=10000\nsetsam_query_window_ms=2000\n")
        self.env.standby.inStandby = object()
        self.send_set_sam(1)
        self.clock[0] = 1001.0
        self.send_report_pa()
        self.assertIn("pending SetSAM wake cancelled: switch Report Physical Address", self.log_text())
        self.assertIsNone(self.plugin._instance._pending_wake)
        self.clock[0] = 1012.0
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertEqual(len(self.env.ehdmi.sent_cec), 2)
        self.assertIn("PENDING: switch Set System Audio Mode 1 while in standby", self.log_text())
        self.clock[0] = 1012.4
        self.send_routing_info(0x1100)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)

    def test_setsam_standby_switch_set_sam_zero_cancels_pending(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=1000\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=10000\nsetsam_query_window_ms=2000\n")
        self.env.standby.inStandby = object()
        self.send_set_sam(1)
        self.clock[0] = 1001.0
        self.send_set_sam(0)
        self.assertIn("pending SetSAM wake cancelled: switch Set System Audio Mode 0", self.log_text())
        self.assertIsNone(self.plugin._instance._pending_wake)
        self.clock[0] = 1002.0
        self.send_routing_info(0x1300)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)

    def test_pending_wake_cleared_on_wake_and_stop(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=0\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=10000\nsetsam_query_window_ms=2000\n")
        self.env.standby.inStandby = object()
        self.send_set_sam(1)
        self.assertIsNotNone(self.plugin._instance._pending_wake)
        # External wakeup makes the stale pending wake irrelevant; TV OSD cleans it up.
        self.env.standby.inStandby = None
        self.clock[0] = 1001.0
        self.send_tv_osd()
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertIsNone(self.plugin._instance._pending_wake)
        self.assertIn("pending SetSAM wake cancelled: receiver is awake", self.log_text())
        # Pending wake is also dropped on stop and never fires after restart.
        self.clock[0] = 2000.0
        self.env.standby.inStandby = object()
        self.send_set_sam(1)
        self.assertIsNotNone(self.plugin._instance._pending_wake)
        self.plugin.autostart(1)
        self.assertIsNone(self.plugin._instance._pending_wake)
        self.clock[0] = 2001.0
        self.send_routing_info(0x1100)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)

    def test_routing_information_unsolicited_own_pa_wakes_with_guards(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=0\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=10000\nsetsam_query_window_ms=2000\n")
        self.env.standby.inStandby = object()
        # Non-own PA and short/non-switch frames are ignored.
        self.send_routing_info(0x1200)
        self.assertIn("ignored: switch Routing Information reports input 1.2.0.0 != own PA 1.1.0.0 while in standby", self.log_text())
        self.send_routing_info(0x1100, sender=0)
        self.send_routing_info(0x1100, length=1)
        self.assertIn("RX 0x81 Routing Information from LA 05: len=1 (<2) ignored", self.log_text())
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        # Guard after switch Report Physical Address.
        self.send_report_pa()
        self.clock[0] += 2
        self.send_routing_info(0x1100)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertIn("ignored: switch Routing Information own PA within switch Report Physical Address guard (2000 ms < 10000 ms)", self.log_text())
        # Guard after switch Routing Change.
        self.clock[0] += 10
        self.trigger_frame(old=0x1200, new=0x1300, sender=5)
        self.clock[0] += 1
        self.send_routing_info(0x1100)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertIn("ignored: switch Routing Information own PA within switch Routing Change guard (1000 ms < 10000 ms)", self.log_text())
        # After guards expire, own PA wakes.
        self.clock[0] += 10
        self.send_routing_info(0x1100)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)
        log = self.log_text()
        self.assertIn("switch Routing Information from LA 05 reports own PA 1.1.0.0 while in standby (unsolicited); waking", log)
        self.assertIn("ACTION: waking receiver from normal standby (switch Routing Information from LA 05 reports own PA 1.1.0.0); calling native hdmi_cec.wakeup()", log)

    def test_routing_query_send_error_is_logged_and_cleared(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=0\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=0\nsetsam_query_window_ms=2000\n")
        self.env.standby.inStandby = object()
        self.env.ehdmi.raise_on_send = True
        self.send_set_sam(1)
        self.assertEqual(self.env.hdmi.wakeup_calls, 0)
        self.assertIsNone(self.plugin._instance._pending_wake)
        self.assertIn("ERROR while sending routing query", self.log_text())

    def test_setsam_query_pa_derived_from_own_pa(self):
        self.write_config("enabled=true\ndelay_seconds=0\ndebounce_ms=0\nwake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=0\nsetsam_query_window_ms=2000\n")
        self.env.ehdmi.pa = 0x2100  # box on HDMI 2, switch expected at 2.0.0.0
        self.env.standby.inStandby = object()
        self.send_set_sam(1)
        self.assertEqual(self.env.ehdmi.sent_cec, [(0x0F, 0x80, "00002000")])
        log = self.log_text()
        self.assertIn("broadcast Routing Change 0.0.0.0 -> 2.0.0.0", log)
        self.assertIn("SENT: broadcast Routing Change to query switch current input [80 00 00 20 00]", log)
        self.clock[0] += 0.3
        self.send_routing_info(0x2100)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)
        self.assertIsNone(self.env.standby.inStandby)

    def test_setsam_query_pa_explicit_override(self):
        self.write_config(
            "enabled=true\ndelay_seconds=0\ndebounce_ms=0\n"
            "wake_on_return=true\nsetsam_fallback=true\nsetsam_guard_ms=0\n"
            "setsam_query_window_ms=2000\nswitch_pa=3.0.0.0\n"
        )
        self.env.ehdmi.pa = 0x2100
        self.env.standby.inStandby = object()
        self.send_set_sam(1)
        self.assertEqual(self.env.ehdmi.sent_cec, [(0x0F, 0x80, "00003000")])
        log = self.log_text()
        self.assertIn("broadcast Routing Change 0.0.0.0 -> 3.0.0.0", log)
        self.assertIn("SENT: broadcast Routing Change to query switch current input [80 00 00 30 00]", log)
        self.clock[0] += 0.3
        self.send_routing_info(0x2100)
        self.assertEqual(self.env.hdmi.wakeup_calls, 1)

    def test_switch_config_values_and_validation(self):
        self.write_config(
            "enabled=true\n"
            "switch_la=99\n"
            "switch_pa=0.0.0.0\n"
            "switch_stale_routing=maybe\n"
        )
        self.trigger_frame(old=0x0000, new=0x1000, sender=0)
        log = self.log_text()
        self.assertIn("invalid value for switch_la", log)
        self.assertIn("invalid value for switch_pa", log)
        self.assertIn("invalid value for switch_stale_routing", log)
        settings, warnings = self.plugin.load_config()
        self.assertEqual(settings["switch_la"], 5)
        self.assertIsNone(settings["switch_pa"])
        self.assertEqual(settings["switch_stale_routing"], False)
        self.write_config(
            "enabled=true\n"
            "switch_la=6\n"
            "switch_pa=2.1.0.0\n"
            "switch_stale_routing=yes\n"
        )
        settings, warnings = self.plugin.load_config()
        self.assertEqual(warnings, [])
        self.assertEqual(settings["switch_la"], 6)
        self.assertEqual(settings["switch_pa"], 0x2100)
        self.assertEqual(settings["switch_stale_routing"], True)
        self.write_config("switch_pa=auto\n")
        settings, warnings = self.plugin.load_config()
        self.assertEqual(warnings, [])
        self.assertIsNone(settings["switch_pa"])

    def test_setsam_config_values_and_validation(self):
        self.write_config(
            "enabled=true\n"
            "setsam_fallback=maybe\n"
            "setsam_guard_ms=-1\n"
            "setsam_query_window_ms=9999999\n"
        )
        self.trigger_frame(old=0x0000, new=0x1000, sender=0)
        log = self.log_text()
        self.assertIn("invalid value for setsam_fallback", log)
        self.assertIn("invalid value for setsam_guard_ms", log)
        self.assertIn("invalid value for setsam_query_window_ms", log)
        self.plugin.autostart(1)
        self.write_config(
            "enabled=true\n"
            "setsam_fallback=yes\n"
            "setsam_guard_ms=1234\n"
            "setsam_query_window_ms=4321\n"
        )
        self.plugin.autostart(0)
        log = self.log_text()
        self.assertIn("setsam_fallback=True, setsam_guard_ms=1234, setsam_query_window_ms=4321", log)
        settings, warnings = self.plugin.load_config()
        self.assertEqual(settings["setsam_fallback"], True)
        self.assertEqual(settings["setsam_guard_ms"], 1234)
        self.assertEqual(settings["setsam_query_window_ms"], 4321)
        self.assertEqual(warnings, [])

    def test_log_rotation(self):
        self.plugin.LOG_MAX_BYTES = 200
        self.plugin.LOG_BACKUPS = 2
        for i in range(40):
            self.plugin.log("rotation test line %02d padding padding padding" % i)
        self.assertTrue(os.path.exists(self.env.log_path))
        self.assertTrue(os.path.exists(self.env.log_path + ".1"))
        self.assertTrue(os.path.exists(self.env.log_path + ".2"))
        self.assertFalse(os.path.exists(self.env.log_path + ".3"))
        for path in (self.env.log_path, self.env.log_path + ".1", self.env.log_path + ".2"):
            self.assertLessEqual(os.path.getsize(path), 400)
        with open(self.env.log_path, "r", encoding="utf-8") as f:
            self.assertIn("rotation test line 39", f.read())


if __name__ == "__main__":
    unittest.main(verbosity=2)
