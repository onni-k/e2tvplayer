# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 E2TVPlayer contributors
"""Updates of the box plugin from the GitHub releases: the newest release, the CHANGELOG sections
newer than the installed version, and installing its .ipk with opkg. No Enigma2 imports: the
screens are in plugin.py."""
from __future__ import absolute_import

import json
import os
import re
import ssl
import subprocess

try:
	from urllib.request import Request, urlopen
except ImportError:   # pragma: no cover - Python 2
	from urllib2 import Request, urlopen

REPO = "onni-k/e2tvplayer"
LATEST = "https://api.github.com/repos/%s/releases/latest" % REPO
CHANGELOG = "https://raw.githubusercontent.com/%s/%s/CHANGELOG.md"
TIMEOUT = 20
OPKG = "opkg"


def fetch(url, limit=1024 * 1024):
	req = Request(url, headers={"User-Agent": "E2TVPlayer", "Accept": "application/vnd.github+json"})
	try:
		r = urlopen(req, timeout=TIMEOUT)
	except Exception as e:
		if "CERTIFICATE" not in str(e).upper():
			raise
		# boxes with an old CA bundle; the package is checked by its name and size
		r = urlopen(req, timeout=TIMEOUT, context=ssl._create_unverified_context())
	try:
		return r.read(limit)
	finally:
		r.close()


def version_tuple(v):
	"""'v1.3.4' / '1.3.4' / '0.1.021' -> (1, 3, 4); pre-release suffixes are ignored."""
	m = re.match(r"v?(\d+(?:\.\d+)*)", (v or "").strip())
	return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def newer(a, b):
	"""True when version a is newer than version b."""
	ta, tb = version_tuple(a), version_tuple(b)
	n = max(len(ta), len(tb))
	return ta + (0,) * (n - len(ta)) > tb + (0,) * (n - len(tb))


def latest():
	"""The newest stable release: {"version", "tag", "name", "ipk", "size", "notes", "url"};
	None when it has no box package."""
	rel = json.loads(fetch(LATEST).decode("utf-8"))
	if rel.get("draft") or rel.get("prerelease"):
		return None
	for a in rel.get("assets") or []:
		name = a.get("name", "")
		if name.startswith("enigma2-plugin-extensions-e2tvplayer_") and name.endswith(".ipk"):
			tag = rel.get("tag_name", "")
			return {"version": ".".join(str(x) for x in version_tuple(tag)), "tag": tag,
				"name": rel.get("name") or tag, "ipk": a.get("browser_download_url", ""), "file": name,
				"size": a.get("size") or 0, "notes": rel.get("body") or "", "url": rel.get("html_url", "")}
	return None


def md_to_text(md):
	"""Markdown of the notes and the CHANGELOG as plain text for the box screen."""
	out = []
	for line in md.replace("\r", "").split("\n"):
		line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
		line = line.replace("**", "").replace("`", "")
		m = re.match(r"#+\s*(.*)", line)
		if m:
			if out and out[-1]:
				out.append("")
			out.append(m.group(1))
			continue
		m = re.match(r"(\s*)[*-]\s+(.*)", line)
		if m:
			line = m.group(1) + u"\u2022 " + m.group(2)
		out.append(line.rstrip())
	text = "\n".join(out)
	return re.sub(r"\n{3,}", "\n\n", text).strip()


def changes(md, installed, new):
	"""The CHANGELOG sections after the installed version up to the new one, as markdown."""
	keep, out = False, []
	for line in md.replace("\r", "").split("\n"):
		m = re.match(r"##\s+v?(\d+(?:\.\d+)+)\s*$", line)
		if m:
			v = m.group(1)
			keep = newer(v, installed) and not newer(v, new)
		if keep:
			out.append(line)
	return "\n".join(out).strip()


def changelog_text(rel, installed):
	"""What changed since the installed version: the CHANGELOG of the release, else its notes."""
	try:
		md = fetch(CHANGELOG % (REPO, rel["tag"])).decode("utf-8", "replace")
		part = changes(md, installed, rel["version"])
		if part:
			return md_to_text(part)
	except Exception:
		pass
	return md_to_text(rel.get("notes", ""))


def check(installed):
	"""(release, changelog text) when GitHub has a newer version, else (None, "")."""
	rel = latest()
	if not rel or not newer(rel["version"], installed):
		return None, ""
	return rel, changelog_text(rel, installed)


def install(rel, tmp="/tmp"):
	"""Downloads the .ipk of the release and installs it with opkg. (ok, opkg's output)."""
	name = os.path.basename(rel["file"])
	if not re.match(r"^enigma2-plugin-extensions-e2tvplayer_[\w.+-]+_all\.ipk$", name):
		return False, "unexpected package name: %s" % name
	data = fetch(rel["ipk"], 64 * 1024 * 1024)
	if rel.get("size") and len(data) != rel["size"]:
		return False, "download incomplete: %d of %d bytes" % (len(data), rel["size"])
	path = os.path.join(tmp, name)
	with open(path, "wb") as f:
		f.write(data)
	try:
		p = subprocess.Popen([OPKG, "install", path], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
		out = p.communicate()[0].decode("utf-8", "replace")
		return p.returncode == 0, out.strip()
	except OSError as e:
		return False, str(e)
	finally:
		try:
			os.remove(path)
		except OSError:
			pass
