# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 E2TVPlayer contributors
#
# Internet radio for the TV apps, from the RadioBrowser database (https://www.radio-browser.info/).
# The box asks RadioBrowser directly (no other plugin needed), keeps the favourites, the stations
# played last and the chosen region in its data folder (shared by all TVs), and relays streams for
# the Samsung apps: old TVs cannot open today's HTTPS, and the relay reads the song titles (ICY).

from __future__ import absolute_import, print_function

import hashlib
import json
import os
import random
import re
import socket
import ssl
import subprocess
import threading
import time

try:
	from urllib.parse import urlencode, urlsplit, quote
	from urllib.request import Request, urlopen
except ImportError:   # pragma: no cover - Python 2
	from urllib import urlencode, quote
	from urlparse import urlsplit
	from urllib2 import Request, urlopen

DISCOVERY_HOST = "all.api.radio-browser.info"
FALLBACK_SERVERS = ["https://de1.api.radio-browser.info", "https://de2.api.radio-browser.info",
	"https://fi1.api.radio-browser.info"]
TIMEOUT = 8
LIST_LIMIT = 300
RECENT_MAX = 30
CACHE_STATIONS = 30 * 60
CACHE_LISTS = 24 * 3600
VERSION = "dev"     # set by web.py

_lock = threading.RLock()
_servers = []
_cache = {}         # key -> (time, data)
_stations = {}      # uuid -> slim station, from every list served
_now = {}           # uuid -> {"title": ..., "time": ...} from the relay (ICY StreamTitle)
_state = None       # favourites, recent, region (radio.json)

# the app language decides the first region: Finnish -> Finland, Swedish -> Sweden, English -> stations in English
DEFAULT_REGION = {"fi": ("country", "FI"), "sv": ("country", "SE"), "en": ("language", "english")}


def user_agent():
	return "E2TVPlayer/%s (Enigma2)" % VERSION


# ---------------------------------------------------------------- RadioBrowser

def servers():
	"""Mirrors from the DNS of all.api.radio-browser.info, as its documentation asks."""
	with _lock:
		if _servers:
			return list(_servers)
	hosts = []
	try:
		for entry in socket.getaddrinfo(DISCOVERY_HOST, 443, 0, 0, socket.IPPROTO_TCP):
			try:
				name = socket.gethostbyaddr(entry[4][0])[0]
			except (socket.herror, socket.gaierror, OSError):
				continue
			if name.endswith("radio-browser.info") and "https://" + name not in hosts:
				hosts.append("https://" + name)
	except (socket.gaierror, OSError):
		pass
	random.shuffle(hosts)
	found = hosts or list(FALLBACK_SERVERS)
	with _lock:
		_servers[:] = found
	return found


def fetch_json(url):
	"""GET url -> parsed JSON (separate so that the tests can replace it)."""
	r = urlopen(Request(url, headers={"User-Agent": user_agent()}), timeout=TIMEOUT)
	try:
		return json.loads(r.read().decode("utf-8", "replace"))
	finally:
		r.close()


def api(endpoint, params=None, max_age=CACHE_STATIONS):
	"""RadioBrowser endpoint (json/...), from the cache when fresh; the next mirror on failure."""
	q = ("?" + urlencode(sorted((k, v) for k, v in (params or {}).items() if v not in (None, "")))) if params else ""
	key = endpoint + q
	with _lock:
		c = _cache.get(key)
	if c and time.time() - c[0] < max_age:
		return c[1]
	last = None
	ss = servers()
	for i, base in enumerate(ss):
		try:
			data = fetch_json(base + "/" + endpoint + q)
		except Exception as e:
			last = e
			continue
		if i:
			with _lock:   # the mirror that answered goes first next time
				_servers[:] = [base] + [s for s in _servers if s != base]
		with _lock:
			if len(_cache) > 200:
				_cache.clear()
			_cache[key] = (time.time(), data)
		return data
	if c:
		return c[1]   # old data is better than nothing when RadioBrowser cannot be reached
	raise IOError("RadioBrowser: %s" % (last or "no server"))


