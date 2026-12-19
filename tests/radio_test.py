#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 E2TVPlayer contributors
# Tests of the box's radio module (radio.py) without the internet: RadioBrowser is replaced by
# FakeRadioBrowser below, and a local SHOUTcast-style server ("ICY 200 OK", metadata every N bytes)
# stands in for a station.
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "enigma2", "src"))
from E2TVPlayer import radio, shots  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def station(i, cc="FI", **kw):
    s = {"stationuuid": "uuid-%d" % i, "name": "Station %d" % i, "url": "http://x/%d" % i, "url_resolved": "http://x/%d.mp3" % i,
         "favicon": "http://x/%d.png" % i if i % 2 else "", "country": "Finland", "countrycode": cc, "language": "finnish",
         "tags": "pop,rock,  news,talk,jazz", "codec": "MP3", "bitrate": 128, "hls": 0, "homepage": "http://x"}
    s.update(kw)
    return s


class FakeRadioBrowser(object):
    def __init__(self):
        self.calls = []
        self.down = set()

    def __call__(self, url):
        self.calls.append(url)
        host = url.split("/")[2]
        if host in self.down:
            raise IOError("mirror down")
        if "/json/countries" in url:
            return [{"name": "Finland", "iso_3166_1": "FI", "stationcount": 400}, {"name": "Sweden", "iso_3166_1": "SE", "stationcount": 300},
                    {"name": "Nowhere", "iso_3166_1": "XX", "stationcount": 0}]
        if "/json/languages" in url:
            return [{"name": "finnish", "stationcount": 500}, {"name": "swedish", "stationcount": 300}, {"name": "typo", "stationcount": 1}]
        if "/json/stations/search" in url and "countrycode=SE" in url:
            return [station(10, "SE", name="Svensk", tags=""), station(11, "SE", url_resolved="", url="http://y/hls.m3u8")]
        if "/json/stations/search" in url:
            return [station(1), station(2), station(3, url_resolved="", url="")]
        if "/json/stations/byuuid" in url:
            return [station(7)]
        if "/json/url/" in url:
            return {"ok": True}
        return []


def icy_server(port_box, titles, metaint=1000, plain=False, playlist_to=None):
    """One-connection SHOUTcast server: audio bytes 'A', metadata blocks with the titles."""
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(5)
    port_box.append(srv.getsockname()[1])

    def serve():
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            req = b""
            while b"\r\n\r\n" not in req:
                req += c.recv(4096)
            if playlist_to:
                body = ("[playlist]\nFile1=%s\nTitle1=x\n" % playlist_to).encode()
                c.sendall(b"HTTP/1.0 200 OK\r\nContent-Type: audio/x-scpls\r\n\r\n" + body)
                c.close()
                continue
            if plain:
                c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: audio/aacp\r\n\r\n" + b"B" * 5000)
                c.close()
                continue
            asked = b"icy-metadata: 1" in req.lower()
            c.sendall(b"ICY 200 OK\r\nicy-name: Test FM\r\nContent-Type: audio/mpeg\r\n" +
                      (b"icy-metaint: %d\r\n" % metaint if asked else b"") + b"\r\n")
            try:
                for t in titles:
                    c.sendall(b"A" * metaint)
                    if asked:
                        m = ("StreamTitle='%s';" % t).encode("utf-8") if t is not None else b""
                        n = (len(m) + 15) // 16
                        c.sendall(bytes([n]) + m.ljust(n * 16, b"\x00"))
                c.sendall(b"A" * 10)
            except OSError:
                pass
            c.close()
    t = threading.Thread(target=serve)
    t.daemon = True
    t.start()
    return srv


def relay(url, uuid="uuid-1"):
    got = {"ctype": None, "data": b"", "err": "not finished"}
    r = radio.Relay(uuid, url, lambda ct: got.__setitem__("ctype", ct), lambda d: got.__setitem__("data", got["data"] + d),
                    lambda e: got.__setitem__("err", e))
    r.run()
    return got


