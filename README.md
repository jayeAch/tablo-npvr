# tablo_npvr
TabloTV M3U generator for use with NextPVR
---
I wrote this for a few reasons...
1. To practice my Python coding.
2. I had just bought a Tablo device and wanted to explore it.
3. I couldn't use the new Tablo with Plex and so I decided to move on to another in-home streaming platform.  I landed on Jellyfin, with NextPVR to drive the Tablo and handle the DVR functionality.

Much of the credit goes to [tmm1](https://github.com/tmm1) and his [tablo-for-channels](https://github.com/tmm1/tablo-for-channels) project.  But I wanted it in Python, not Go, and I didn't want to mess with Docker for such a lightweight use case.  So here we are.  I really made this for me, but if someone finds it helpful then rock on.  I've tested it on NextPVR v6.1.1.221106 and also with Jellyfin 10.8.9 but any platform that accepts M3U tuners should work with little or no modification.

## Setup
Needs the 'requests' module and a Tablo 4th gen (signed API).
>pip install requests

Run the one-time setup. It asks for the Tablo's IP, pulls the signing keys out of the `tablo-api` package, checks them against your Tablo, and saves everything to `tablo_config.json`. That file is listed in `.gitignore`, so it is never committed or pushed.
>python3 tablo_setup.py

If `pip download` fails (for example in Termux), download the wheel elsewhere and run `python3 tablo_setup.py --wheel path/to/tablo_api-*.whl`.

Make sure your channel scan has been performed within the Tablo itself.

## Running
- Run `python3 channel_update.py` to pull the channel list from the Tablo and write `playlist.m3u`.
- Run `python3 tablo_npvr.py` to start the server (port 8050 by default). Run it at boot with whatever your OS supports.
- Run `python3 epg.py` to build `epg.xml` (XMLTV guide) from the Tablo's own guide data. Channel ids match the `tvg-id` values in the playlist. Re-run it daily (cron or a loop). If it reports no airings, the Tablo has no guide data (it may need a Tablo guide subscription). `python3 epg.py --debug` writes `epg_sample.json` for troubleshooting.
- Point your player or NextPVR at `http://<this device's IP>:8050/playlist.m3u`, and its guide source at `http://<this device's IP>:8050/epg.xml`.

Re-run `tablo_setup.py` any time the Tablo's IP, this device's IP, or the port changes. Existing keys are reused if they still work.

## Running with pm2 (optional)
pm2 keeps the server running, restarts it on crash, and can refresh the guide on a schedule. It needs Node (`pkg install nodejs` in Termux, then `npm install -g pm2`). It adds roughly 50 MB of memory on its own.

Run these from the project folder:

```
pm2 start tablo_npvr.py --interpreter python3 --name tablo
pm2 start epg.py --interpreter python3 --name tablo-epg --no-autorestart --cron-restart "0 4 * * *"
pm2 save
```

The first command runs the server. The second runs `epg.py` now and again every day at 4 AM. Playlist changes are not automatic, so run `python3 channel_update.py` after a channel rescan.

Useful commands: `pm2 status`, `pm2 logs tablo`, `pm2 restart tablo`, `pm2 stop tablo`.

Start at boot:
- Linux with systemd: run `pm2 startup`, run the command it prints, then `pm2 save`.
- Termux has no systemd. Install the Termux:Boot app and create `~/.termux/boot/pm2.sh`:

```
#!/data/data/com.termux/files/usr/bin/sh
termux-wake-lock
pm2 resurrect
```

Then `chmod +x ~/.termux/boot/pm2.sh`.
