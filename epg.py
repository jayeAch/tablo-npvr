#!/usr/bin/env python3
# epg.py - builds epg.xml (XMLTV) from the Tablo's local guide data
#
# Usage:
#   python3 epg.py            # writes epg.xml
#   python3 epg.py --debug    # also writes epg_sample.json (raw guide samples, for troubleshooting)
#
# Channel ids are the call signs used as tvg-id in playlist.m3u.
# Requires tablo_config.json (create it with: python3 tablo_setup.py)

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from tablo_common import HERE, Tablo, load_config

BATCH = 50


def parse_dt(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone(timezone.utc)


def xmltv_time(dt):
    return dt.strftime('%Y%m%d%H%M%S +0000')


def batch(tablo, paths):
    """POST /batch in chunks of 50; returns {path: object}."""
    out = {}
    for i in range(0, len(paths), BATCH):
        chunk = paths[i:i + BATCH]
        body = json.dumps(chunk, separators=(',', ':')).encode()
        data = tablo.call('POST', '/batch', body, timeout=60)
        if isinstance(data, dict):
            out.update(data)
        elif isinstance(data, list):
            out.update(zip(chunk, data))
        print('\r{}/{}'.format(min(i + BATCH, len(paths)), len(paths)), end='', file=sys.stderr)
    print(file=sys.stderr)
    return out


def load_channels(tablo):
    paths = tablo.call('GET', '/guide/channels')
    by_num, by_id = {}, {}
    for path, info in batch(tablo, paths).items():
        c = info.get('channel', info)
        by_num[(c['major'], c['minor'])] = c
        for k in (path, info.get('object_id'), str(info.get('object_id'))):
            by_id[k] = c
    return by_num, by_id


def resolve_channel(ad, by_num, by_id):
    ch = ad.get('channel')
    if not isinstance(ch, dict):
        return by_id.get(ch) if ch else None
    c = ch.get('channel', ch)
    c = by_num.get((c.get('major'), c.get('minor')))
    return c or by_id.get(ch.get('object_id')) or by_id.get(ch.get('path'))


def details(a):
    """Best-effort (subtitle, description, episode-num) across episode/movie/sport airings."""
    title = a.get('airing_details', {}).get('show_title') or ''
    sub = desc = num = ''
    for sec in ('episode', 'movie', 'movie_airing', 'event', 'sport'):
        d = a.get(sec)
        if not isinstance(d, dict):
            continue
        t = d.get('title') or ''
        sub = sub or (t if t != title else '')
        desc = desc or d.get('description') or d.get('plot') or ''
        season = d.get('season_number')
        ep = d.get('number') or d.get('episode_number')
        if season is not None and ep is not None and not num:
            try:
                num = 'S{:02d}E{:02d}'.format(int(season), int(ep))
            except (TypeError, ValueError):
                pass
    return sub, desc, num


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--debug', action='store_true', help='write epg_sample.json with raw samples')
    args = ap.parse_args()

    cfg = load_config()
    tablo = Tablo.from_config(cfg)

    try:
        st = tablo.call('GET', '/server/guide/status')
        print('Guide status: last update {}, runs to {}'.format(st.get('last_update'), st.get('limit')))
    except Exception as e:
        print('Guide status unavailable:', e)

    try:
        by_num, by_id = load_channels(tablo)
        paths = tablo.call('GET', '/guide/airings')
    except Exception as e:
        sys.exit('Could not read guide from Tablo: {}'.format(e))
    if not paths:
        sys.exit('The Tablo returned no guide airings. A Tablo guide subscription is likely required, '
                 'or the guide has not downloaded yet.')
    print('{} airings, {} channels'.format(len(paths), len(by_num)))

    airings = batch(tablo, paths)
    if args.debug:
        sample = {'channel': next(iter(by_num.values())), 'airings': list(airings.items())[:3]}
        (HERE / 'epg_sample.json').write_text(json.dumps(sample, indent=2))
        print('Wrote epg_sample.json')

    tv = ET.Element('tv', {'generator-info-name': 'tablo_npvr'})
    for (major, minor), c in sorted(by_num.items()):
        ce = ET.SubElement(tv, 'channel', id=c['call_sign'])
        ET.SubElement(ce, 'display-name').text = c['call_sign']
        ET.SubElement(ce, 'display-name').text = '{}.{}'.format(major, minor)

    seen, count, skipped = set(), 0, 0
    items = []
    for a in airings.values():
        ad = a.get('airing_details') if isinstance(a, dict) else None
        c = resolve_channel(ad, by_num, by_id) if ad else None
        if not ad or not c or not ad.get('datetime') or not ad.get('duration'):
            skipped += 1
            continue
        start = parse_dt(ad['datetime'])
        items.append((c['call_sign'], start, ad['duration'], a))
    for call, start, dur, a in sorted(items, key=lambda x: (x[0], x[1])):
        if (call, start) in seen:
            continue
        seen.add((call, start))
        stop = datetime.fromtimestamp(start.timestamp() + dur, timezone.utc)
        p = ET.SubElement(tv, 'programme', start=xmltv_time(start), stop=xmltv_time(stop), channel=call)
        ET.SubElement(p, 'title', lang='en').text = a['airing_details'].get('show_title') or 'Unknown'
        sub, desc, num = details(a)
        if sub:
            ET.SubElement(p, 'sub-title', lang='en').text = sub
        if desc:
            ET.SubElement(p, 'desc', lang='en').text = desc
        if num:
            ET.SubElement(p, 'episode-num', system='onscreen').text = num
        count += 1

    if hasattr(ET, 'indent'):
        ET.indent(tv)
    out = HERE / 'epg.xml'
    ET.ElementTree(tv).write(out, encoding='utf-8', xml_declaration=True)
    print('{} written ({} programmes, {} skipped)'.format(out.name, count, skipped))
    if skipped and not count:
        print('Nothing matched. Run: python3 epg.py --debug  and send me epg_sample.json')


if __name__ == '__main__':
    main()
