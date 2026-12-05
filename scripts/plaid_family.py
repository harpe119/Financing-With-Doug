"""Self-hosted, invitation-only FWD family Sandbox service and desktop client."""
import argparse
from contextlib import closing
from getpass import getpass
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.client import HTTPSConnection
import json
import os
from pathlib import Path
import secrets
import sqlite3
import ssl
import sys
import tempfile
import time
from urllib.parse import urlsplit
from uuid import uuid4

from scripts.plaid_broker import broker_request
from scripts.plaid_sandbox import PlaidError, open_sign_in, sandbox_client

ROOT = Path.home() / '.config/fwd/family-sandbox-host'
CONFIG = Path.home() / '.config/fwd/family-sandbox-device.json'
ACTIONS = {'connect', 'accounts', 'sync', 'disconnect', 'share_accounts', 'reconnect'}


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def registry(root):
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(root / 'members.sqlite')
    db.execute('''CREATE TABLE IF NOT EXISTS member (
        name TEXT UNIQUE NOT NULL, owner TEXT PRIMARY KEY, invite TEXT UNIQUE,
        expires INTEGER, device TEXT UNIQUE)''')
    return db


def invite(root, name):
    code = secrets.token_urlsafe(32)
    with closing(registry(root)) as db, db:
        db.execute('''INSERT INTO member(name,owner,invite,expires) VALUES (?,?,?,?)
                      ON CONFLICT(name) DO UPDATE SET invite=excluded.invite,expires=excluded.expires''',
                   (name, uuid4().hex, digest(code), int(time.time()) + 900))
    return code


def identify(root, token, pairing):
    if not token:
        raise PermissionError
    with closing(registry(root)) as db, db:
        if pairing:
            device = secrets.token_urlsafe(32)
            updated = db.execute('''UPDATE member SET invite=NULL,device=? WHERE invite=? AND expires>?''',
                                 (digest(device), digest(token), int(time.time())))
            if updated.rowcount == 1:
                return device
        else:
            row = db.execute('SELECT owner FROM member WHERE device=?', (digest(token),)).fetchone()
            if row:
                return row[0]
    raise PermissionError


class FamilyHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path not in ('/pair', '/bank'):
            self.send_error(404)
            return
        try:
            auth = self.headers.get('Authorization', '')
            if not auth.startswith('Bearer '):
                raise PermissionError
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 65536:
                raise ValueError
            request = json.loads(self.rfile.read(length))
            pairing = self.path == '/pair'
            if not isinstance(request, dict) or (not pairing and request.get('action') not in ACTIONS):
                raise ValueError
            identity = identify(self.server.root, auth[7:], pairing)
        except PermissionError:
            self.send_error(403)
            return
        except (TypeError, ValueError):
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header('Content-Type', 'application/x-ndjson')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()

        def emit(message):
            self.wfile.write(json.dumps(message).encode() + b'\n')
            self.wfile.flush()

        def launch(url):
            emit({'link': url})
            return True

        try:
            if pairing:
                result = {'device': identity}
            else:
                result = broker_request(self.server.plaid, self.server.root / 'owners' / identity,
                                        request, opener=launch)
        except PlaidError as exc:
            result = dict(error=str(exc), error_code=str(exc), retryable=exc.retryable)
        except (ValueError, RuntimeError, KeyError, TypeError, OSError, sqlite3.Error):
            result = {'error': 'Bank request failed. Check the connection and try again.'}
        emit({'result': result})


def service(root, address, cert, key, plaid):
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    server = ThreadingHTTPServer(address, FamilyHandler)
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    server.root = root
    server.plaid = plaid
    return server


def request(config, path, token, data, opener=open_sign_in):
    url = host_url(config['url'])
    tls = ssl.create_default_context(cadata=config['certificate'])
    return exchange(url, tls, path, token, data, opener)


def host_url(address):
    url = urlsplit(address)
    if url.scheme != 'https' or not url.hostname or url.username or url.password or url.path.strip('/') or url.query or url.fragment:
        raise ValueError('Use an HTTPS host URL.')
    return url


