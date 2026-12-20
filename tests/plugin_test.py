# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""The plugin's screens with stand-ins for the Enigma2 modules: the update flow (check, what is
new, install, restart, skip, automatic check). The Enigma2 GUI itself is only on the box."""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "enigma2", "src"))
FAILS = []


def check(ok, name):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        FAILS.append(name)


def module(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    parent, _, child = name.rpartition(".")
    if parent:
        if parent not in sys.modules:
            module(parent)
        setattr(sys.modules[parent], child, m)
    return m


class Widget(object):
    def __init__(self, text=""):
        self.text = text

    def setText(self, t):
        self.text = t

    def pageUp(self):
        pass

    pageDown = pageUp


class ActionMap(object):
    def __init__(self, contexts, actions, prio=0):
        self.actions = actions


class Screen(object):
    def __init__(self, session):
        self.session, self.widgets, self.closed = session, {}, None

    def __setitem__(self, k, v):
        self.widgets[k] = v

    def __getitem__(self, k):
        return self.widgets[k]

    def setTitle(self, t):
        self.title = t

    def close(self, *a):
        self.closed = a
        self.session.closing = self


class MessageBox(Screen):
    TYPE_YESNO, TYPE_INFO, TYPE_ERROR = 0, 1, 3

    def __init__(self, session, text, type=0, timeout=0):
        Screen.__init__(self, session)
        self.text, self.type = text, type


class Value(object):
    def __init__(self, default):
        self.value = default
        self.saved = 0

    def save(self):
        self.saved += 1


class Section(object):
    pass


class Session(object):
    def __init__(self):
        self.opened = []
        self.closing = None

    def open(self, cls, *a, **k):
        # Enigma2: a modal screen cannot be opened from a screen that is closing
        if self.closing is not None:
            closing, self.closing = self.closing, None
            raise RuntimeError("Modal open are allowed only from a screen which is modal! (%s closed)" % type(closing).__name__)
        s = cls(self, *a, **k)
        self.opened.append(s)
        return s

    def openWithCallback(self, cb, cls, *a, **k):
        s = self.open(cls, *a, **k)
        s.callback = cb
        return s


config = types.SimpleNamespace(plugins=Section())
notifications = []
module("Components.ActionMap", ActionMap=ActionMap)
module("Components.config", ConfigSubsection=Section, ConfigText=lambda default="": Value(default),
       ConfigYesNo=lambda default=False: Value(default), config=config)
module("Components.Label", Label=Widget)
module("Components.ScrollLabel", ScrollLabel=Widget)
module("Components.Language", language=types.SimpleNamespace(getLanguage=lambda: "fi_FI"))
module("Plugins.Plugin", PluginDescriptor=types.SimpleNamespace(WHERE_SESSIONSTART=1, WHERE_PLUGINMENU=2))
module("Screens.Screen", Screen=Screen)
module("Screens.MessageBox", MessageBox=MessageBox)
module("Screens.Standby", TryQuitMainloop=type("TryQuitMainloop", (Screen,), {
    "__init__": lambda self, session, mode: (Screen.__init__(self, session), setattr(self, "mode", mode))[0]}))
module("Tools.Notifications", AddNotificationWithCallback=lambda cb, cls, *a: notifications.append((cls, a)))
module("enigma", getDesktop=lambda n: types.SimpleNamespace(size=lambda: types.SimpleNamespace(width=lambda: 1920)))

# deferToThread runs the work at once: the flow, not the threads, is tested here
later = []
fake_threads = types.SimpleNamespace(deferToThread=None)


class Done(object):
    def __init__(self, work):
        self.work = work

    def addCallbacks(self, ok, fail):
        try:
            r = self.work()
        except Exception as e:
            fail(types.SimpleNamespace(getErrorMessage=lambda: str(e)))
            return
        ok(r)


fake_threads.deferToThread = Done
module("twisted.internet", threads=fake_threads, reactor=types.SimpleNamespace(callLater=lambda t, f, *a: later.append((t, f))))

from E2TVPlayer import plugin, update, web  # noqa: E402

REL = {"version": "9.9.9", "tag": "v9.9.9", "file": "enigma2-plugin-extensions-e2tvplayer_9.9.9_all.ipk",
       "ipk": "http://x/ipk", "size": 1, "notes": "", "url": "http://x"}
state = {"check": (REL, u"9.9.9\n\u2022 NEW: Everything"), "install": (True, "Upgrading")}
update.check = lambda installed: state["check"] if not isinstance(state["check"], Exception) else (_ for _ in ()).throw(state["check"])
update.install = lambda rel: state["install"]
web.register = lambda: None

s = Session()
scr = s.open(plugin.E2TVPlayerInfo)
check("vihreä = tarkista päivitykset" in scr["hint"].text and "päällä" in scr["hint"].text,
      "plugin screen (Finnish box): green checks for updates, automatic check on: " + scr["hint"].text)
acts = scr.widgets["actions"].actions
acts["yellow"]()
check("pois" in scr["hint"].text and config.plugins.e2tvplayer.autoupdate.value is False
      and config.plugins.e2tvplayer.autoupdate.saved == 1, "yellow: automatic check off, saved")
acts["yellow"]()
acts["green"]()
up = s.opened[-1]
check(isinstance(up, plugin.E2TVPlayerUpdate) and "9.9.9" in up["head"].text and "(asennettu: %s)" % web.VERSION in up["head"].text
      and "NEW: Everything" in up["text"].text, "green: a newer version, what is new: " + up["head"].text)
up.widgets["actions"].actions["green"]()
box = s.opened[-1]
check(isinstance(box, MessageBox) and box.type == MessageBox.TYPE_YESNO and "9.9.9 on asennettu" in box.text,
      "update now: installed, asks to restart the GUI: " + box.text)
s.closing = None   # the MessageBox has closed when its callback runs
try:
    box.callback(True)
    check(type(s.opened[-1]).__name__ == "TryQuitMainloop" and s.opened[-1].mode == 3,
          "yes: the GUI restarts (opened from the update screen while it is current)")
except RuntimeError as e:
    check(False, "yes: the GUI restarts: " + str(e))
up2 = s.open(plugin.E2TVPlayerUpdate, REL, "x")
up2.widgets["actions"].actions["green"]()
s.opened[-1].callback(False)
check(up2.closed == (True,), "no: the update screen closes, restart later")
s.closing = None

up = s.open(plugin.E2TVPlayerUpdate, REL, "x")
state["install"] = (False, "Collected errors: * no space")
up.widgets["actions"].actions["green"]()
check(isinstance(s.opened[-1], MessageBox) and "Päivitys epäonnistui" in s.opened[-1].text and "no space" in s.opened[-1].text
      and up.closed is None, "install fails: the error of opkg, the update screen stays")
up.widgets["actions"].actions["yellow"]()
check(config.plugins.e2tvplayer.skipversion.value == "9.9.9" and up.closed == (False,), "yellow: this version skipped")
s.closing = None   # later key presses come after the close

state["check"] = (None, "")
acts["green"]()
check(isinstance(s.opened[-1], MessageBox) and "on uusin versio" in s.opened[-1].text, "no newer version: says so")
state["check"] = IOError("timed out")
acts["green"]()
check(isinstance(s.opened[-1], MessageBox) and "GitHubiin ei saada yhteyttä" in s.opened[-1].text and "timed out" in s.opened[-1].text,
      "no network: says so")

# automatic: after start-up, then once a day; a skipped version is not offered
plugin.sessionstart(0)
check(later and later[-1][0] == plugin.FIRST_CHECK, "start-up: the first check is scheduled")
state["check"] = (REL, "x")
later[-1][1]()
check(later[-1][0] == plugin.CHECK_EVERY and not notifications, "automatic check: the skipped version is not offered")
config.plugins.e2tvplayer.skipversion.value = ""
later[-1][1]()
check(notifications and notifications[-1][0] is plugin.E2TVPlayerUpdate and notifications[-1][1][0] is REL,
      "automatic check: a newer version is offered on the screen")
config.plugins.e2tvplayer.autoupdate.value = False
n = len(notifications)
later[-1][1]()
check(len(notifications) == n, "automatic check off: nothing is asked")

print("%d failed" % len(FAILS) if FAILS else "all ok")
sys.exit(1 if FAILS else 0)
