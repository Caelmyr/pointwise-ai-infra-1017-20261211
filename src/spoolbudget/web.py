from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from json import dumps, loads
from urllib.parse import urlsplit

from .desk import GROUPS, operate, session


class DeskHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, path, **kwargs):
        self.repository = path
        super().__init__(*args, **kwargs)

    def transmit(self, code, payload):
        packet = dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(packet)))
        self.end_headers()
        self.wfile.write(packet)

    def do_GET(self):
        if self.path == '/healthz':
            with session(self.repository) as state:
                version = state['schema']
            self.transmit(200, {'ready': True, 'state_schema': version})
        elif self.path == '/routes':
            self.transmit(200, {group: sorted(actions) for group, actions in GROUPS.items()})
        else:
            self.transmit(404, {'error': 'unknown endpoint'})

    def do_POST(self):
        route = urlsplit(self.path).path.strip('/').split('/')
        if len(route) != 2 or route[0] not in GROUPS or route[1] not in GROUPS[route[0]]:
            self.transmit(404, {'error': 'unknown operation'})
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 8_000_000:
                raise ValueError('input must contain 1..8000000 bytes')
            output = operate(self.repository, *route, loads(self.rfile.read(length)))
        except (ValueError, KeyError, TypeError) as error:
            self.transmit(400, {'error': str(error)})
        else:
            self.transmit(200, output)


def listen(path, bind, port):
    factory = partial(DeskHandler, path=path)
    with ThreadingHTTPServer((bind, port), factory) as server:
        server.serve_forever()