def slim(s):
	"""The fields the TV apps use (from a RadioBrowser station, or one kept in the favourites)."""
	tags = s.get("tags") or ""
	if not isinstance(tags, list):
		tags = [t.strip() for t in tags.split(",") if t.strip()]
	url = (s.get("url_resolved") or s.get("url") or "").strip()
	favicon = (s.get("favicon") or "").strip()
	st = {
		"uuid": s.get("stationuuid") or s.get("uuid") or "",
		"name": (s.get("name") or "").strip() or url,
		"url": url,
		"logo": bool(favicon),
		"favicon": favicon,
		"country": s.get("country") or "",
		"countrycode": (s.get("countrycode") or "").upper(),
		"language": s.get("language") or "",
		"tags": tags[:4],
		"codec": (s.get("codec") or "").upper(),
		"bitrate": int(s.get("bitrate") or 0),
		"hls": bool(s.get("hls")) and str(s.get("hls")) not in ("0", "False") or ".m3u8" in url.lower(),
		"homepage": s.get("homepage") or "",
	}
	if st["uuid"]:
		with _lock:
			_stations[st["uuid"]] = st
	return st


_SORT_LAST = {u"å": u"{", u"ä": u"|", u"æ": u"|", u"ö": u"}", u"ø": u"}"}   # the characters after z


def sort_key(name):
	"""Alphabetical as in Finnish and Swedish (å ä ö after z), other accents and leading symbols ignored."""
	import unicodedata
	n = (name or u"").strip().lower()
	n = re.sub(u"^[^\\w]+", u"", n, flags=re.UNICODE) or n
	out = []
	for ch in n:
		if ch in _SORT_LAST:
			out.append(_SORT_LAST[ch])
		else:
			out.append(u"".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c)))
	return u"".join(out)


def by_name(lst):
	return sorted(lst, key=lambda s: sort_key(s.get("name", "")))


def _search(params):
	# the most played stations, shown by name
	p = {"hidebroken": "true", "order": "clickcount", "reverse": "true", "limit": LIST_LIMIT}
	p.update(params)
	return by_name([slim(s) for s in api("json/stations/search", p) if s.get("url_resolved") or s.get("url")])


def stations(by, value):
	if by == "country":
		return _search({"countrycode": value.upper()})
	if by == "language":
		return _search({"language": value.lower(), "languageExact": "true"})
	if by == "tag":
		return _search({"tag": value.lower(), "tagExact": "true"})
	if by == "name":
		return _search({"name": value})
	raise ValueError("unknown list: %s" % by)


def countries():
	out = []
	for c in api("json/countries", None, CACHE_LISTS):
		code = (c.get("iso_3166_1") or c.get("countrycode") or "").upper()
		n = int(c.get("stationcount") or 0)
		if code and n:
			out.append({"code": code, "name": c.get("name") or code, "count": n})
	out.sort(key=lambda c: sort_key(c["name"]))
	return out


def languages():
	out = []
	for c in api("json/languages", None, CACHE_LISTS):
		name = (c.get("name") or "").strip()
		n = int(c.get("stationcount") or 0)
		if name and n >= 5:   # one-station languages are mostly misspellings
			out.append({"code": name.lower(), "name": name[:1].upper() + name[1:], "count": n})
	out.sort(key=lambda c: sort_key(c["name"]))
	return out


def station(uuid):
	"""A station from the lists already served, the favourites and recent, or RadioBrowser."""
	with _lock:
		s = _stations.get(uuid)
	if s:
		return s
	st = state()
	for s in st["favs"] + st["recent"]:
		if s.get("uuid") == uuid:
			return s
	res = api("json/stations/byuuid", {"uuids": uuid})
	return slim(res[0]) if res else None


