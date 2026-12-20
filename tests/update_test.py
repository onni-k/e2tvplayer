# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""The box's update module against a local stand-in for GitHub (releases API, raw CHANGELOG,
the .ipk download) and a fake opkg."""
import json
import os
import stat
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "enigma2", "src"))
from E2TVPlayer import update  # noqa: E402

FAILS = []


def check(ok, name):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        FAILS.append(name)


CHANGELOG = u"""# Changelog

User-visible changes.

## 1.4.1
* FIX: A fix in **1.4.1**

## 1.4.0
* NEW: Something [new](https://example.org) with `code`
  on two lines

## 1.3.4
* UPD: Already installed

## 1.3.0
* NEW: Old
"""
IPK = b"!<arch>\n" + b"x" * 1000
FILES = {}


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        body = FILES.get(self.path)
        self.send_response(200 if body is not None else 404)
        self.send_header("Content-Length", str(len(body or b"")))
        self.end_headers()
        self.wfile.write(body or b"")

    def log_message(self, *a):
        pass


srv = HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % srv.server_address[1]
update.LATEST = base + "/latest"
update.CHANGELOG = base + "/raw/%s/%s/CHANGELOG.md"


def release(tag="v1.4.1", pre=False, size=len(IPK), name=None):
    name = name or "enigma2-plugin-extensions-e2tvplayer_%s_all.ipk" % tag[1:]
    FILES["/latest"] = json.dumps({"tag_name": tag, "name": "E2TVPlayer " + tag[1:], "prerelease": pre, "draft": False,
        "html_url": "https://github.com/x/releases/tag/" + tag, "body": "## New in 1.4\n\n- **Radio** news\n",
        "assets": [{"name": "E2TVPlayer.apk", "browser_download_url": base + "/apk", "size": 5},
                   {"name": name, "browser_download_url": base + "/ipk", "size": size}]}).encode()
    FILES["/ipk"] = IPK


check(update.newer("1.3.10", "1.3.9") and update.newer("v1.4.0", "1.3.4") and not update.newer("1.3.4", "1.3.4")
      and not update.newer("1.3", "1.3.0") and update.newer("1.0.0", "0.1.028"), "versions compared as numbers")

release()
FILES["/raw/onni-k/e2tvplayer/v1.4.1/CHANGELOG.md"] = CHANGELOG.encode()
rel, text = update.check("1.3.4")
check(rel and rel["version"] == "1.4.1" and rel["ipk"] == base + "/ipk", "newest release with its .ipk: %s" % (rel and rel["version"]))
check(text == u"1.4.1\n\u2022 FIX: A fix in 1.4.1\n\n1.4.0\n\u2022 NEW: Something new with code\n  on two lines",
      "changelog: only the sections after the installed version, as text: %r" % text)
check(update.check("1.4.1") == (None, ""), "the newest version installed: nothing to offer")

del FILES["/raw/onni-k/e2tvplayer/v1.4.1/CHANGELOG.md"]
rel, text = update.check("1.3.4")
check(text == u"New in 1.4\n\n\u2022 Radio news", "no CHANGELOG at the tag: the release notes: %r" % text)

release(pre=True)
check(update.check("1.3.4") == (None, ""), "a pre-release is not offered")
release(name="something_else.ipk")
check(update.check("1.3.4") == (None, ""), "a release without the box package is not offered")

# install: download + opkg (a fake that records its arguments)
tmp = tempfile.mkdtemp()
log = os.path.join(tmp, "opkg.log")
fake = os.path.join(tmp, "opkg")
with open(fake, "w") as f:
    f.write("#!/bin/sh\necho \"$@\" > %s\ncp \"$2\" %s/got.ipk\necho Upgrading e2tvplayer\nexit ${FAKE_OPKG_EXIT:-0}\n" % (log, tmp))
os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
update.OPKG = fake
release()
rel = update.latest()
ok, out = update.install(rel, tmp)
got = open(os.path.join(tmp, "got.ipk"), "rb").read() if os.path.exists(os.path.join(tmp, "got.ipk")) else b""
check(ok and "Upgrading" in out and open(log).read().startswith("install " + tmp) and got == IPK
      and not os.path.exists(os.path.join(tmp, rel["file"])), "install: downloaded, opkg install, the file removed after")
os.environ["FAKE_OPKG_EXIT"] = "1"
ok, out = update.install(rel, tmp)
check(not ok and "Upgrading" in out, "opkg fails: reported with its output")
del os.environ["FAKE_OPKG_EXIT"]
release(size=len(IPK) + 10)
ok, out = update.install(update.latest(), tmp)
check(not ok and "incomplete" in out, "a short download is not installed: %s" % out)
bad = dict(rel, file="../../evil_all.ipk")
ok, out = update.install(bad, tmp)
check(not ok and "unexpected" in out, "an unexpected package name is not installed")
update.LATEST = "http://127.0.0.1:1/latest"
try:
    update.check("1.3.4")
    check(False, "no network: an error")
except Exception as e:
    check(True, "no network: an error the screen can show (%s)" % e.__class__.__name__)

srv.shutdown()
print("%d failed" % len(FAILS) if FAILS else "all ok")
sys.exit(1 if FAILS else 0)
