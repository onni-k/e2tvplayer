# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 E2TVPlayer contributors
from __future__ import absolute_import

from Components.ActionMap import ActionMap
from Components.config import ConfigSubsection, ConfigText, ConfigYesNo, config
from Components.Label import Label
from Components.ScrollLabel import ScrollLabel
from Plugins.Plugin import PluginDescriptor
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from enigma import getDesktop

from . import info, update, web

config.plugins.e2tvplayer = ConfigSubsection()
config.plugins.e2tvplayer.autoupdate = ConfigYesNo(default=True)
config.plugins.e2tvplayer.skipversion = ConfigText(default="")

FIRST_CHECK = 120          # s after start-up: the network and the GUI are ready
CHECK_EVERY = 24 * 3600


def info_text():
	"""The same content as in the browser at http://box/e2tvplayer"""
	ip = info.box_ip()
	body = info.page_html(ip, web.VERSION, web.APP_TITLE, web.MOUNT, web.ZIP_NAME, bool(web.apk_path()), web.is_registered())
	return info.html_to_text(body, ip)


class E2TVPlayerInfo(Screen):
	if getDesktop(0).size().width() >= 1920:
		skin = """
		<screen name="E2TVPlayerInfo" position="center,center" size="1500,900" title="E2TVPlayer">
			<widget name="text" position="30,20" size="1440,800" font="Regular;30" />
			<widget name="hint" position="30,840" size="1440,45" font="Regular;28" foregroundColor="#00aaaaaa" />
		</screen>"""
	else:
		skin = """
		<screen name="E2TVPlayerInfo" position="center,center" size="1000,600" title="E2TVPlayer">
			<widget name="text" position="20,15" size="960,530" font="Regular;20" />
			<widget name="hint" position="20,560" size="960,30" font="Regular;18" foregroundColor="#00aaaaaa" />
		</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle("E2TVPlayer %s" % web.VERSION)
		self["text"] = ScrollLabel(info_text())
		self["hint"] = Label("")
		self["actions"] = ActionMap(["OkCancelActions", "DirectionActions", "ColorActions"], {
			"ok": self.close,
			"cancel": self.close,
			"up": self["text"].pageUp,
			"down": self["text"].pageDown,
			"left": self["text"].pageUp,
			"right": self["text"].pageDown,
			"green": self.check,
			"yellow": self.toggleAuto,
		}, -1)
		self.hint()

	def hint(self, busy=False):
		if busy:
			self["hint"].setText(info.T("Checking GitHub for a newer version..."))
			return
		auto = info.T("on") if config.plugins.e2tvplayer.autoupdate.value else info.T("off")
		self["hint"].setText(info.T("OK / EXIT = close    up/down = scroll    green = check for updates    yellow = automatic check: %s") % auto)

	def toggleAuto(self):
		c = config.plugins.e2tvplayer.autoupdate
		c.value = not c.value
		c.save()
		self.hint()

	def check(self):
		self.hint(True)

		def found(res):
			self.hint()
			rel, text = res
			if rel:
				self.session.open(E2TVPlayerUpdate, rel, text)
			else:
				self.session.open(MessageBox, info.T("E2TVPlayer %s is the newest version.") % web.VERSION,
					MessageBox.TYPE_INFO, timeout=8)

		def failed(err):
			self.hint()
			self.session.open(MessageBox, info.T("Cannot reach GitHub: %s") % err.getErrorMessage(), MessageBox.TYPE_ERROR)
		_threaded(lambda: update.check(web.VERSION), found, failed)


def _threaded(work, done, failed=None):
	from twisted.internet import threads
	d = threads.deferToThread(work)
	d.addCallbacks(done, failed or (lambda err: None))


class E2TVPlayerUpdate(Screen):
	"""A newer version on GitHub: what changed, and install or not."""
	if getDesktop(0).size().width() >= 1920:
		skin = """
		<screen name="E2TVPlayerUpdate" position="center,center" size="1500,900" title="E2TVPlayer">
			<widget name="head" position="30,20" size="1440,50" font="Regular;34" />
			<widget name="text" position="30,90" size="1440,730" font="Regular;28" />
			<widget name="hint" position="30,840" size="1440,45" font="Regular;28" foregroundColor="#00aaaaaa" />
		</screen>"""
	else:
		skin = """
		<screen name="E2TVPlayerUpdate" position="center,center" size="1000,600" title="E2TVPlayer">
			<widget name="head" position="20,15" size="960,34" font="Regular;24" />
			<widget name="text" position="20,60" size="960,480" font="Regular;19" />
			<widget name="hint" position="20,560" size="960,30" font="Regular;18" foregroundColor="#00aaaaaa" />
		</screen>"""

	def __init__(self, session, rel, text):
		Screen.__init__(self, session)
		self.rel, self.busy = rel, False
		self.setTitle(info.T("E2TVPlayer update"))
		self["head"] = Label(info.T("E2TVPlayer %s is available (installed: %s). What is new:") % (rel["version"], web.VERSION))
		self["text"] = ScrollLabel(text or rel.get("url", ""))
		self["hint"] = Label(info.T("green = update now    yellow = skip this version    EXIT = later    up/down = scroll"))
		self["actions"] = ActionMap(["OkCancelActions", "DirectionActions", "ColorActions"], {
			"cancel": self.later,
			"red": self.later,
			"green": self.install,
			"yellow": self.skip,
			"up": self["text"].pageUp,
			"down": self["text"].pageDown,
			"left": self["text"].pageUp,
			"right": self["text"].pageDown,
		}, -1)

	def later(self):
		if not self.busy:
			self.close(False)

	def skip(self):
		if self.busy:
			return
		config.plugins.e2tvplayer.skipversion.value = self.rel["version"]
		config.plugins.e2tvplayer.skipversion.save()
		self.close(False)

	def install(self):
		if self.busy:
			return
		self.busy = True
		self["hint"].setText(info.T("Downloading and installing E2TVPlayer %s...") % self.rel["version"])

		def done(res):
			self.busy = False
			ok, out = res
			if ok:
				self.session.openWithCallback(self.restart, MessageBox,
					info.T("E2TVPlayer %s is installed. Restart the GUI now to take it into use?") % self.rel["version"],
					MessageBox.TYPE_YESNO)
			else:
				self.failed(out)

		def failed(err):
			self.busy = False
			self.failed(err.getErrorMessage())
		_threaded(lambda: update.install(self.rel), done, failed)

	def failed(self, msg):
		self["hint"].setText(info.T("green = update now    yellow = skip this version    EXIT = later    up/down = scroll"))
		self.session.open(MessageBox, info.T("The update failed:") + "\n" + (msg or "")[-600:], MessageBox.TYPE_ERROR)

	def restart(self, yes):
		if yes:
			# opened from this screen while it is still the current one: Enigma2 refuses a modal
			# screen opened from a screen that is closing ("Modal open are allowed only from a
			# screen which is modal") and the GUI crashed
			from Screens.Standby import TryQuitMainloop
			self.session.open(TryQuitMainloop, 3)
		else:
			self.close(True)


def _auto_check():
	"""In the background after start-up and once a day; asks on the screen when GitHub has a newer
	version that was not skipped."""
	from twisted.internet import reactor
	reactor.callLater(CHECK_EVERY, _auto_check)
	if not config.plugins.e2tvplayer.autoupdate.value:
		return

	def found(res):
		rel, text = res
		if rel and rel["version"] != config.plugins.e2tvplayer.skipversion.value:
			from Tools import Notifications
			Notifications.AddNotificationWithCallback(lambda *a: None, E2TVPlayerUpdate, rel, text)
	_threaded(lambda: update.check(web.VERSION), found)


def main(session, **kwargs):
	web.register()
	session.open(E2TVPlayerInfo)


def sessionstart(reason, **kwargs):
	if reason == 0:
		web.register()
		try:
			from twisted.internet import reactor
			reactor.callLater(FIRST_CHECK, _auto_check)
		except Exception:
			pass


def Plugins(**kwargs):
	return [
		PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=sessionstart),
		PluginDescriptor(
			name="E2TVPlayer",
			description=info.T("Recordings and live TV for Samsung and Google TV televisions"),
			where=PluginDescriptor.WHERE_PLUGINMENU,
			icon="plugin.png",
			fnc=main,
		),
	]
