#!/usr/bin/env python3
"""Temporary loopback-only PEP 503 wheel index for connected-mode validation."""
import argparse
import html
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import re
import urllib.parse

p=argparse.ArgumentParser();p.add_argument('--wheelhouse',required=True);p.add_argument('--port',type=int,default=17860);a=p.parse_args()
wheels={f.name:f for f in Path(a.wheelhouse).glob('*.whl')}
def normalized(s):return re.sub('[-_.]+','-',s).lower()
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path=urllib.parse.urlsplit(self.path).path
        if path.startswith('/simple/'):
            name=normalized(path.removeprefix('/simple/').strip('/'))
            links='\n'.join(f'<a href="/files/{urllib.parse.quote(n)}">{html.escape(n)}</a>' for n in wheels if not name or normalized(n.split('-')[0])==name)
            body=links.encode();self.send_response(200);self.send_header('Content-Type','text/html');self.end_headers();self.wfile.write(body)
        elif path.startswith('/files/') and urllib.parse.unquote(path[7:]) in wheels:
            body=wheels[urllib.parse.unquote(path[7:])].read_bytes();self.send_response(200);self.send_header('Content-Type','application/octet-stream');self.end_headers();self.wfile.write(body)
        else:self.send_error(404)
print(f'Validation-only wheel index: http://127.0.0.1:{a.port}/simple/',flush=True)
HTTPServer(('127.0.0.1',a.port),Handler).serve_forever()