def click(uuid):
	"""Counts the play at RadioBrowser (its popularity order); runs in a thread, errors ignored."""
	def run():
		try:
			api("json/url/" + quote(uuid), None, 0)
		except Exception:
			pass
	t = threading.Thread(target=run)
	t.daemon = True
	t.start()


# ---------------------------------------------------------------- favourites, recent, region

def _state_file():
	from .shots import data_dir
	return os.path.join(data_dir("radio"), "radio.json")


def state():
	global _state
	with _lock:
		if _state is None:
			try:
				with open(_state_file()) as f:
					_state = json.load(f)
			except Exception:
				_state = {}
			_state.setdefault("favs", [])
			_state.setdefault("recent", [])
			_state.setdefault("region", None)
		return _state


def _save():
	with _lock:
		data = json.dumps(state(), indent=1)
	p = _state_file()
	try:
		with open(p + ".tmp", "w") as f:
			f.write(data)
		os.rename(p + ".tmp", p)
	except OSError:
		pass


def _keep(s):
	return dict((k, s.get(k)) for k in ("uuid", "name", "url", "logo", "favicon", "country", "countrycode", "language",
		"tags", "codec", "bitrate", "hls", "homepage"))


def set_fav(uuid, on):
	s = station(uuid)
	if not s:
		raise KeyError(uuid)
	with _lock:
		st = state()
		st["favs"] = [x for x in st["favs"] if x.get("uuid") != uuid]
		if on:
			st["favs"].append(_keep(s))
	_save()
	return on


def is_fav(uuid):
	return any(x.get("uuid") == uuid for x in state()["favs"])


def played(uuid):
	"""The station goes first in the recent list; returns the station."""
	s = station(uuid)
	if not s:
		raise KeyError(uuid)
	with _lock:
		st = state()
		st["recent"] = ([_keep(s)] + [x for x in st["recent"] if x.get("uuid") != uuid])[:RECENT_MAX]
	_save()
	click(uuid)
	return s


def region(lang):
	"""(kind, code, name) of the region list: the one chosen last, or by the app language."""
	r = state().get("region")
	if r and r.get("kind") and r.get("code"):
		return r
	kind, code = DEFAULT_REGION.get(lang, ("country", "FI"))
	return {"kind": kind, "code": code, "name": ""}


def set_region(kind, code, name):
	with _lock:
		state()["region"] = {"kind": kind, "code": code, "name": name}
	_save()


def home(lang):
	"""The first radio page: favourites, recent and the region."""
	st = state()
	r = region(lang)
	if not r.get("name"):
		try:
			names = dict((c["code"], c["name"]) for c in (countries() if r["kind"] == "country" else languages()))
			r = dict(r, name=names.get(r["code"], r["code"]))
		except Exception:
			r = dict(r, name=r["code"])
	return {"favs": by_name(st["favs"]), "recent": st["recent"], "region": r}


def mark(lst):
	"""Adds 'fav' to the stations of a list."""
	favs = set(x.get("uuid") for x in state()["favs"])
	return [dict(s, fav=s.get("uuid") in favs) for s in lst]


# ---------------------------------------------------------------- now playing (from the relay)

def now(uuid):
	with _lock:
		n = _now.get(uuid)
	return n or {"title": "", "time": 0}


def _set_now(uuid, title):
	with _lock:
		_now[uuid] = {"title": title, "time": int(time.time())}


def parse_icy(meta):
	"""StreamTitle of an ICY metadata block ('StreamTitle='Artist - Song';StreamUrl='';')."""
	m = re.search(br"StreamTitle='(.*?)';", meta, re.S)
	if not m:
		return None
	raw = m.group(1)
	for enc in ("utf-8", "cp1252", "latin-1"):
		try:
			return raw.decode(enc).strip()
		except UnicodeDecodeError:
			continue
	return raw.decode("latin-1", "replace").strip()


# ---------------------------------------------------------------- relay

