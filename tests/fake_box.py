#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 E2TVPlayer contributors
# A simulated Enigma2 box for the CI test: the OpenWebif API (port 80), a recording with
# Range support (/file), music from tests/media, a live stream (port 8001) and internet radio
# (RadioBrowser answers built in, stations on port 8002). Standard library only.
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
TS = os.path.join(HERE, "test.ts")
# music: the box's own music.py over the small library in tests/media
sys.path.insert(0, os.path.join(HERE, "..", "enigma2", "src"))
from E2TVPlayer import music  # noqa: E402
music.ROOT = os.path.join(HERE, "media")

# radio: the box's own radio.py; RadioBrowser answers from FAKE_STATIONS, the stations stream from
# port 8002 (an ICY stream with song titles and a plain one), as the emulator sees them (10.0.2.2)
from E2TVPlayer import radio  # noqa: E402
RADIO_HOST = os.environ.get("FAKE_RADIO_HOST", "10.0.2.2")
ALBUM = os.path.join(HERE, "media", "hdd", "music", "Test Artist", "Test Album")
FAKE_STATIONS = [
    {"stationuuid": "r-test", "name": "Test Radio FM", "url_resolved": "http://%s:8002/icy" % RADIO_HOST, "favicon": "LOGO",
     "country": "Finland", "countrycode": "FI", "language": "finnish", "tags": "pop,rock", "codec": "MP3", "bitrate": 32, "hls": 0},
    {"stationuuid": "r-plain", "name": "Plain Radio", "url_resolved": "http://%s:8002/plain" % RADIO_HOST, "favicon": "",
     "country": "Finland", "countrycode": "FI", "language": "finnish", "tags": "talk", "codec": "MP3", "bitrate": 32, "hls": 0},
]


def fake_radio_browser(url):
    if "/json/countries" in url:
        return [{"name": "Finland", "iso_3166_1": "FI", "stationcount": 2}, {"name": "Sweden", "iso_3166_1": "SE", "stationcount": 1}]
    if "/json/languages" in url:
        return [{"name": "finnish", "stationcount": 20}]
    if "/json/url/" in url:
        return {"ok": True}
    return [dict(st, favicon=st["favicon"].replace("LOGO", "http://127.0.0.1:%d/radio-logo.jpg" % PORT[0])) for st in FAKE_STATIONS]


radio.fetch_json = fake_radio_browser
radio._servers[:] = ["https://fake.api.radio-browser.info"]
PORT = [80]
REC = "/media/hdd/movie/20261103 2000 - Test Channel HD - Test recording.ts"
SREF1 = "1:0:19:1:4:2D:FFFF0000:0:0:0:"
SREF2 = "1:0:19:2:4:2D:FFFF0000:0:0:0:"
NOW = int(time.time())
LOG = []

API = {
    "/e2tvplayer/info": {"app": "E2TVPlayer", "version": "ci", "apk": True, "apkVersion": "9.9.9", "id": "fake-box"},   # offers an update
    "/api/deviceinfo": {"brand": "Vu+", "model": "Uno 4K SE", "boxtype": "vuuno4kse"},
    "/api/statusinfo": {"currservice_station": "Test Channel HD", "currservice_name": "Evening News", "isRecording": "true", "inStandby": "false"},
    "/api/movielist": {"directory": "/media/hdd/movie/", "bookmarks": ["Series"], "movies": [
        {"filename": REC, "eventname": "Test recording", "servicename": "Test Channel HD", "recordingtime": NOW - 3600,
         "length": "0:30", "filesize": os.path.getsize(TS), "filesize_readable": "2,3 MB",
         "description": "Short description.", "descriptionExtended": "A longer description of the test recording.actor: Rose Nieminenactor: Mikko Heino",
         "serviceref": "1:0:0:0:0:0:0:0:0:0:" + REC},
        {"filename": "/media/hdd/movie/old.ts", "eventname": "Old recording", "servicename": "Channel 2", "recordingtime": NOW - 90000,
         "length": "1:05:00", "filesize": 2000000000, "serviceref": "1:0:0:0:0:0:0:0:0:0:/media/hdd/movie/old.ts"}]},
    "/api/getservices": {"services": [{"servicereference": '1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.fav.tv" ORDER BY bouquet', "servicename": "Favourites"}]},
    "/api/epgnow": {"events": [{"sref": SREF1, "title": "Evening News", "begin_timestamp": NOW - 600, "duration_sec": 1800, "shortdesc": "Daily news."}]},
    "/api/epgservicenow": {"events": [{"sref": SREF1, "title": "Evening News", "begin_timestamp": NOW - 600, "duration_sec": 1800, "shortdesc": "Daily news.", "longdesc": "News and weather."}]},
    "/api/epgservicenext": {"events": [{"sref": SREF1, "title": "Weather", "begin_timestamp": NOW + 1200, "duration_sec": 300}]},
}
SERVICES = {"services": [{"servicereference": SREF1, "servicename": "Test Channel HD"},
                         {"servicereference": "1:64:1:0:0:0:0:0:0:0:", "servicename": "--- marker ---"},
                         {"servicereference": SREF2, "servicename": "Second channel"}]}



