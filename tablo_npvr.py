#!/usr/bin/env python3
# tablo_npvr.py - serves playlist.m3u / epg.xml and redirects /watch/<id> to the Tablo's HLS stream
#
# Usage: python3 tablo_npvr.py
# Requires tablo_config.json (create it with: python3 tablo_setup.py)

import functools
import http.server
import re
import socketserver
from urllib.parse import unquote, urlparse

from tablo_common import HERE, Tablo, load_config

cfg = load_config()
tablo = Tablo.from_config(cfg)
PORT = cfg['port']

PLAYLIST_RE = re.compile(r'/(playlist[\w.-]*\.m3u|epg\.xml)')
WATCH_RE = re.compile(r'/watch/([\w-]+)')


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if PLAYLIST_RE.fullmatch(path):
            return http.server.SimpleHTTPRequestHandler.do_GET(self)
        m = WATCH_RE.fullmatch(path)
        if m:
            try:
                info = tablo.call('POST', '/guide/channels/{}/watch'.format(m.group(1)))
                self.send_response(302)
                self.send_header('Location', info['playlist_url'])
                self.end_headers()
            except Exception as e:
                print('watch failed:', e)
                self.send_error(502, 'Tablo watch request failed')
            return
        msg = b'<html><body>Page Not Found.</body></html>'
        self.send_response(404)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(msg)))
        self.end_headers()
        self.wfile.write(msg)


if __name__ == '__main__':
    socketserver.TCPServer.allow_reuse_address = True
    handler = functools.partial(Handler, directory=str(HERE))
    with socketserver.TCPServer(('0.0.0.0', PORT), handler) as httpd:
        print('Serving on port', PORT)
        httpd.serve_forever()
