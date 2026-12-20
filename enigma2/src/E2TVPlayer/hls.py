# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 E2TVPlayer contributors
#
# HLS (.m3u8) radio as one continuous audio stream, for TVs that cannot play HLS themselves
# (Samsung Orsay). Pure Python, no ffmpeg: the playlist is followed, new segments are downloaded
# and their audio is handed on as one elementary stream (ADTS AAC or MP3; fragmented MP4 as is).
# MPEG-TS segments are unpacked. Taken from MediaPlayer3's hls_support.py (same licence);
# the ID3 tags of packed audio segments are read for the song title instead of only dropped.

from __future__ import absolute_import

import re
import ssl

try:
	from urllib.parse import urljoin
	from urllib.request import Request, urlopen
except ImportError:   # pragma: no cover - Python 2
	from urlparse import urljoin
	from urllib2 import Request, urlopen

TIMEOUT = 15
MAX_FAILURES = 5
CONTENT_TYPES = {".aac": "audio/aac", ".mp3": "audio/mpeg", ".m4a": "audio/mp4"}


def is_hls(text):
	return "#EXT-X-" in text


def fetch(url, limit, user_agent):
	req = Request(url, headers={"User-Agent": user_agent})
	try:
		r = urlopen(req, timeout=TIMEOUT)
	except Exception as e:
		if "CERTIFICATE" not in str(e).upper():
			raise
		# boxes with an old CA bundle: the stream is public audio
		r = urlopen(req, timeout=TIMEOUT, context=ssl._create_unverified_context())
	try:
		return r.read(limit)
	finally:
		r.close()


class TsAudio(object):
	"""The audio elementary stream of MPEG-TS segments."""

	def __init__(self):
		self.pmt_pid = None
		self.audio_pid = None
		self.kind = ""

	@staticmethod
	def _section(payload, start):
		return payload[1 + payload[0]:] if start and payload else payload

	def feed(self, data):
		out = bytearray()
		for i in range(0, len(data) - 187, 188):
			packet = bytearray(data[i:i + 188])
			if packet[0] != 0x47:
				continue
			start = bool(packet[1] & 0x40)
			pid = ((packet[1] & 0x1F) << 8) | packet[2]
			control = (packet[3] >> 4) & 3
			offset = 4
			if control & 2:
				offset += 1 + packet[4]
			if not control & 1 or offset >= 188:
				continue
			payload = packet[offset:]
			if pid == 0:
				section = self._section(payload, start)
				if len(section) >= 12:
					length = ((section[1] & 0xF) << 8) | section[2]
					pos, end = 8, min(len(section), 3 + length - 4)
					while pos + 4 <= end:
						program = (section[pos] << 8) | section[pos + 1]
						if program != 0:
							self.pmt_pid = ((section[pos + 2] & 0x1F) << 8) | section[pos + 3]
							break
						pos += 4
			elif self.pmt_pid is not None and pid == self.pmt_pid:
				section = self._section(payload, start)
				if len(section) >= 16 and self.audio_pid is None:
					length = ((section[1] & 0xF) << 8) | section[2]
					info = ((section[10] & 0xF) << 8) | section[11]
					pos, end = 12 + info, min(len(section), 3 + length - 4)
					while pos + 5 <= end:
						stream_type = section[pos]
						stream_pid = ((section[pos + 1] & 0x1F) << 8) | section[pos + 2]
						es_info = ((section[pos + 3] & 0xF) << 8) | section[pos + 4]
						if stream_type == 0x0F:
							self.audio_pid, self.kind = stream_pid, ".aac"
							break
						if stream_type in (0x03, 0x04):
							self.audio_pid, self.kind = stream_pid, ".mp3"
							break
						pos += 5 + es_info
			elif self.audio_pid is not None and pid == self.audio_pid:
				if start and payload[:3] == b"\x00\x00\x01" and len(payload) >= 9:
					payload = payload[9 + payload[8]:]
				out += payload
		return bytes(out)


def _id3_text(frame):
	enc, body = frame[:1], frame[1:]
	codec = {b"\x00": "latin-1", b"\x01": "utf-16", b"\x02": "utf-16-be", b"\x03": "utf-8"}.get(enc, "latin-1")
	return body.decode(codec, "replace").replace("\x00", " ").strip()


def id3_title(tag):
	"""'Artist - Title' (or the title) of an ID3v2.3/2.4 tag, '' if none."""
	if tag[:3] != b"ID3" or len(tag) < 10:
		return ""
	b = bytearray(tag)
	ver = b[3]
	pos, end = 10, min(len(b), 10 + ((b[6] << 21) | (b[7] << 14) | (b[8] << 7) | b[9]))
	found = {}
	while pos + 10 <= end:
		fid = bytes(b[pos:pos + 4])
		if not fid.strip(b"\x00"):
			break
		if ver >= 4:
			size = (b[pos + 4] << 21) | (b[pos + 5] << 14) | (b[pos + 6] << 7) | b[pos + 7]
		else:
			size = (b[pos + 4] << 24) | (b[pos + 5] << 16) | (b[pos + 6] << 8) | b[pos + 7]
		frame = bytes(b[pos + 10:pos + 10 + size])
		if fid in (b"TIT2", b"TPE1"):
			found[fid] = _id3_text(frame)
		pos += 10 + size
	title, artist = found.get(b"TIT2", ""), found.get(b"TPE1", "")
	return "%s - %s" % (artist, title) if artist and title else title


