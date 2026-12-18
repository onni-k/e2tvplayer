# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 E2TVPlayer contributors
#
# Music on the box for the TV apps: folders and audio files under /media, their tags, cover
# pictures and lyrics. web.py serves the files themselves (/e2tvplayer/music/file, with Range).
#
# The tags of MP3 (ID3v2.2-2.4, ID3v1) and FLAC are read here, without extra packages; for other
# formats mutagen is used when the box has it (python3-mutagen), otherwise the file name is shown.

from __future__ import absolute_import, print_function

import hashlib
import os
import re
import struct
import subprocess
import threading

ROOT = "/media"
SKIP_ROOTS = ("autofs",)    # automount points: listing them would mount every share
AUDIO = {
	".mp3": "audio/mpeg", ".flac": "audio/flac", ".m4a": "audio/mp4", ".aac": "audio/aac",
	".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg", ".wav": "audio/wav", ".wma": "audio/x-ms-wma",
}
IMAGES = (".jpg", ".jpeg", ".png")
COVER_NAMES = ("cover", "folder", "front", "album", "albumart", "albumartlarge", "albumartsmall")
LYRIC_DIRS = ("", "lyrics", "Lyrics")
MAX_TAGGED = 400            # tags are read for this many files of a folder; the rest show their names
COVER_MAX = 400 * 1024      # bigger pictures are made smaller with ffmpeg when the box has it

_lock = threading.Lock()
_tag_cache = {}             # path -> (mtime, size, tags)


# ---------------------------------------------------------------- paths

def safe_path(path):
	"""The path when it is under /media and exists, else None (no '..', no other folders)."""
	if not path:
		return None
	p = os.path.normpath(path)
	if ".." in p.split("/") or not (p == ROOT or p.startswith(ROOT + "/")):
		return None
	return p if os.path.exists(p) else None


def is_audio(name):
	return os.path.splitext(name)[1].lower() in AUDIO


def roots():
	"""The drives and network shares under /media that have something in them."""
	out = []
	try:
		names = sorted(os.listdir(ROOT), key=lambda s: s.lower())
	except OSError:
		return out
	for n in names:
		p = os.path.join(ROOT, n)
		if n.startswith(".") or n in SKIP_ROOTS or not os.path.isdir(p):
			continue
		if n == "net":   # network shares are one level down
			try:
				for m in sorted(os.listdir(p), key=lambda s: s.lower()):
					q = os.path.join(p, m)
					if os.path.isdir(q) and _has_entries(q):
						out.append({"name": "net/" + m, "path": q})
			except OSError:
				pass
			continue
		if _has_entries(p):
			out.append({"name": n, "path": p})
	return out


def _has_entries(p):
	try:
		return bool(os.listdir(p))
	except OSError:
		return False


def _natural(s):
	return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def folder_cover(d, names=None):
	"""The picture file of a folder: cover.jpg, folder.jpg, ... or else the only picture there."""
	try:
		names = names if names is not None else os.listdir(d)
	except OSError:
		return None
	pics = [n for n in names if n.lower().endswith(IMAGES) and not n.startswith(".")]
	for want in COVER_NAMES:
		for n in pics:
			if os.path.splitext(n)[0].lower() == want:
				return os.path.join(d, n)
	if pics:
		pics.sort(key=_natural)
		return os.path.join(d, pics[0])
	return None


# ---------------------------------------------------------------- listing