def main():
    tmp = tempfile.mkdtemp()
    shots.data_dir = lambda sub: (os.makedirs(os.path.join(tmp, sub), exist_ok=True) or os.path.join(tmp, sub))
    fake = FakeRadioBrowser()
    radio.fetch_json = fake
    radio._servers[:] = ["https://m1.api.radio-browser.info", "https://m2.api.radio-browser.info"]
    try:
        # lists
        st = radio.stations("country", "fi")
        check([s["name"] for s in st] == ["Station 1", "Station 2"], "stations of a country, broken ones (no URL) left out")
        check("countrycode=FI" in fake.calls[0] and "hidebroken=true" in fake.calls[0] and "order=clickcount" in fake.calls[0]
              and "limit=300" in fake.calls[0], "query: by country, working stations, most played first: " + fake.calls[0])
        s1 = st[0]
        check(s1["url"] == "http://x/1.mp3" and s1["logo"] and s1["tags"] == ["pop", "rock", "news", "talk"] and s1["codec"] == "MP3"
              and not s1["hls"] and not st[1]["logo"], "station fields: %s" % s1)
        n = len(fake.calls)
        radio.stations("country", "FI")
        check(len(fake.calls) == n, "the list comes from the cache the second time")
        fake.down.add("m1.api.radio-browser.info")
        se = radio.stations("country", "SE")
        check([s["name"] for s in se] == ["Svensk", "Station 11"] and se[1]["hls"] and se[0]["tags"] == [],
              "a mirror that does not answer: the next one; HLS recognised")
        check(radio._servers[0] == "https://m2.api.radio-browser.info", "the mirror that answered goes first")
        check([c["code"] for c in radio.countries()] == ["FI", "SE"], "countries with stations, by name")
        check([c["name"] for c in radio.languages()] == ["Finnish", "Swedish"], "languages with at least 5 stations")
        try:
            radio.stations("planet", "x")
            check(False, "unknown list refused")
        except ValueError:
            check(True, "unknown list refused")

        # region, favourites, recent (kept in radio.json)
        h = radio.home("sv")
        check(h["region"]["code"] == "SE" and h["region"]["name"] == "Sweden" and h["favs"] == [] and h["recent"] == [],
              "home: the first region by the app language (sv -> Sweden): %s" % h["region"])
        radio.set_region("language", "finnish", "Finnish")
        check(radio.home("en")["region"] == {"kind": "language", "code": "finnish", "name": "Finnish"}, "the region chosen last")
        radio.set_fav("uuid-2", True)
        radio.set_fav("uuid-1", True)
        check([s["uuid"] for s in radio.home("fi")["favs"]] == ["uuid-2", "uuid-1"], "favourites in the order added")
        check([s["fav"] for s in radio.mark(st)] == [True, True], "lists mark the favourites")
        radio.set_fav("uuid-2", False)
        check([s["uuid"] for s in radio.state()["favs"]] == ["uuid-1"], "favourite removed")
        p = radio.played("uuid-2")
        radio.played("uuid-1")
        radio.played("uuid-2")
        check(p["name"] == "Station 2" and [s["uuid"] for s in radio.home("fi")["recent"]] == ["uuid-2", "uuid-1"],
              "recent: the station played last first, no duplicates")
        time.sleep(0.2)
        check(any("/json/url/uuid-2" in c for c in fake.calls), "the play is counted at RadioBrowser")
        s7 = radio.played("uuid-7")
        check(s7["name"] == "Station 7" and any("byuuid" in c for c in fake.calls), "unknown station: looked up by its uuid")
        radio._state = None   # read again from the file
        check([s["uuid"] for s in radio.state()["recent"]][:2] == ["uuid-7", "uuid-2"] and radio.is_fav("uuid-1"),
              "favourites and recent are kept in radio.json")
        radio._stations.clear()
        check(radio.station("uuid-1")["name"] == "Station 1", "a favourite is known without RadioBrowser")

        # ICY titles
        check(radio.parse_icy(b"StreamTitle='Artist - Song';StreamUrl='';") == "Artist - Song", "ICY StreamTitle")
        check(radio.parse_icy("StreamTitle='Säveltäjä – Laulu';".encode("cp1252", "replace").replace(b"?", b"-")) is not None,
              "ICY title in Windows-1252")
        check(radio.parse_icy(b"nothing") is None, "no StreamTitle")

        # relay against a SHOUTcast-style server
        port = []
        srv = icy_server(port, ["First - Song", "", "Second - Song"])
        got = relay("http://127.0.0.1:%d/stream" % port[0])
        check(got["err"] is None and got["ctype"] == "audio/mpeg", "relay: ICY 200 OK accepted, content type")
        check(got["data"] == b"A" * 3010, "relay: audio without the metadata (%d bytes)" % len(got["data"]))
        check(radio.now("uuid-1")["title"] == "Second - Song", "relay: the song title of the stream: %s" % radio.now("uuid-1"))
        srv.close()
        port2 = []
        srv2 = icy_server(port2, [], plain=True)
        port3 = []
        srv3 = icy_server(port3, [], playlist_to="http://127.0.0.1:%d/live" % port2[0])
        got = relay("http://127.0.0.1:%d/listen.pls" % port3[0], "uuid-2")
        check(got["err"] is None and got["data"] == b"B" * 5000 and got["ctype"] == "audio/aacp",
              "relay: a .pls playlist is followed to the stream; no metadata: copied as is")
        srv2.close()
        srv3.close()
        got = relay("http://127.0.0.1:1/none")
        check(got["err"] and got["ctype"] is None, "relay: a station that does not answer is an error: %s" % got["err"])
    finally:
        shutil.rmtree(tmp)
    print("all ok" if not FAILS else "%d failed" % len(FAILS))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