def strip_id3(data):
	"""(audio without the leading ID3 tags, the song title found in them)."""
	title = ""
	while data[:3] == b"ID3" and len(data) >= 10:
		b = bytearray(data[6:10])
		size = (b[0] << 21) | (b[1] << 14) | (b[2] << 7) | b[3]
		title = id3_title(data[:10 + size]) or title
		data = data[10 + size:]
	return data, title


def segment_audio(data, ts, fragmented):
	"""(audio bytes, extension if known, song title or '') of one segment."""
	if fragmented:
		return data, ".m4a", ""
	if data[:1] == b"\x47":
		return ts.feed(data), ts.kind, ""
	data, title = strip_id3(data)
	b = bytearray(data[:2])
	if len(b) >= 2 and b[0] == 0xFF:
		if (b[1] & 0xF6) == 0xF0:
			return data, ".aac", title
		if (b[1] & 0xE0) == 0xE0:
			return data, ".mp3", title
	return data, "", title


def _attributes(line):
	out = {}
	for m in re.finditer(r'([A-Z0-9-]+)=("[^"]*"|[^,]*)', line.split(":", 1)[-1]):
		out[m.group(1)] = m.group(2).strip('"')
	return out


def pick_media(text, base):
	"""For a master playlist: the media playlist to follow (the best audio-only one)."""
	lines = [l.strip() for l in text.splitlines()]
	variants, audio = [], ""
	for i, line in enumerate(lines):
		if line.startswith("#EXT-X-STREAM-INF"):
			a = _attributes(line)
			uri = next((c for c in lines[i + 1:] if c and not c.startswith("#")), "")
			if uri:
				try:
					bw = int(a.get("BANDWIDTH", "0"))
				except ValueError:
					bw = 0
				codecs = a.get("CODECS", "")
				video = "RESOLUTION" in a or any(c in codecs for c in ("avc1", "hvc1", "hev1"))
				variants.append((video, bw, urljoin(base, uri)))
		elif line.startswith("#EXT-X-MEDIA") and not audio:
			a = _attributes(line)
			if a.get("TYPE") == "AUDIO" and a.get("URI"):
				audio = urljoin(base, a["URI"])
	if not variants:
		return base
	only = [v for v in variants if not v[0]]
	if only:
		return max(only, key=lambda v: v[1])[2]
	if audio:
		return audio
	return min(variants, key=lambda v: v[1])[2]


def parse_media(text, base):
	seq, target, endlist, encrypted, init = 0, 6.0, False, False, ""
	segments, pending = [], False
	for raw in text.splitlines():
		line = raw.strip()
		if not line:
			continue
		if line.startswith("#EXT-X-MEDIA-SEQUENCE:"):
			try:
				seq = int(line.split(":", 1)[1])
			except ValueError:
				seq = 0
		elif line.startswith("#EXT-X-TARGETDURATION:"):
			try:
				target = float(line.split(":", 1)[1])
			except ValueError:
				pass
		elif line.startswith("#EXT-X-ENDLIST"):
			endlist = True
		elif line.startswith("#EXT-X-KEY") and "METHOD=NONE" not in line:
			encrypted = True
		elif line.startswith("#EXT-X-MAP"):
			m = re.search(r'URI="([^"]+)"', line)
			if m:
				init = urljoin(base, m.group(1))
		elif line.startswith("#EXTINF"):
			pending = True
		elif not line.startswith("#") and pending:
			segments.append((seq + len(segments), urljoin(base, line)))
			pending = False
	return {"target": target, "endlist": endlist, "encrypted": encrypted, "init": init, "segments": segments}


def follow(url, text, stop, write, user_agent, on_title=None):
	"""Follows the playlist until stop (threading.Event) is set, the playlist ends or the stream is
	lost. write(chunk, extension) gets the audio of each segment. Raises IOError on errors."""
	media = url
	if "#EXT-X-STREAM-INF" in text:
		media = pick_media(text, url)
		text = fetch(media, 1024 * 1024, user_agent).decode("utf-8", "replace")
	ext, ts, last, first, failures = "", TsAudio(), None, True, 0
	while not stop.is_set():
		p = parse_media(text, media)
		if p["encrypted"]:
			raise IOError("encrypted HLS stream")
		segs = p["segments"]
		if first:
			if p["init"]:
				ext = ".m4a"
				write(fetch(p["init"], 4 * 1024 * 1024, user_agent), ext)
			segs = segs[-2:]   # start near the live edge
		else:
			if segs and last is not None and segs[-1][0] < last:
				last = segs[0][0] - 1   # the server restarted its numbering
			segs = [s for s in segs if last is None or s[0] > last]
		for n, seg in segs:
			if stop.is_set():
				break
			data = None
			for _ in range(2):
				try:
					data = fetch(seg, 32 * 1024 * 1024, user_agent)
					break
				except Exception:
					stop.wait(1.0)
			last = n
			if data is None:
				failures += 1
				continue
			failures = 0
			chunk, kind, title = segment_audio(data, ts, bool(p["init"]))
			ext = ext or kind
			if title and on_title:
				on_title(title)
			if chunk:
				write(chunk, ext)
		first = False
		if p["endlist"]:
			return
		if failures > MAX_FAILURES:
			raise IOError("HLS segments cannot be loaded")
		if stop.wait(max(1.0, min(p["target"], 10.0) / 2)):
			break
		try:
			text = fetch(media, 1024 * 1024, user_agent).decode("utf-8", "replace")
		except Exception:
			failures += 1
			if failures > MAX_FAILURES:
				raise IOError("HLS playlist lost")
			stop.wait(2.0)
