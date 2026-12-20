# Changelog

User-visible changes, newest first. `NEW:` feature, `UPD:` change, `FIX:` bug in a released version.

## 1.3.6
* NEW: The box plugin updates itself from the GitHub releases: after start-up and once a day it
  checks for a newer version, shows what changed and asks whether to install it (green), skip that
  version (yellow) or ask later. Plugins → E2TVPlayer: green checks now, yellow turns the automatic
  check on or off

## 1.3.4
* UPD: Google TV: the tabs in the order of the yellow key (Guide, Radio, Recordings, Music, Channels)

## 1.3.3
* UPD: The yellow key cycles Guide → Radio → Recordings → Music → Channels → Guide

## 1.3.2
* FIX: Old Samsung TVs: the remote's volume and mute keys change the TV volume while the app is
  open (the app never managed to give them back to the TV, in any earlier version either)

## 1.3.1
* UPD: Radio stations, favourites, countries and languages in alphabetical order (å, ä, ö after z)
* FIX: Old Samsung TVs play HLS radio stations: the box joins the segments into one stream (as
  MediaPlayer3 records them) and reads the song titles from them
* FIX: Old Samsung TVs: the volume and mute keys are given back to the TV again when the app is
  shown and when playback starts

## 1.3.0
* NEW: Internet radio from RadioBrowser: favourites, recently played, the stations of a country or
  language; the playing screen shows the station logo and the song titles. Samsung: yellow after Music;
  Google TV: Radio tab. Favourites and recent are kept on the box for all TVs
* NEW: The box relays radio streams for Samsung TVs (old TVs cannot open today's HTTPS) and reads
  the song titles; Google TV plays HLS stations too
* FIX: The box search shows a box once when it answers at two addresses (wired and Wi-Fi)

## 1.2.0
* NEW: Music: browse the drives and folders under /media and play the music there, a folder at a time,
  with the cover picture, tags and lyrics (LRC timed lyrics follow the song). Samsung: yellow key after
  the guide; Google TV: Music tab. "Start view" can also be Music
* NEW: The box reads MP3 (ID3) and FLAC tags itself; other formats with python3-mutagen when installed

## 1.1.0
* First stable release: the 1.0.1–1.0.4 fixes and changes below, GitHub release v1.1.0

## 1.0.4
* UPD: Back from live TV to the guide lands on the channel watched last (also after zapping)
* UPD: Live TV: a second OK hides the programme info and the bar at the bottom

## 1.0.3
* FIX: Samsung: a short break in the connection no longer turns live subtitles off until a
  restart; the next channel (or opening it again) uses the box relay again
* FIX: Samsung: the guide info (OK) showed "<br/>" in the text; a long text scrolls with ▲▼
* UPD: Samsung: lower key help at the bottom, three lines of programme info fit in the guide

## 1.0.2
* FIX: Samsung: a long label in TOOLS wrapped onto the next row; rows stay on one line and the
  live arrow setting is now called "Live TV ▲▼ CH+/−"

## 1.0.1
* FIX: Samsung: the TOOLS settings in the lists no longer run off the screen; 6 rows are shown
  at a time and the window follows the selection (▲/▼ mark the hidden rows)

## 1.0.0 (1.0 beta)
* First public release (GitHub release v1.0.0-beta with the box .ipk, the APK and the Tizen .wgt)

## 0.1.028
* UPD: CH+/CH− follow the "▲▼ and CH+/− in live TV" setting; ▲ and CH+ go to the next channel by default
* NEW: Setting "Start view"; the programme guide is the first view by default

## 0.1.027
* NEW: Setting "▲▼ in live TV": the up arrow can go to the next channel (default: previous, as in the guide)

## 0.1.026
* NEW: Google TV: offers to update itself when the box has a newer APK (also in Settings)
* NEW: Samsung Orsay: tells when the box has a newer version (update with User App Sync)

## 0.1.025
* NEW: Live TV: change the channel with the number keys (number in the bouquet)
* UPD: The status line shows the box name (brand and model) before the IP address

## 0.1.024
* FIX: Google TV: hard-of-hearing DVB subtitles are recognised (label and automatic choice)
* FIX: Google TV: screenshots of the lists include an open dialog (e.g. Settings)

## 0.1.023
* NEW: Automatic audio and subtitle choice with a 1st and 2nd preference, hard-of-hearing subtitles
  (Samsung: TOOLS in the lists; Google TV: Settings). "As last time" keeps the old behaviour

## 0.1.022
* NEW: Timers from the programme guide (red key, or the details dialog)
* FIX: Live INFO showed no programme when the channel was opened from the guide

## 0.1.021
* NEW: Programme guide (yellow key: Recordings → Channels → Guide; Google TV: Guide tab)
* NEW: AGENTS.md and design notes in docs/

## 0.1.020
* NEW: Old Samsung TVs follow the TV menu language (TV plugin)
* UPD: Language test apps off by default

## 0.1.018 – 0.1.019
* FIX: Old Samsung app disappeared after User App Sync (0.1.016–0.1.017)
* NEW: Language test apps for old Samsung TVs

## 0.1.014 – 0.1.017
* NEW: Start-up and update log on the box (/e2tvplayer/logs)
* NEW: Language diagnostics in the TOOLS menu

## 0.1.015
* UPD: English source code and documentation; Finnish and Swedish translations
* UPD: Box data folders screenshots/ and subtitles/

## 0.1.012 – 0.1.013
* NEW: English user interface, language choice in the TOOLS menu
* NEW: Translations in .po files
* UPD: Darker Tizen theme
* FIX: Screenshot gallery "Processing Failed"
