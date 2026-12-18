#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 E2TVPlayer contributors
# Tests of the box's music module (music.py): listing, tags, covers, lyrics. Standard library only:
# the MP3 fixtures in tests/media were tagged with mutagen, the other files are built here byte by byte.
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "enigma2", "src"))
from E2TVPlayer import music  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def id3_frame_v23(fid, body):
    return fid.encode() + struct.pack(">I", len(body)) + b"\x00\x00" + body


def syncsafe(n):
    return bytes([(n >> 21) & 0x7F, (n >> 14) & 0x7F, (n >> 7) & 0x7F, n & 0x7F])


def mpeg_frames(n, kbps=128):
    # MPEG-1 layer III, 44.1 kHz, no padding: 417 bytes a frame at 128 kbit/s
    hdr = bytes([0xFF, 0xFB, {128: 0x90, 64: 0x50}[kbps], 0x00])
    size = 144 * kbps * 1000 // 44100
    return (hdr + b"\x00" * (size - 4)) * n


def flac_file(title, track, seconds, picture=None, lyrics=None):
    rate, total = 44100, 44100 * seconds
    si = bytearray(34)
    si[10] = (rate >> 12) & 0xFF
    si[11] = (rate >> 4) & 0xFF
    si[12] = ((rate & 0x0F) << 4) | (1 << 1)
    si[13] = (15 << 4) | ((total >> 32) & 0x0F)
    si[14:18] = struct.pack(">I", total & 0xFFFFFFFF)
    comments = ["TITLE=" + title, "ARTIST=Flac Band", "ALBUM=Flac Album", "TRACKNUMBER=%d" % track]
    if lyrics:
        comments.append("LYRICS=" + lyrics)
    vc = struct.pack("<I", 3) + b"ref" + struct.pack("<I", len(comments))
    for c in comments:
        b = c.encode("utf-8")
        vc += struct.pack("<I", len(b)) + b
    blocks = [(0, bytes(si)), (4, vc)]
    if picture:
        mime = b"image/png"
        pb = struct.pack(">I", 3) + struct.pack(">I", len(mime)) + mime + struct.pack(">I", 0) + struct.pack(">IIII", 1, 1, 24, 0) + \
            struct.pack(">I", len(picture)) + picture
        blocks.append((6, pb))
    out = b"fLaC"
    for i, (t, b) in enumerate(blocks):
        out += bytes([t | (0x80 if i == len(blocks) - 1 else 0)]) + struct.pack(">I", len(b))[1:] + b
    return out + b"\x00" * 100


