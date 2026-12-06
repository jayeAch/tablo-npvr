#!/usr/bin/env python3
# tablo_common.py - shared config loading and signed Tablo 4th gen API client

import hashlib
import hmac
import json
import sys
from email.utils import formatdate
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
CONFIG_FILE = HERE / 'tablo_config.json'   # private, listed in .gitignore
REQUIRED = ('tablo_ip', 'tablo_port', 'device_key', 'hash_key', 'playlist_ip', 'port')


def load_config():
    try:
        cfg = json.loads(CONFIG_FILE.read_text())
    except FileNotFoundError:
        sys.exit('tablo_config.json not found. Run: python3 tablo_setup.py')
    except ValueError as e:
        sys.exit('tablo_config.json is not valid JSON ({}). Run: python3 tablo_setup.py'.format(e))
    missing = [k for k in REQUIRED if k not in cfg]
    if missing:
        sys.exit('tablo_config.json is missing: {}. Run: python3 tablo_setup.py'.format(', '.join(missing)))
    return cfg


class Tablo:
    def __init__(self, ip, port, device_key, hash_key):
        self.base = 'http://{}:{}'.format(ip, port)
        self.device_key = device_key
        self.hash_key = hash_key

    @classmethod
    def from_config(cls, cfg):
        return cls(cfg['tablo_ip'], cfg['tablo_port'], cfg['device_key'], cfg['hash_key'])

    def sign(self, method, path, body=b''):
        """Return headers with Date + Authorization for a signed request."""
        date = formatdate(usegmt=True)
        body_md5 = hashlib.md5(body).hexdigest() if body else ''
        to_sign = '{}\n{}\n{}\n{}'.format(method, path, body_md5, date)
        sig = hmac.new(self.hash_key.encode(), to_sign.encode(), hashlib.md5).hexdigest().upper()
        return {
            'Date': date,
            'Authorization': 'tablo:{}:{}'.format(self.device_key, sig),
        }

    def call(self, method, path, body=b'', timeout=15):
        headers = self.sign(method, path, body)
        if body:
            headers['Content-Type'] = 'application/json'
        r = requests.request(method, self.base + path, headers=headers,
                             data=body or None, timeout=timeout)
        if r.status_code != 200:
            raise RuntimeError('{} {} -> {} {}'.format(method, path, r.status_code, r.text[:200]))
        return r.json()