def exchange(url, tls, path, token, data, opener):
    timeout = 10 if path == '/pair' else 660
    with closing(HTTPSConnection(url.hostname, url.port, timeout=timeout, context=tls)) as connection:
        connection.request('POST', path, json.dumps(data), {'Authorization': 'Bearer ' + token,
                                                            'Content-Type': 'application/json'})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError('Pairing or device authorization failed.' if response.status == 403 else 'Family host rejected request.')
        for line in response:
            event = json.loads(line)
            if 'result' in event:
                return event['result']
            if path != '/bank':
                raise ValueError('Invalid pairing reply.')
            link = urlsplit(event['link'])
            if link.scheme != 'https' or not (link.hostname or '').endswith('.plaid.com') or not opener(event['link']):
                raise ValueError('Unable to open Plaid sign-in.')
    raise ValueError('Family host closed the request.')


def export_invite(root, name, path, url, cert):
    host_url(url)
    certificate = cert.read_text()
    ssl.create_default_context(cadata=certificate)
    with path.open('x', encoding='utf-8') as out:
        code = invite(root, name)
        json.dump(dict(format='fwd-family-sandbox-v1', url=url, certificate=certificate, invitation=code), out)


def read_invitation(path):
    if path.stat().st_size > 65536:
        raise ValueError('Invitation file is too large.')
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('format') != 'fwd-family-sandbox-v1':
        raise ValueError('Choose an FWD family Sandbox invitation.')
    if not all(isinstance(data.get(k), str) and data[k] for k in ('url', 'certificate', 'invitation')):
        raise ValueError('Incomplete family Sandbox invitation.')
    host_url(data['url'])
    return data


def pair_device(data):
    config = {k: data[k] for k in ('url', 'certificate')}
    fingerprint = digest(data['invitation'])
    if CONFIG.exists():
        saved = json.loads(CONFIG.read_text())
        if saved.get('invite_digest') == fingerprint and all(saved.get(k) == v for k,v in config.items()):
            return
    CONFIG.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=CONFIG.parent, mode='w', delete=False) as output:
        temp = Path(output.name)
    try:
        result = request(config, '/pair', data['invitation'], {})
        if not isinstance(result.get('device'), str) or not result['device']:
            raise ValueError('The host did not return a device credential.')
        config.update(device=result['device'], invite_digest=fingerprint)
        temp.write_text(json.dumps(config))
        os.replace(temp, CONFIG)
    finally:
        temp.unlink(missing_ok=True)


def device_request(command):
    if not CONFIG.is_file():
        raise ValueError('Open your family Sandbox invitation to pair this computer.')
    config = json.loads(CONFIG.read_text())
    try:
        return request(config, '/bank', config['device'], command)
    except (ConnectionError, TimeoutError):
        return {'error': 'Family host unavailable.', 'retryable': True}


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    invitation = sub.add_parser('invite')
    invitation.add_argument('name')
    invitation.add_argument('--file', type=Path)
    invitation.add_argument('--url')
    invitation.add_argument('--cert', type=Path)
    host = sub.add_parser('serve')
    host.add_argument('--bind', default='127.0.0.1')
    host.add_argument('--port', type=int, default=8443)
    host.add_argument('--cert', required=True)
    host.add_argument('--key', required=True)
    pair = sub.add_parser('pair')
    pair.add_argument('url')
    pair.add_argument('--cert', type=Path, required=True)
    sub.add_parser('bank')
    args = parser.parse_args()
    if args.command == 'invite':
        if args.file:
            if not args.url or not args.cert or args.file.suffix.lower() != '.fwdinvite':
                parser.error('Use --file NAME.fwdinvite with --url and --cert.')
            export_invite(ROOT, args.name, args.file, args.url, args.cert)
        else:
            print(invite(ROOT, args.name))
    elif args.command == 'serve':
        with service(ROOT, (args.bind, args.port), args.cert, args.key, sandbox_client()) as server:
            server.serve_forever()
    elif args.command == 'pair':
        pair_device(dict(url=args.url, certificate=args.cert.read_text(),
                         invitation=getpass('One-time invitation: ').strip()))
    else:
        print(json.dumps(device_request(json.load(sys.stdin))))


if __name__ == '__main__':
    try:
        main()
    except (KeyError, OSError, ValueError) as exc:
        print(json.dumps({'error': str(exc)}))
        sys.exit(1)