def main():
    tmp = tempfile.mkdtemp()
    try:
        media = os.path.join(tmp, "media")
        shutil.copytree(os.path.join(HERE, "media"), media)
        music.ROOT = media
        album = os.path.join(media, "hdd", "music", "Test Artist", "Test Album")

        # drives and folders
        r = music.listing("")
        check([d["name"] for d in r["dirs"]] == ["hdd"] and r["parent"] is None, "drives under /media: %s" % r["dirs"])
        r = music.listing(os.path.join(media, "hdd"))
        check(r["parent"] == "" and [d["name"] for d in r["dirs"]] == ["music"], "a drive: parent is the drive list")

        # the MP3 fixtures: ID3v2.4 UTF-8 with a picture and LRC lyrics, ID3v2.3 UTF-16 with a .txt beside it
        r = music.listing(album)
        f1, f2 = r["files"]
        check(f1["title"] == "First song" and f1["artist"] == "Test Artist" and f1["album"] == "Test Album" and f1["track"] == 1,
              "ID3v2.4 tags: %s" % f1)
        check(f1["duration"] == 8 and f1["picture"] and f1["lyrics"], "ID3v2.4: duration from the Xing header, picture and lyrics")
        check(f2["title"] == "Second song" and f2["track"] == 2 and f2["duration"] == 6 and not f2["picture"] and f2["lyrics"],
              "ID3v2.3 UTF-16: %s" % f2)
        check(r["cover"] and r["parent"] == os.path.dirname(album), "folder with a cover picture")
        lyr = music.lyrics(f1["path"])
        check(lyr["type"] == "lrc" and lyr["lines"][0] == [0.5, "Laulun ensimmäinen rivi"] and len(lyr["lines"]) == 3,
              "timed lyrics from the USLT frame: %s" % lyr.get("lines"))
        lyr = music.lyrics(f2["path"])
        check(lyr == {"type": "text", "text": "These are\nplain lyrics\nof the second song", "source": "02 Second song.txt"},
              "plain lyrics from the .txt beside the file")
        mime, data = music.cover(f1["path"])
        check(mime == "image/jpeg" and data[:2] == b"\xff\xd8" and data != open(os.path.join(album, "cover.jpg"), "rb").read(),
              "cover of a file: the embedded picture")
        mime, data = music.cover(f2["path"])
        check(data == open(os.path.join(album, "cover.jpg"), "rb").read(), "cover of a file without a picture: cover.jpg of the folder")
        check(music.cover(album)[1] == data, "cover of a folder: cover.jpg")

        # built here: ID3v2.3 without a Xing header (CBR), ID3v2.2, ID3v1 only, FLAC
        other = os.path.join(media, "usb", "Mixed")
        os.makedirs(other)
        body = id3_frame_v23("TIT2", b"\x00Cbr title") + id3_frame_v23("TPE1", b"\x00Someone") + id3_frame_v23("TRCK", b"\x003")
        with open(os.path.join(other, "b.mp3"), "wb") as f:
            f.write(b"ID3\x03\x00\x00" + syncsafe(len(body)) + body + mpeg_frames(int(44100 / 1152.0 * 10)))
        v22 = b"TT2" + struct.pack(">I", 7)[1:] + b"\x00V22 a1" + b"TP1" + struct.pack(">I", 5)[1:] + b"\x00Band" + \
            b"TRK" + struct.pack(">I", 2)[1:] + b"\x001"
        with open(os.path.join(other, "a.mp3"), "wb") as f:
            f.write(b"ID3\x02\x00\x00" + syncsafe(len(v22)) + v22 + mpeg_frames(40))
        v1 = b"TAG" + b"Old title".ljust(30, b"\x00") + b"Old band".ljust(30, b"\x00") + b"Old album".ljust(30, b"\x00") + \
            b"1999" + b"\x00" * 28 + b"\x00\x02" + b"\x00"
        with open(os.path.join(other, "07 - Name only.mp3"), "wb") as f:
            f.write(mpeg_frames(20, 64) + v1)
        with open(os.path.join(other, "c.flac"), "wb") as f:
            f.write(flac_file("Flac song", 4, 125, picture=b"\x89PNG fake", lyrics="[00:01.00]One\n[00:02.00]Two"))
        with open(os.path.join(other, "notes.txt"), "w") as f:
            f.write("not music")
        with open(os.path.join(other, "d.m4a"), "wb") as f:
            f.write(b"\x00" * 64)
        r = music.listing(other)
        by = dict((f["name"], f) for f in r["files"])
        check(sorted(by) == ["07 - Name only.mp3", "a.mp3", "b.mp3", "c.flac", "d.m4a"], "audio files only: %s" % sorted(by))
        check(by["b.mp3"]["title"] == "Cbr title" and by["b.mp3"]["artist"] == "Someone" and by["b.mp3"]["duration"] == 10,
              "ID3v2.3, CBR length from the bitrate: %s" % by["b.mp3"])
        check(by["a.mp3"]["title"] == "V22 a1" and by["a.mp3"]["artist"] == "Band" and by["a.mp3"]["track"] == 1, "ID3v2.2: %s" % by["a.mp3"])
        check(by["07 - Name only.mp3"]["title"] == "Old title" and by["07 - Name only.mp3"]["album"] == "Old album"
              and by["07 - Name only.mp3"]["track"] == 2, "ID3v1: %s" % by["07 - Name only.mp3"])
        c = by["c.flac"]
        check(c["title"] == "Flac song" and c["artist"] == "Flac Band" and c["track"] == 4 and c["duration"] == 125 and c["picture"] and c["lyrics"],
              "FLAC: Vorbis comments, STREAMINFO length, picture: %s" % c)
        check(by["d.m4a"]["title"] == "d" and by["d.m4a"]["duration"] == 0, "unknown format without mutagen: the file name")
        check(music.cover(c["path"]) == ("image/png", b"\x89PNG fake"), "FLAC picture block")
        check(music.lyrics(c["path"])["lines"] == [[1.0, "One"], [2.0, "Two"]], "FLAC LYRICS comment with time stamps")
        check(music._title_from_name("03 - Song name") == "Song name" and music._title_from_name("2001") == "2001",
              "title from the file name")

        # LRC details
        lines = music.parse_lrc("[ar:x]\n[offset:+500]\n[00:01.50]A\n[00:02.50][01:04.00]B <00:02.90>b\nno time\n")
        check(lines == [[1.0, "A"], [2.0, "B b"], [63.5, "B b"]], "LRC: offset, repeated times, word times: %s" % lines)
        check(music.parse_lrc("just text\nno times") is None, "text without times is not LRC")

        # only /media, no way out
        check(music.safe_path(os.path.join(media, "hdd", "..", "..", "etc")) is None, "'..' is refused")
        check(music.safe_path("/etc/passwd") is None and music.cover("/etc/passwd") is None, "paths outside /media are refused")
        check(music.listing("/etc").get("error"), "listing outside /media: error")
        check(music.lyrics(os.path.join(media, "missing.mp3")) == {"type": "none"}, "missing file: no lyrics")
    finally:
        shutil.rmtree(tmp)
    print("all ok" if not FAILS else "%d failed" % len(FAILS))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