def _open(url, redirects=5):
	"""Raw HTTP/1.0 GET that also accepts SHOUTcast's 'ICY 200 OK' (http.client does not).
	Returns (sock file, headers dict, final url)."""
	for _ in range(redirects + 1):
		u = urlsplit(url)
		port = u.port or (443 if u.scheme == "https" else 80)
		s = socket.create_connection((u.hostname, port), timeout=15)
		if u.scheme == "https":
			ctx = ssl.create_default_context()
			try:
				s = ctx.wrap_socket(s, server_hostname=u.hostname)
			except ssl.SSLError:
				# boxes with an old CA bundle: the stream is public audio, so it is played anyway
				ctx = ssl._create_unverified_context()
				s = ctx.wrap_socket(socket.create_connection((u.hostname, port), timeout=15), server_hostname=u.hostname)
		path = (u.path or "/") + ("?" + u.query if u.query else "")
		req = "GET %s HTTP/1.0\r\nHost: %s\r\nUser-Agent: %s\r\nIcy-MetaData: 1\r\nAccept: */*\r\nConnection: close\r\n\r\n" % (
			path, u.hostname + ("" if u.port is None else ":%d" % u.port), user_agent())
		s.sendall(req.encode("utf-8"))
		f = s.makefile("rb")
		status = f.readline(4096).decode("latin-1", "replace").strip()
		headers = {}
		while True:
			line = f.readline(8192)
			if not line or line in (b"\r\n", b"\n"):
				break
			k, _, v = line.decode("latin-1", "replace").partition(":")
			headers[k.strip().lower()] = v.strip()
		parts = status.split(" ")
		code = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
		if code in (301, 302, 303, 307, 308) and headers.get("location"):
			f.close()
			s.close()
			loc = headers["location"]
			url = loc if "://" in loc else "%s://%s%s" % (u.scheme, u.netloc, loc if loc.startswith("/") else "/" + loc)
			continue
		if code != 200:
			f.close()
			s.close()
			raise IOError("%s: %s" % (url, status or "no answer"))
		return f, headers, url
	raise IOError("too many redirects")


def _is_playlist(headers, url):
	ct = headers.get("content-type", "").lower()
	low = url.lower().split("?")[0]
	return ct.startswith("audio/x-scpls") or "mpegurl" in ct or low.endswith((".pls", ".m3u", ".m3u8"))


def _playlist_url(text):
	"""The first stream of a .pls/.m3u playlist that a station gives instead of the stream."""
	for line in text.splitlines():
		line = line.strip()
		m = re.match(r"(?i)^file\d*=(.+)$", line)
		cand = m.group(1).strip() if m else line
		if cand.lower().startswith(("http://", "https://")):
			return cand
	return None


class Relay(object):
	"""Copies a station's stream to one TV, without the ICY metadata, whose titles go to now()."""

	def __init__(self, uuid, url, start, write, finish):
		self.uuid, self.url = uuid, url
		self.start, self.write, self.finish = start, write, finish   # called in the reactor thread by web.py
		self.gone = False
		self.stopped = threading.Event()

	def stop(self):
		self.gone = True
		self.stopped.set()

	def _hls(self, url, text):
		"""HLS: the segments' audio as one stream (Orsay TVs cannot play HLS radio themselves)."""
		from . import hls
		started = []
		_set_now(self.uuid, "")

		def write(chunk, ext):
			if self.gone:
				self.stopped.set()
				return
			if not started:
				started.append(1)
				self.start(hls.CONTENT_TYPES.get(ext, "audio/aac"))
			self.write(chunk)
		hls.follow(url, text, self.stopped, write, user_agent(), lambda t: _set_now(self.uuid, t))

	def run(self):
		f = None
		try:
			f, headers, url = _open(self.url)
			for _ in range(3):   # a playlist may point to another playlist or to HLS
				if not _is_playlist(headers, url):
					break
				text = f.read(1024 * 1024).decode("utf-8", "replace")
				f.close()
				f = None
				if "#EXT-X-" in text:
					self._hls(url, text)
					self.finish(None)
					return
				pl = _playlist_url(text)
				if not pl:
					raise IOError("%s: no stream in the playlist" % url)
				f, headers, url = _open(pl)
			ctype = headers.get("content-type", "audio/mpeg").split(";")[0].strip() or "audio/mpeg"
			if ctype in ("text/html", "application/octet-stream", "audio/x-scpls"):
				ctype = "audio/mpeg"
			metaint = int(headers.get("icy-metaint") or 0)
			name = headers.get("icy-name", "")
			self.start(ctype)
			if metaint <= 0:
				_set_now(self.uuid, "")
			while not self.gone:
				if metaint > 0:
					data = _read_exact(f, metaint)
					if not data:
						break
					self.write(data)
					n = f.read(1)
					if not n:
						break
					size = ord(n) * 16
					if size:
						meta = _read_exact(f, size)
						t = parse_icy(meta)
						if t is not None and t != name:
							_set_now(self.uuid, t)
				else:
					data = f.read(8192)
					if not data:
						break
					self.write(data)
		except Exception as e:
			self.finish(str(e))
			return
		finally:
			try:
				if f:
					f.close()
			except Exception:
				pass
		self.finish(None)