def listing(path):
	"""Folders and audio files of a folder, or the drives when path is empty."""
	if not path:
		return {"path": "", "parent": None, "cover": False, "dirs": roots(), "files": []}
	d = safe_path(path)
	if not d or not os.path.isdir(d):
		return {"error": "folder not found", "path": path, "dirs": [], "files": []}
	try:
		names = os.listdir(d)
	except OSError as e:
		return {"error": str(e), "path": d, "dirs": [], "files": []}
	dirs, files = [], []
	for n in sorted(names, key=_natural):
		if n.startswith("."):
			continue
		p = os.path.join(d, n)
		if os.path.isdir(p):
			if n not in ("e2tvplayer", "movie", "timeshift", "epg", "picon", "logos", "lost+found"):
				dirs.append({"name": n, "path": p})
		elif is_audio(n):
			files.append(p)
	out_files = []
	lyr = _lyric_names(d, names)
	for i, p in enumerate(files):
		t = tags(p) if i < MAX_TAGGED else {}
		base = os.path.splitext(os.path.basename(p))[0]
		f = {
			"name": os.path.basename(p), "path": p,
			"title": t.get("title") or _title_from_name(base),
			"artist": t.get("artist", ""), "album": t.get("album", ""),
			"track": t.get("track", 0), "duration": t.get("duration", 0),
			"size": _size(p), "picture": bool(t.get("picture")),
			"lyrics": bool(t.get("lyrics")) or base.lower() in lyr,
		}
		out_files.append(f)
	# an album plays in track order when the files have track numbers
	if out_files and all(f["track"] for f in out_files) and len(set((f["album"], f["track"]) for f in out_files)) == len(out_files):
		out_files.sort(key=lambda f: (f["album"].lower(), f["track"]))
	parent = os.path.dirname(d)
	top = any(d == r["path"] for r in roots())
	return {
		"path": d, "parent": "" if top or parent == ROOT else parent,
		"cover": bool(folder_cover(d, names)) or any(f["picture"] for f in out_files[:1]),
		"dirs": dirs, "files": out_files,
	}


def _size(p):
	try:
		return os.path.getsize(p)
	except OSError:
		return 0


def _title_from_name(base):
	# "03 - Song name" -> "Song name"
	t = re.sub(r"^\d{1,3}[\s._-]+(-\s*)?", "", base).strip()
	return t or base


def _lyric_names(d, names):
	"""Lower-case base names that have a .lrc or .txt next to them or in a lyrics folder."""
	out = set()
	for sub in LYRIC_DIRS:
		try:
			ns = names if not sub else os.listdir(os.path.join(d, sub))
		except OSError:
			continue
		for n in ns:
			b, e = os.path.splitext(n)
			if e.lower() in (".lrc", ".txt"):
				out.add(b.lower())
	return out


# ---------------------------------------------------------------- tags

def tags(path, picture=False, lyrics=False):
	"""title, artist, album, track, duration (s); 'picture' and 'lyrics' are True when present,
	or (mime, bytes) and the text when asked for."""
	try:
		st = os.stat(path)
	except OSError:
		return {}
	if not picture and not lyrics:
		with _lock:
			c = _tag_cache.get(path)
		if c and c[0] == st.st_mtime and c[1] == st.st_size:
			return c[2]
	ext = os.path.splitext(path)[1].lower()
	t = {}
	try:
		with open(path, "rb") as f:
			if ext == ".mp3":
				t = _mp3(f, st.st_size, picture, lyrics)
			elif ext == ".flac":
				t = _flac(f, picture, lyrics)
	except Exception:
		t = {}
	if not t or (ext not in (".mp3", ".flac")):
		t = _mutagen(path, picture, lyrics) or t
	if not picture and not lyrics:
		with _lock:
			if len(_tag_cache) > 5000:
				_tag_cache.clear()
			_tag_cache[path] = (st.st_mtime, st.st_size, t)
	return t


def _dec(enc, b):
	if enc == 1:
		s = b.decode("utf-16", "replace")
	elif enc == 2:
		s = b.decode("utf-16-be", "replace")
	elif enc == 3:
		s = b.decode("utf-8", "replace")
	else:
		s = b.decode("latin-1", "replace")
	# ID3v2.4 lists several values separated by a terminator, each UTF-16 value with its own BOM
	return " / ".join(x.strip("\ufeff").strip() for x in s.split("\x00") if x.strip("\ufeff").strip())


def _split_term(enc, b):
	"""Splits b at the first terminator of the encoding: (before, after)."""
	if enc in (1, 2):
		i = 0
		while True:
			i = b.find(b"\x00\x00", i)
			if i < 0:
				return b, b""
			if i % 2 == 0:
				return b[:i], b[i + 2:]
			i += 1
	i = b.find(b"\x00")
	return (b, b"") if i < 0 else (b[:i], b[i + 1:])


