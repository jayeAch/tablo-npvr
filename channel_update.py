#!/usr/bin/env python3
# channel_update.py - pulls the channel list from the Tablo and writes playlist.m3u
#
# Usage: python3 channel_update.py
# Requires tablo_config.json (create it with: python3 tablo_setup.py)

import sys

from tablo_common import HERE, Tablo, load_config

cfg = load_config()
tablo = Tablo.from_config(cfg)


def update():
    try:
        channels = tablo.call('GET', '/guide/channels')
    except Exception as e:
        print('Could not retrieve channel list from Tablo:', e)
        sys.exit(1)

    out = HERE / 'playlist.m3u'
    count = 0
    with open(out, 'w') as f:
        f.write('#EXTM3U url-tvg="http://{}:{}/epg.xml"\n\n'.format(cfg['playlist_ip'], cfg['port']))
        for ch in channels:
            try:
                info = tablo.call('GET', ch)
            except Exception as e:
                print('skip', ch, e)
                continue
            c = info['channel']
            f.write('#EXTINF:-1 tvg-id="{}" tvg-chno="{}.{}",{}\nhttp://{}:{}/watch/{}\n\n'.format(
                c['call_sign'], c['major'], c['minor'], c['call_sign'],
                cfg['playlist_ip'], cfg['port'], info['object_id']))
            count += 1
    print('{} written ({} channels)'.format(out.name, count))


if __name__ == '__main__':
    update()