def _read_exact(f, n):
	out = b""
	while len(out) < n:
		chunk = f.read(n - len(out))
		if not chunk:
			break
		out += chunk
	return out


# ---------------------------------------------------------------- logos

def logo(uuid):
	"""(mime, bytes) of a station's logo, fetched by the box (old TVs: no modern HTTPS) and kept."""
	s = station(uuid)
	if not s or not s.get("favicon"):
		return None
	from .shots import data_dir
	d = data_dir("radio-logos")
	key = hashlib.md5(s["favicon"].encode("utf-8")).hexdigest()
	for ext, mime in ((".jpg", "image/jpeg"), (".png", "image/png"), (".gif", "image/gif")):
		p = os.path.join(d, key + ext)
		if os.path.isfile(p):
			if os.path.getsize(p) == 0:
				return None   # it failed before
			with open(p, "rb") as f:
				return mime, f.read()
	try:
		r = urlopen(Request(s["favicon"], headers={"User-Agent": user_agent()}), timeout=TIMEOUT)
		data = r.read(4 * 1024 * 1024)
		r.close()
	except Exception:
		data = b""
	mime = _image_type(data)
	if not mime:
		open(os.path.join(d, key + ".jpg"), "wb").close()   # remembered as missing
		return None
	ext = {"image/png": ".png", "image/gif": ".gif"}.get(mime, ".jpg")
	if len(data) > 300 * 1024 or mime not in ("image/png", "image/jpeg", "image/gif"):
		data, mime, ext = _small(data, mime, ext)
	with open(os.path.join(d, key + ext), "wb") as f:
		f.write(data)
	return mime, data


def _image_type(b):
	if b[:3] == b"\xff\xd8\xff":
		return "image/jpeg"
	if b[:8] == b"\x89PNG\r\n\x1a\n":
		return "image/png"
	if b[:4] == b"GIF8":
		return "image/gif"
	if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
		return "image/webp"
	if b[:4] == b"\x00\x00\x01\x00":
		return "image/x-icon"
	return None


def _small(data, mime, ext):
	"""Big logos, and WebP/ICO that old TVs cannot show, as a 400 px PNG with ffmpeg if the box has it."""
	try:
		from .shots import find_ffmpeg
		ff = find_ffmpeg()
		if not ff:
			return data, mime, ext
		p = subprocess.Popen([ff, "-v", "error", "-i", "pipe:0", "-vf", "scale='min(400,iw)':-2", "-frames:v", "1",
			"-f", "image2pipe", "-vcodec", "png", "pipe:1"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
		out, _err = p.communicate(data, timeout=20)
		if out[:8] == b"\x89PNG\r\n\x1a\n":
			return out, "image/png", ".png"
	except Exception:
		pass
	return data, mime, ext