def _syncsafe(b):
	return (b[0] << 21) | (b[1] << 14) | (b[2] << 7) | b[3]


def _num(s):
	m = re.match(r"\s*(\d+)", s or "")
	return int(m.group(1)) if m else 0


TEXT_IDS = {"TIT2": "title", "TT2": "title", "TPE1": "artist", "TP1": "artist", "TALB": "album", "TAL": "album",
	"TRCK": "track", "TRK": "track", "TLEN": "tlen", "TLE": "tlen", "TPE2": "albumartist", "TP2": "albumartist"}


def _mp3(f, size, picture, lyrics):
	t = {}
	head = f.read(10)
	audio_start = 0
	if len(head) == 10 and head[:3] == b"ID3":
		ver, flags = head[3], head[5]
		tag_len = _syncsafe(head[6:10])
		audio_start = 10 + tag_len + (10 if flags & 0x10 else 0)
		_id3v2(f, ver, flags, tag_len, t, picture, lyrics)
	elif size >= 128:
		f.seek(size - 128)
		v1 = f.read(128)
		if v1[:3] == b"TAG":
			for k, a, b in (("title", 3, 33), ("artist", 33, 63), ("album", 63, 93)):
				s = v1[a:b].split(b"\x00")[0].decode("latin-1").strip()
				if s:
					t[k] = s
			if v1[125] == 0 and v1[126]:
				t["track"] = v1[126]
	t["track"] = _num(str(t.get("track", "")))
	if not t["track"]:
		del t["track"]
	tlen = _num(t.pop("tlen", ""))
	aa = t.pop("albumartist", "")
	if aa and not t.get("artist"):
		t["artist"] = aa
	t["duration"] = round(tlen / 1000.0) if tlen else _mp3_duration(f, audio_start, size)
	return t


def _id3v2(f, ver, flags, tag_len, t, picture, lyrics):
	if tag_len <= 0 or tag_len > 64 * 1024 * 1024:
		return
	unsync = bool(flags & 0x80) and ver < 4
	pos, end = 10, 10 + tag_len
	if flags & 0x40 and ver >= 3:   # extended header
		f.seek(10)
		eh = f.read(4)
		pos += (_syncsafe(eh) if ver == 4 else struct.unpack(">I", eh)[0] + 4)
	idlen, hlen = (3, 6) if ver == 2 else (4, 10)
	data_needed = ("APIC", "PIC", "USLT", "ULT") if (picture or lyrics) else ()
	while pos + hlen <= end:
		f.seek(pos)
		h = f.read(hlen)
		if len(h) < hlen or h[0] == 0:
			break
		fid = h[:idlen].decode("latin-1", "replace")
		if ver == 2:
			fsize = (h[3] << 16) | (h[4] << 8) | h[5]
			fflags = 0
		elif ver == 4:
			fsize = _syncsafe(h[4:8])
			fflags = h[9]
		else:
			fsize = struct.unpack(">I", h[4:8])[0]
			fflags = h[9]
		if fsize <= 0 or pos + hlen + fsize > end:
			break
		body_at = pos + hlen
		pos = body_at + fsize
		key = TEXT_IDS.get(fid)
		if fid in ("APIC", "PIC"):
			t["picture"] = True
		if fid in ("USLT", "ULT"):
			t["lyrics"] = True
		if not key and fid not in data_needed:
			continue
		if (fid in ("APIC", "PIC") and not picture) or (fid in ("USLT", "ULT") and not lyrics):
			continue
		f.seek(body_at)
		b = f.read(fsize)
		if unsync or (ver == 4 and fflags & 0x02):
			b = b.replace(b"\xff\x00", b"\xff")
		if ver == 4 and fflags & 0x01:   # data length indicator
			b = b[4:]
		if not b:
			continue
		enc = b[0]
		if key:
			if key not in t:
				t[key] = _dec(enc, b[1:])
		elif fid in ("APIC", "PIC"):
			if isinstance(t.get("picture"), tuple):
				continue
			if fid == "PIC":
				fmt = b[1:4].decode("latin-1").lower()
				mime = "image/png" if fmt == "png" else "image/jpeg"
				rest = b[5:]
			else:
				mime_b, rest = _split_term(0, b[1:])
				mime = mime_b.decode("latin-1").lower() or "image/jpeg"
				if "/" not in mime:
					mime = "image/" + ("png" if "png" in mime else "jpeg")
				rest = rest[1:]   # picture type
			_desc, data = _split_term(enc, rest)
			if data:
				t["picture"] = (mime, data)
		elif fid in ("USLT", "ULT"):
			_desc, text = _split_term(enc, b[4:])
			s = _dec(enc, text) if enc not in (1, 2) else text.decode("utf-16" if enc == 1 else "utf-16-be", "replace")
			if s.strip():
				t["lyrics"] = s.replace("\r\n", "\n").replace("\r", "\n").strip("\x00")


