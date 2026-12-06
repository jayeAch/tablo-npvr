#!/usr/bin/env python3
# tablo_setup.py - one-time setup: asks for the Tablo IP, fetches the signing keys
# from the tablo-api package, verifies them against your Tablo, and saves everything
# to tablo_config.json (private, added to .gitignore).
#
# Usage:
#   python3 tablo_setup.py
#   python3 tablo_setup.py --wheel path/to/tablo_api-*.whl   # skip the pip download
#
# Equivalent of doing it by hand:
#   pip download tablo-api --no-deps -d ~/tablo-api
#   cd ~/tablo-api && unzip -o *.whl -d src
#   grep -rniE "key|hmac" src --include=*.py

import argparse
import glob
import json
import os
import re
import socket
import subprocess
import sys
import tarfile
import tempfile
import zipfile

import requests

from tablo_common import CONFIG_FILE, HERE, Tablo

PORTS = (8887, 8885)
KEY_RE = re.compile(r'''["']([A-Za-z0-9]{40})["']''')
HINT_RE = re.compile(r'key|hmac|secret|auth', re.I)
IGNORE_LINES = ('tablo_config.json', 'playlist.m3u', 'epg.xml', 'epg_sample.json', '__pycache__/')


def ask(label, default=None):
    while True:
        val = input('{}{}: '.format(label, ' [{}]'.format(default) if default else '')).strip()
        if val:
            return val
        if default:
            return str(default)


def detect_lan_ip(target):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect((target, 80))      # UDP connect sends nothing; just picks the route
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return None


def download_package(dest):
    base = [sys.executable, '-m', 'pip', 'download', 'tablo-api', '--no-deps', '-d', dest]
    r = None
    for extra in ([], ['--python-version', '3.12', '--only-binary=:all:']):
        r = subprocess.run(base + extra, capture_output=True, text=True)
        if r.returncode == 0:
            break
    else:
        print('pip download failed:\n' + (r.stderr or r.stdout).strip()[-500:])
        return None
    files = glob.glob(os.path.join(dest, '*'))
    return files[0] if files else None


def python_sources(path):
    texts = []
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            texts = [z.read(n).decode('utf-8', 'ignore') for n in z.namelist() if n.endswith('.py')]
    elif tarfile.is_tarfile(path):
        with tarfile.open(path) as t:
            for m in t.getmembers():
                if m.isfile() and m.name.endswith('.py'):
                    texts.append(t.extractfile(m).read().decode('utf-8', 'ignore'))
    return texts


def candidate_keys(path):
    texts = python_sources(path)
    cands = []
    for text in texts:                       # pass 1: 40-char literals on key-ish lines
        for line in text.splitlines():
            if HINT_RE.search(line):
                for k in KEY_RE.findall(line):
                    if k not in cands:
                        cands.append(k)
    if len(cands) < 2:                       # pass 2: any 40-char literal
        for text in texts:
            for k in KEY_RE.findall(text):
                if k not in cands:
                    cands.append(k)
    return cands[:8]


def find_working(ip, cands):
    """Try every (device, hash) ordering on each port; return the first that authenticates."""
    for port in PORTS:
        for dk in cands:
            for hk in cands:
                if dk == hk:
                    continue
                try:
                    Tablo(ip, port, dk, hk).call('GET', '/guide/channels', timeout=8)
                except (RuntimeError, requests.RequestException, ValueError):
                    continue
                return port, dk, hk
    return None


def ensure_gitignore():
    path = HERE / '.gitignore'
    have = path.read_text().splitlines() if path.exists() else []
    add = [l for l in IGNORE_LINES if l not in have]
    if add:
        with open(path, 'a') as f:
            if have and have[-1] != '':
                f.write('\n')
            f.write('\n'.join(add) + '\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--wheel', help='use this tablo-api wheel/sdist instead of downloading it')
    args = ap.parse_args()

    old = {}
    if CONFIG_FILE.exists():
        try:
            old = json.loads(CONFIG_FILE.read_text())
        except ValueError:
            pass

    ip = ask('Tablo IP', old.get('tablo_ip'))
    try:
        requests.get('http://{}:8887/server/info'.format(ip), timeout=6).raise_for_status()
    except requests.RequestException as e:
        sys.exit('Cannot reach the Tablo at {} ({}). Check the IP.'.format(ip, e))

    playlist_ip = ask('IP of this device (used in the stream URLs)',
                      old.get('playlist_ip') or detect_lan_ip(ip))
    port = int(ask('Server port', old.get('port', 8050)))

    found = None
    if old.get('device_key') and old.get('hash_key'):
        found = find_working(ip, [old['device_key'], old['hash_key']])
        if found:
            print('Saved keys still work.')

    if not found:
        with tempfile.TemporaryDirectory() as tmp:
            pkg = args.wheel or download_package(tmp)
            cands = candidate_keys(pkg) if pkg else []
            print('Found {} candidate key strings.'.format(len(cands)))
            found = find_working(ip, cands) if len(cands) >= 2 else None

    if not found:
        print('Could not get working keys automatically. Enter them by hand.')
        dk = input('Device (access) key: ').strip()
        hk = input('Hash (secret) key: ').strip()
        found = find_working(ip, [dk, hk]) if dk and hk else None
        if not found:
            sys.exit('Those keys were rejected by the Tablo. Nothing saved.')

    tablo_port, dk, hk = found
    cfg = {
        'tablo_ip': ip,
        'tablo_port': tablo_port,
        'device_key': dk,
        'hash_key': hk,
        'playlist_ip': playlist_ip,
        'port': port,
    }
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2) + '\n')
    os.chmod(CONFIG_FILE, 0o600)
    ensure_gitignore()
    print('Verified against the Tablo (port {}). Saved {}'.format(tablo_port, CONFIG_FILE.name))
    print('Next: python3 channel_update.py  then  python3 tablo_npvr.py')


if __name__ == '__main__':
    main()