TIMERS = []


def fake_epg(ref):
    """a programme guide: a few programmes per channel from half an hour ago on"""
    k = 1 if ref == SREF1 else 2
    names = ["Evening News", "Weather", "Documentary", "Film: The Long Night", "Late News"] if k == 1 \
        else ["Football", "Studio", "Ice Hockey", "Sports News", "Night Music"]
    ev, t = [], NOW - 1800 + 300 * k
    for i in range(12):
        d = (1800, 600, 3000, 5400, 1200)[i % 5]
        ev.append({"id": k * 100 + i, "sref": ref, "title": names[i % 5], "begin_timestamp": t, "duration_sec": d,
            "shortdesc": "", "longdesc": "Programme %d of the test guide." % (i + 1)})
        t += d
    return ev


class Api(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        LOG.append("%s %s" % (self.address_string(), fmt % args))
        sys.stderr.write("[box] %s\n" % (fmt % args))

    def send_image(self, mime, data):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def radio(self, what, q):
        """The same answers as web.py's render_radio (without the relay)."""
        uuid = q.get("uuid", "")
        try:
            if what == "logo":
                c = radio.logo(uuid)
                if c:
                    return self.send_image(c[0], c[1])
                self.send_response(404)
                self.end_headers()
                return
            if what == "fav":
                return self.send_json({"uuid": uuid, "fav": radio.set_fav(uuid, q.get("on", "1") == "1")})
            if what == "play":
                st = radio.played(uuid)
                return self.send_json({"station": st, "fav": radio.is_fav(uuid), "url": st["url"],
                                       "relay": "/e2tvplayer/radio/stream?uuid=%s&f=.mp3" % uuid})
            if what == "now":
                return self.send_json(radio.now(uuid))
            if q.get("list") == "countries":
                return self.send_json({"items": radio.countries()})
            if q.get("list") == "languages":
                return self.send_json({"items": radio.languages()})
            if q.get("by"):
                if q.get("remember") == "1":
                    radio.set_region(q["by"], q.get("value", ""), q.get("name", ""))
                return self.send_json({"stations": radio.mark(radio.stations(q["by"], q.get("value", "")))})
            return self.send_json(radio.home(q.get("lang", "fi")))
        except (IOError, KeyError, ValueError) as e:
            return self.send_json({"error": str(e)})

    def send_json(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/file":
            return self.send_file(TS)
        if u.path == "/e2tvplayer/music/file":
            f = music.safe_path(q.get("path", ""))
            if f and music.is_audio(f):
                return self.send_file(f)
        if u.path == "/radio-logo.jpg":
            return self.send_image("image/jpeg", open(os.path.join(ALBUM, "cover.jpg"), "rb").read())
        if u.path.startswith("/e2tvplayer/radio"):
            return self.radio(u.path[len("/e2tvplayer/radio"):].strip("/"), q)
        if u.path == "/e2tvplayer/music":
            return self.send_json(music.listing(q.get("path", "")))
        if u.path == "/e2tvplayer/music/lyrics":
            return self.send_json(music.lyrics(q.get("path", "")))
        if u.path == "/e2tvplayer/music/cover":
            c = music.cover(q.get("path", ""))
            if c:
                self.send_response(200)
                self.send_header("Content-Type", c[0])
                self.send_header("Content-Length", str(len(c[1])))
                self.end_headers()
                self.wfile.write(c[1])
                return
        if u.path == "/api/timerlist":
            return self.send_json({"result": True, "timers": TIMERS})
        if u.path == "/api/timeraddbyeventid":
            ev = [e for e in fake_epg(q.get("sRef", "")) if str(e["id"]) == q.get("eventid")]
            if not ev:
                return self.send_json({"result": False, "message": "No event found"})
            e = ev[0]
            TIMERS.append({"serviceref": q["sRef"], "begin": e["begin_timestamp"] - 120,
                "end": e["begin_timestamp"] + e["duration_sec"] + 300, "eit": e["id"], "name": e["title"]})
            return self.send_json({"result": True, "message": "Timer '%s' added" % e["title"]})
        if u.path == "/api/timerdelete":
            TIMERS[:] = [t for t in TIMERS if str(t["begin"]) != q.get("begin")]
            return self.send_json({"result": True, "message": "Timer deleted"})
        if u.path == "/api/epgservice":
            return self.send_json({"events": fake_epg(q.get("sRef", ""))})
        if u.path == "/api/getservices" and q.get("sRef"):
            return self.send_json(SERVICES)
        if u.path == "/api/movielist" and q.get("dirname", "").rstrip("/").endswith("Series"):
            return self.send_json({"directory": "/media/hdd/movie/Series/", "bookmarks": [], "movies": []})
        if u.path in API:
            return self.send_json(API[u.path])
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        if u.path != "/e2tvplayer/screenshot":
            self.send_response(404); self.send_header("Content-Length", "0"); self.end_headers(); return
        out = os.environ.get("SHOTS", os.path.join(HERE, "..", "shots"))
        os.makedirs(out, exist_ok=True)
        name = "screenshot_%d" % int(time.time())
        with open(os.path.join(out, name + ".png"), "wb") as f:
            f.write(body)
        with open(os.path.join(out, name + ".txt"), "w") as f:
            f.write(self.path + "\n" + self.headers.get("Content-Type", "") + "\n")
        self.send_json({"name": name, "ui": name + ".png", "ffmpeg": False})

    def send_file(self, path):
        size = os.path.getsize(path)
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].partition("-")
            start = int(a or 0)
            end = int(b) if b else size - 1
            self.send_response(206)
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        else:
            self.send_response(200)
        self.send_header("Content-Type", music.AUDIO.get(os.path.splitext(path)[1].lower(), "video/mp2t"))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    chunk = f.read(min(65536, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass


def mp3_audio(path):
    """The audio frames of an MP3, without its ID3v2 tag (a stream that loops a file repeats only audio)."""
    b = open(path, "rb").read()
    if b[:3] == b"ID3":
        n = (b[6] << 21) | (b[7] << 14) | (b[8] << 7) | b[9]
        b = b[10 + n:]
    return b


class RadioStream(BaseHTTPRequestHandler):
    """Internet radio: /icy sends song titles (ICY metadata) when asked, /plain does not. Real time."""
    protocol_version = "HTTP/1.0"
    METAINT = 8192

    def log_message(self, fmt, *args):
        sys.stderr.write("[8002] %s\n" % (fmt % args))

    def do_GET(self):
        icy = self.path.startswith("/icy") and self.headers.get("Icy-MetaData") == "1"
        songs = [("Test Artist - First song", mp3_audio(os.path.join(ALBUM, "01 First song.mp3"))),
                 ("Test Artist - Second song", mp3_audio(os.path.join(ALBUM, "02 Second song.mp3")))]
        if not self.path.startswith("/icy"):
            songs = songs[1:]
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("icy-name", "Test Radio FM")
        if icy:
            self.send_header("icy-metaint", str(self.METAINT))
        self.end_headers()
        rate = 32000 / 8.0
        left = self.METAINT
        try:
            while True:
                for title, data in songs:
                    pending_title = title
                    for i in range(0, len(data), 2048):
                        chunk = data[i:i + 2048]
                        while chunk:
                            if not icy:
                                self.wfile.write(chunk)
                                chunk = b""
                                break
                            part, chunk = chunk[:left], chunk[left:]
                            self.wfile.write(part)
                            left -= len(part)
                            if left == 0:
                                m = ("StreamTitle='%s';" % pending_title).encode("utf-8") if pending_title else b""
                                pending_title = None
                                n = (len(m) + 15) // 16
                                self.wfile.write(bytes([n]) + m.ljust(n * 16, b"\x00"))
                                left = self.METAINT
                        time.sleep(2048 / rate)
        except (BrokenPipeError, ConnectionResetError):
            pass


class Stream(BaseHTTPRequestHandler):
    """Like the Enigma2 stream server: HTTP/1.0, no length, bytes in real time."""
    protocol_version = "HTTP/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("[8001] %s\n" % (fmt % args))

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "video/mpeg")
        self.end_headers()
        data = open(TS, "rb").read()
        rate = len(data) / 30.0
        try:
            while True:     # loop so that "live" never ends
                for i in range(0, len(data), 18800):
                    self.wfile.write(data[i:i + 18800])
                    time.sleep(18800 / rate)
        except (BrokenPipeError, ConnectionResetError):
            pass


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 80
    PORT[0] = port
    s1 = ThreadingHTTPServer(("0.0.0.0", port), Api)
    s2 = ThreadingHTTPServer(("0.0.0.0", 8001), Stream)
    s3 = ThreadingHTTPServer(("0.0.0.0", 8002), RadioStream)
    threading.Thread(target=s2.serve_forever, daemon=True).start()
    threading.Thread(target=s3.serve_forever, daemon=True).start()
    print("fake box on :%d, :8001 (live) and :8002 (radio)" % port, flush=True)
    s1.serve_forever()


if __name__ == "__main__":
    main()