BITRATES = {
	(1, 1): (0, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448),
	(1, 2): (0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384),
	(1, 3): (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
	(2, 1): (0, 32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256),
	(2, 2): (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
}
RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def _mp3_duration(f, start, size):
	"""Length from the Xing/Info or VBRI header of the first frame, else from the bitrate."""
	f.seek(start)
	buf = f.read(64 * 1024)
	i = 0
	while i + 4 <= len(buf):
		if buf[i] == 0xFF and buf[i + 1] & 0xE0 == 0xE0:
			ver_bits, layer_bits = (buf[i + 1] >> 3) & 3, (buf[i + 1] >> 1) & 3
			br_i, sr_i = buf[i + 2] >> 4, (buf[i + 2] >> 2) & 3
			if ver_bits != 1 and layer_bits != 0 and br_i not in (0, 15) and sr_i != 3:
				break
		i += 1
	else:
		return 0
	h = buf[i:i + 4]
	ver_bits, layer_bits = (h[1] >> 3) & 3, (h[1] >> 1) & 3
	mpeg1 = ver_bits == 3
	layer = 4 - layer_bits
	rate = RATES[ver_bits][(h[2] >> 2) & 3]
	kbps = BITRATES[(1 if mpeg1 else 2, layer if mpeg1 else (1 if layer == 1 else 2))][h[2] >> 4]
	mono = (h[3] >> 6) == 3
	spf = 384 if layer == 1 else (1152 if (layer == 2 or mpeg1) else 576)
	side = (17 if mono else 32) if mpeg1 else (9 if mono else 17)
	x = buf[i + 4 + side:i + 4 + side + 16]
	if x[:4] in (b"Xing", b"Info") and len(x) >= 12 and struct.unpack(">I", x[4:8])[0] & 1:
		frames = struct.unpack(">I", x[8:12])[0]
		return int(round(frames * spf / float(rate)))
	v = buf[i + 36:i + 36 + 18]
	if v[:4] == b"VBRI" and len(v) >= 18:
		frames = struct.unpack(">I", v[14:18])[0]
		return int(round(frames * spf / float(rate)))
	audio = size - start - i
	return int(round(audio * 8 / (kbps * 1000.0))) if kbps else 0


def _flac(f, picture, lyrics):
	if f.read(4) != b"fLaC":
		return {}
	t, comments = {}, {}
	while True:
		h = f.read(4)
		if len(h) < 4:
			break
		last, btype, blen = h[0] & 0x80, h[0] & 0x7F, (h[1] << 16) | (h[2] << 8) | h[3]
		if btype == 0:
			b = f.read(blen)
			rate = (b[10] << 12) | (b[11] << 4) | (b[12] >> 4)
			total = ((b[13] & 0x0F) << 32) | struct.unpack(">I", b[14:18])[0]
			if rate:
				t["duration"] = int(round(total / float(rate)))
		elif btype == 4:
			b = f.read(blen)
			n = struct.unpack("<I", b[:4])[0]
			p = 4 + n
			count = struct.unpack("<I", b[p:p + 4])[0]
			p += 4
			for _ in range(count):
				ln = struct.unpack("<I", b[p:p + 4])[0]
				s = b[p + 4:p + 4 + ln].decode("utf-8", "replace")
				p += 4 + ln
				if "=" in s:
					k, v = s.split("=", 1)
					k = k.upper()
					if k in comments:
						comments[k] += " / " + v
					else:
						comments[k] = v
		elif btype == 6:
			t["picture"] = True
			if picture and not isinstance(t.get("picture"), tuple):
				b = f.read(blen)
				p = 4
				ml = struct.unpack(">I", b[p:p + 4])[0]
				mime = b[p + 4:p + 4 + ml].decode("latin-1") or "image/jpeg"
				p += 4 + ml
				dl = struct.unpack(">I", b[p:p + 4])[0]
				p += 4 + dl + 16
				pl = struct.unpack(">I", b[p:p + 4])[0]
				t["picture"] = (mime, b[p + 4:p + 4 + pl])
			else:
				f.seek(blen, 1)
		else:
			f.seek(blen, 1)
		if last:
			break
	for k, key in (("TITLE", "title"), ("ARTIST", "artist"), ("ALBUM", "album")):
		if comments.get(k):
			t[key] = comments[k]
	if not t.get("artist") and comments.get("ALBUMARTIST"):
		t["artist"] = comments["ALBUMARTIST"]
	if _num(comments.get("TRACKNUMBER")):
		t["track"] = _num(comments.get("TRACKNUMBER"))
	text = comments.get("LYRICS") or comments.get("UNSYNCEDLYRICS") or comments.get("SYNCEDLYRICS")
	if text:
		t["lyrics"] = text if lyrics else True
	return t


def _mutagen(path, picture, lyrics):
	try:
		import mutagen
	except ImportError:
		return {}
	try:
		m = mutagen.File(path, easy=False)
	except Exception:
		return {}
	if m is None:
		return {}
	t = {}
	try:
		t["duration"] = int(round(m.info.length))
	except Exception:
		pass
	tg = getattr(m, "tags", None) or {}

	def first(*keys):
		for k in keys:
			try:
				v = tg.get(k)
			except Exception:
				v = None
			if v:
				v = v[0] if isinstance(v, list) else v
				v = v.text[0] if hasattr(v, "text") else v
				if isinstance(v, tuple):
					v = v[0]
				return str(v)
		return ""
	t["title"] = first("\xa9nam", "TITLE", "title", "Title")
	t["artist"] = first("\xa9ART", "ARTIST", "artist", "Author", "aART")
	t["album"] = first("\xa9alb", "ALBUM", "album", "WM/AlbumTitle")
	tr = first("trkn", "TRACKNUMBER", "tracknumber", "WM/TrackNumber")
	t["track"] = _num(tr)
	ly = first("\xa9lyr", "LYRICS", "UNSYNCEDLYRICS", "lyrics")
	if ly:
		t["lyrics"] = ly if lyrics else True
	try:
		covr = tg.get("covr") if hasattr(tg, "get") else None
	except Exception:
		covr = None
	if covr:
		t["picture"] = (("image/png" if getattr(covr[0], "imageformat", 13) == 14 else "image/jpeg"), bytes(covr[0])) if picture else True
	pics = getattr(m, "pictures", None)
	if pics:
		t["picture"] = (pics[0].mime or "image/jpeg", pics[0].data) if picture else True
	return dict((k, v) for k, v in t.items() if v)


# ---------------------------------------------------------------- covers

def cover(path):
	"""(mime, bytes) of the cover of a folder or an audio file, or None."""
	p = safe_path(path)
	if not p:
		return None
	if os.path.isdir(p):
		fc = folder_cover(p)
		if fc:
			return _image_file(fc)
		try:
			first = sorted((n for n in os.listdir(p) if is_audio(n)), key=_natural)[:3]
		except OSError:
			first = []
		for n in first:
			pic = tags(os.path.join(p, n), picture=True).get("picture")
			if isinstance(pic, tuple):
				return _small(pic[0], pic[1], os.path.join(p, n))
		return None
	pic = tags(p, picture=True).get("picture")
	if isinstance(pic, tuple):
		return _small(pic[0], pic[1], p)
	fc = folder_cover(os.path.dirname(p))
	return _image_file(fc) if fc else None


def _image_file(p):
	try:
		with open(p, "rb") as f:
			data = f.read(16 * 1024 * 1024)
	except OSError:
		return None
	return _small("image/png" if p.lower().endswith(".png") else "image/jpeg", data, p)


def _small(mime, data, src):
	"""Big pictures (several MB covers) are slow for old TVs: scaled to 600 px with ffmpeg."""
	if len(data) <= COVER_MAX:
		return mime, data
	try:
		from .shots import find_ffmpeg, data_dir
	except Exception:
		return mime, data
	ff = find_ffmpeg()
	if not ff:
		return mime, data
	try:
		st = os.stat(src)
		key = hashlib.md5(("%s|%s|%s|%d" % (src, st.st_mtime, st.st_size, len(data))).encode("utf-8")).hexdigest()
		d = data_dir("music-covers")
		out = os.path.join(d, key + ".jpg")
		if not os.path.isfile(out):
			p = subprocess.Popen([ff, "-v", "error", "-y", "-i", "pipe:0", "-vf", "scale='min(600,iw)':-2", "-q:v", "4", "-frames:v", "1", out],
				stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
			p.communicate(data, timeout=20)
		with open(out, "rb") as f:
			return "image/jpeg", f.read()
	except Exception:
		return mime, data


# ---------------------------------------------------------------- lyrics

LRC_TIME = re.compile(r"\[(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)\]")


def parse_lrc(text):
	"""[[seconds, line], ...] of an LRC text, or None when it has no time stamps."""
	offset = 0.0
	m = re.search(r"\[offset:\s*([+-]?\d+)\]", text, re.I)
	if m:
		offset = int(m.group(1)) / 1000.0
	lines = []
	for raw in text.splitlines():
		stamps = LRC_TIME.findall(raw)
		if not stamps:
			continue
		words = LRC_TIME.sub("", raw)
		words = re.sub(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>", "", words).strip()   # word times (enhanced LRC)
		for mm, ss in stamps:
			sec = int(mm) * 60 + float(ss.replace(":", "."))
			lines.append([round(max(0.0, sec - offset), 2), words])
	if len(lines) < 2:
		return None
	lines.sort(key=lambda x: x[0])
	return lines


def _read_text(p):
	try:
		with open(p, "rb") as f:
			b = f.read(512 * 1024)
	except OSError:
		return None
	for enc in ("utf-8-sig", "utf-16") if b[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252", "latin-1"):
		try:
			return b.decode(enc)
		except UnicodeDecodeError:
			continue
	return b.decode("latin-1", "replace")


def lyrics(path):
	"""{"type": "lrc", "lines": [[s, text], ...]} | {"type": "text", "text": ...} | {"type": "none"}"""
	p = safe_path(path)
	if not p or os.path.isdir(p):
		return {"type": "none"}
	d, base = os.path.dirname(p), os.path.splitext(os.path.basename(p))[0]
	found = []
	for sub in LYRIC_DIRS:
		dd = os.path.join(d, sub) if sub else d
		try:
			names = os.listdir(dd)
		except OSError:
			continue
		for n in names:
			b, e = os.path.splitext(n)
			if b.lower() == base.lower() and e.lower() in (".lrc", ".txt"):
				found.append((0 if e.lower() == ".lrc" else 1, os.path.join(dd, n)))
	found.sort()
	texts = [(_read_text(fp), fp) for _, fp in found]
	emb = tags(p, lyrics=True).get("lyrics")
	if isinstance(emb, str) and emb.strip():
		texts.append((emb, "tag"))
	for text, src in texts:
		if not text:
			continue
		lines = parse_lrc(text)
		if lines:
			return {"type": "lrc", "lines": lines, "source": os.path.basename(src)}
	for text, src in texts:
		if text and text.strip():
			plain = "\n".join(l.rstrip() for l in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")).strip()
			return {"type": "text", "text": plain, "source": os.path.basename(src)}
	return {"type": "none"}
