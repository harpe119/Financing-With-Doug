"""Direct per-computer Plaid credentials and OS-protected token storage.

Allows a small trusted family group to activate Plaid Sandbox or Production
sync directly on Windows without running a separate relay server. Credentials
and exchanged bank access tokens are encrypted per OS user (Windows DPAPI on
Windows; owner-only Fernet key on POSIX).
"""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

from scripts.plaid_broker import broker_request, open_cipher
from scripts.plaid_sandbox import PlaidError, plaid_client

FORMAT = 'fwd-direct-plaid-v1'
ENVIRONMENTS = ('sandbox', 'production')


def direct_root(environment: str) -> Path:
    if environment not in ENVIRONMENTS:
        raise ValueError(f'Unknown Plaid environment: {environment}')
    return Path.home() / '.config' / 'fwd' / f'direct-{environment}'


def credentials_path(environment: str) -> Path:
    return direct_root(environment) / 'credentials.enc'


def has_credentials(environment: str) -> bool:
    return credentials_path(environment).is_file()


def read_invite(path: Path) -> dict:
    if path.stat().st_size > 65536:
        raise ValueError('Invitation file is too large.')
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('format') != FORMAT:
        raise ValueError('Not a direct FWD bank invitation.')
    env = data.get('environment')
    if env not in ENVIRONMENTS:
        raise ValueError('Invitation specifies an unsupported bank environment.')
    client_id = data.get('client_id')
    secret = data.get('secret')
    if not all(isinstance(v, str) and v.strip() for v in (client_id, secret)):
        raise ValueError('Incomplete bank invitation.')
    return {'format': FORMAT, 'environment': env, 'client_id': client_id.strip(), 'secret': secret.strip()}


def invite_format(path: Path) -> str | None:
    if path.stat().st_size > 65536:
        raise ValueError('Invitation file is too large.')
    data = json.loads(path.read_text(encoding='utf-8'))
    return data.get('format') if isinstance(data, dict) else None


def install_credentials(data: dict) -> Path:
    env = data['environment']
    if env not in ENVIRONMENTS:
        raise ValueError(f'Unsupported bank environment: {env}')
    client_id, secret = data['client_id'].strip(), data['secret'].strip()
    if not client_id or not secret:
        raise ValueError('Incomplete bank invitation.')
    root = direct_root(env)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    cipher = open_cipher(root, f'direct-{env}.key')
    payload = cipher.encrypt(json.dumps({'client_id': client_id, 'secret': secret}).encode('utf-8'))
    target = credentials_path(env)
    with tempfile.NamedTemporaryFile(dir=root, mode='wb', delete=False) as out:
        temp = Path(out.name)
        out.write(payload)
    try:
        if os.name == 'posix':
            os.chmod(temp, 0o600)
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    return target


def load_credentials(environment: str) -> tuple[str, str]:
    target = credentials_path(environment)
    if not target.is_file():
        raise ValueError('Open your bank setup file to enable bank syncing on this computer.')
    root = direct_root(environment)
    cipher = open_cipher(root, f'direct-{environment}.key')
    try:
        saved = json.loads(cipher.decrypt(target.read_bytes()).decode('utf-8'))
    except Exception as exc:
        raise ValueError('Saved bank credentials could not be read. Reopen your bank setup file.') from exc
    client_id, secret = saved.get('client_id', '').strip(), saved.get('secret', '').strip()
    if not client_id or not secret:
        raise ValueError('Saved bank credentials are incomplete. Reopen your bank setup file.')
    return client_id, secret


def direct_request(environment: str, command: dict) -> dict:
    try:
        client_id, secret = load_credentials(environment)
        call = plaid_client(environment, client_id, secret)
        return broker_request(call, direct_root(environment), command, key_name=f'direct-{environment}.key')
    except PlaidError as exc:
        return {'error': str(exc), 'error_code': str(exc), 'retryable': exc.retryable}
    except Exception as exc:
        return {'error': str(exc)}


def _source_credentials(environment: str) -> tuple[str, str]:
    if environment == 'sandbox':
        from scripts.plaid_sandbox import sandbox_credentials
        return sandbox_credentials()
    from scripts.plaid_personal import credential_path
    path = credential_path()
    try:
        with path.open() as source:
            if os.name == 'posix' and os.fstat(source.fileno()).st_mode & 0o077:
                raise ValueError(f'Restrict {path} to its owner with chmod 600.')
            saved = json.load(source)
    except FileNotFoundError:
        raise ValueError('Run python -m scripts.plaid_personal to configure Production credentials first.') from None
    client_id = saved.get('PLAID_CLIENT_ID', '').strip() if isinstance(saved, dict) else ''
    secret = saved.get('PLAID_PRODUCTION_SECRET', '').strip() if isinstance(saved, dict) else ''
    if not client_id or not secret:
        raise ValueError('Both PLAID_CLIENT_ID and PLAID_PRODUCTION_SECRET are required.')
    return client_id, secret


def export_invite(environment: str, path: Path) -> None:
    if environment not in ENVIRONMENTS:
        raise ValueError(f'Unsupported environment: {environment}')
    if path.suffix.lower() != '.fwdinvite':
        raise ValueError('Use a .fwdinvite filename.')
    client_id, secret = _source_credentials(environment)
    payload = {'format': FORMAT, 'environment': environment, 'client_id': client_id, 'secret': secret}
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    with os.fdopen(os.open(path, flags, 0o600), 'w', encoding='utf-8') as out:
        json.dump(payload, out)


def main(argv=None) -> int:
    if os.name == 'posix':
        os.umask(0o077)
    parser = argparse.ArgumentParser(description='Export a private direct-Plaid .fwdinvite file for family.')
    sub = parser.add_subparsers(dest='command', required=True)
    exp = sub.add_parser('export', help='Create a .fwdinvite file from your configured local Plaid credentials')
    exp.add_argument('--env', choices=ENVIRONMENTS, required=True, help='Plaid environment (sandbox or production)')
    exp.add_argument('--file', type=Path, required=True, help='Output .fwdinvite file path')
    args = parser.parse_args(argv)
    if args.command == 'export':
        export_invite(args.env, args.file)
        print(f'Wrote {args.env} bank setup file to {args.file}. Send it privately; the recipient can delete it after opening it in Doug.')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, SystemExit) as exc:
        if isinstance(exc, SystemExit):
            raise
        print(str(exc), file=sys.stderr)
        sys.exit(1)
