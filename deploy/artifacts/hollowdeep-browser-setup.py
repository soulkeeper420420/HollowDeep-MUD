#!/usr/bin/env python3
"""Template for an isolated, authenticated WSS bridge on the existing Linode."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import platform
import pwd
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import urllib.request
import zlib

BASE = Path('/srv/hollowdeep-web')
SYSTEMD = Path('/etc/systemd/system')
TARGET_IP = '172.233.176.81'
NODE_VERSION = '22.23.4'
NODE_SHA = '1805bcd35e6815559bd2eb97db438d3fdb0eb3a5e6a977b7c1badca76337e9ce'
CADDY_VERSION = '2.11.8'
CADDY_SHA = 'f032f8805e4df2ce5e1a8a624495c91e9ff763d8ff3ceddadd4784a07c472f40'
UNITS = ('hollowdeep-web.service', 'hollowdeep-web-tls.service')

# EMBEDDED_BRIDGE
PAYLOAD_SHA256 = "4c514b4e99a2b58f51fb8fd086c95827717768d620656f8cbb2ea053700436ed"
PAYLOAD_BASE64 = """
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
vMk+F3dSiO9/fCOlpgTjajLiUfdoT2f/ByDtBJU=
"""
# END_EMBEDDED_BRIDGE


def digest(data):
    return hashlib.sha256(data).hexdigest()


def decode_payload(encoded, checksum):
    compressed = base64.b64decode(''.join(encoded.split()), validate=True)
    if digest(compressed) != checksum:
        raise ValueError('Bridge installer checksum differs.')
    decoder = zlib.decompressobj()
    raw = decoder.decompress(compressed, 1024 * 1024)
    if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        raise ValueError('Unexpected bridge payload size.')
    data = json.loads(raw)
    if not isinstance(data, dict) or set(data) != {'public_key_spki', 'origin', 'files', 'ws_url', 'ws_integrity'}:
        raise ValueError('Unexpected bridge payload.')
    if not all(isinstance(data[field], str) for field in ('public_key_spki', 'origin', 'ws_url', 'ws_integrity')):
        raise ValueError('Unexpected bridge configuration types.')
    key = base64.b64decode(data['public_key_spki'], validate=True)
    if (len(key) != 44 or key[:12].hex() != '302a300506032b6570032100'
            or base64.b64encode(key).decode() != data['public_key_spki']):
        raise ValueError('Expected an Ed25519 public verification key.')
    if data['origin'] != 'https://hollowdeep-dungeon.soulkeeper420.chatgpt.site':
        raise ValueError('Unexpected browser origin.')
    if not isinstance(data['files'], dict) or set(data['files']) != {'index.mjs', 'protocol.mjs', 'package.json', 'package-lock.json'}:
        raise ValueError('Unexpected bridge source files.')
    if not all(isinstance(content, str) for content in data['files'].values()):
        raise ValueError('Bridge sources must be text.')
    match = re.fullmatch(r'https://registry\.npmjs\.org/ws/-/ws-(\d+\.\d+\.\d+)\.tgz', data['ws_url'])
    if not match:
        raise ValueError('Unexpected dependency URL.')
    integrity = base64.b64decode(data['ws_integrity'][7:], validate=True)
    if (not data['ws_integrity'].startswith('sha512-') or len(integrity) != 64
            or 'sha512-' + base64.b64encode(integrity).decode() != data['ws_integrity']):
        raise ValueError('Unexpected dependency integrity value.')
    lock = json.loads(data['files']['package-lock.json'])
    try:
        dependency = lock['packages']['node_modules/ws']
        matches_lock = (dependency['resolved'] == data['ws_url']
                        and dependency['integrity'] == data['ws_integrity']
                        and dependency['version'] == match[1])
    except (KeyError, TypeError):
        matches_lock = False
    if not matches_lock:
        raise ValueError('WebSocket dependency differs from the included lockfile.')
    return data


def command(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout.strip()


def preflight():
    if os.geteuid() != 0:
        raise RuntimeError('Run this installer in the Linode root console.')
    release = platform.freedesktop_os_release()
    if platform.machine() != 'x86_64' or release.get('ID') != 'ubuntu' or release.get('VERSION_ID') != '24.04':
        raise RuntimeError('Ubuntu 24.04 x86_64 is required.')
    if not any(value.split('/')[0] == TARGET_IP for value in command('ip', '-4', '-o', 'addr', 'show').split()):
        raise RuntimeError('This is not the configured Linode.')
    if BASE.exists() or BASE.is_symlink():
        raise RuntimeError(f'{BASE} already exists; retain it and inspect the previous output.')
    for unit in UNITS:
        for suffix in ('', '.d'):
            path = SYSTEMD / (unit + suffix)
            if path.exists() or path.is_symlink():
                raise RuntimeError(f'{path} already exists; no replacement will be made.')
        if command('systemctl', 'show', unit, '--property=LoadState', '--value') != 'not-found':
            raise RuntimeError(f'{unit} is already registered.')
    for username in ('hollowdeep-web', 'hollowdeep-tls'):
        try:
            pwd.getpwnam(username)
        except KeyError:
            pass
        else:
            raise RuntimeError(f'The {username} account already exists.')
        if subprocess.run(['getent', 'group', username], capture_output=True).returncode == 0:
            raise RuntimeError(f'The {username} group already exists.')
    for port in (80, 443, 8788):
        if command('ss', '-Hlnut', 'sport', '=', f':{port}'):
            raise RuntimeError(f'Port {port} is already in use; existing services will be preserved.')
    with socket.create_connection(('127.0.0.1', 4040), timeout=3) as connection:
        connection.settimeout(3)
        received = b''
        while b'Please enter name:' not in received and len(received) < 16384:
            part = connection.recv(4096)
            if not part:
                break
            received += part
        if b'Mordor v3.00' not in received or b'Please enter name:' not in received:
            raise RuntimeError('The existing Mordor login was not verified.')


def download(url, maximum):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Hollowdeep-bridge-installer/1'}), timeout=40) as response:
        data = response.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError('Downloaded archive exceeds its size limit.')
    return data


def verified_download(url, checksum, maximum):
    data = download(url, maximum)
    if digest(data) != checksum:
        raise ValueError('Downloaded software checksum mismatch: ' + url)
    return data


def member_bytes(archive_bytes, name, *, optional=False, maximum=160 * 1024 * 1024):
    with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode='r:*') as archive:
        members = [member for member in archive if member.name == name]
        if not members and optional:
            return None
        if len(members) != 1:
            raise ValueError('Expected exactly one binary archive member: ' + name)
        member = members[0]
        if not member.isfile() or member.size < 0 or member.size > maximum:
            raise ValueError('Unexpected binary archive member.')
        return archive.extractfile(member).read()


def dependency_files(data):
    output = {}
    total_size = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            if path.is_absolute() or '..' in path.parts or '\\' in member.name or not path.parts or path.parts[0] != 'package':
                raise ValueError('Unexpected dependency archive path.')
            if member.isdir():
                continue
            if not member.isfile() or member.size < 0 or member.size > 2 * 1024 * 1024:
                raise ValueError('Unexpected dependency archive member.')
            relative = str(PurePosixPath(*path.parts[1:]))
            if relative in ('.', '') or relative in output:
                raise ValueError('Unexpected duplicate dependency file.')
            total_size += member.size
            if total_size > 8 * 1024 * 1024 or len(output) >= 128:
                raise ValueError('Dependency archive exceeds its total size limit.')
            output[relative] = archive.extractfile(member).read()
    if 'package.json' not in output or 'wrapper.mjs' not in output:
        raise ValueError('Incomplete WebSocket dependency.')
    return output


def write_file(path, data, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
    with path.open('xb') as stream:
        stream.write(data.encode() if isinstance(data, str) else data)
    path.chmod(mode)


def tls_config():
    return f'''{{
    admin off
    default_sni {TARGET_IP}
}}
https://{TARGET_IP} {{
    tls {{
        issuer acme {{
            dir https://acme-v02.api.letsencrypt.org/directory
            profile shortlived
        }}
    }}
    reverse_proxy 127.0.0.1:8788
}}
'''


def service_files():
    common = '''Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectHome=true
ProtectSystem=strict
UMask=0077
'''
    bridge = f'''[Unit]
Description=Hollowdeep authenticated browser bridge
After=network-online.target hollowdeep.service
Wants=network-online.target
[Service]
User=hollowdeep-web
Group=hollowdeep-web
WorkingDirectory={BASE}/app
EnvironmentFile={BASE}/bridge.env
ExecStart={BASE}/bin/node {BASE}/app/index.mjs
{common}[Install]
WantedBy=multi-user.target
'''
    tls = f'''[Unit]
Description=Hollowdeep HTTPS and automatic IP certificate renewal
After=network-online.target hollowdeep-web.service
Wants=network-online.target
[Service]
User=hollowdeep-tls
Group=hollowdeep-tls
Environment=XDG_DATA_HOME={BASE}/tls-data
Environment=XDG_CONFIG_HOME={BASE}/tls-config
ExecStart={BASE}/bin/caddy run --config {BASE}/Caddyfile --adapter caddyfile
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
ReadWritePaths={BASE}/tls-data {BASE}/tls-config
{common}[Install]
WantedBy=multi-user.target
'''
    return {UNITS[0]: bridge, UNITS[1]: tls}


def main():
    data = decode_payload(PAYLOAD_BASE64, PAYLOAD_SHA256)
    preflight()
    print('Downloading checksum-pinned Node.js, Caddy and WebSocket dependency…', flush=True)
    node = verified_download(f'https://nodejs.org/dist/v{NODE_VERSION}/node-v{NODE_VERSION}-linux-x64.tar.xz', NODE_SHA, 64 * 1024 * 1024)
    caddy = verified_download(f'https://github.com/caddyserver/caddy/releases/download/v{CADDY_VERSION}/caddy_{CADDY_VERSION}_linux_amd64.tar.gz', CADDY_SHA, 40 * 1024 * 1024)
    dependency = download(data['ws_url'], 4 * 1024 * 1024)
    expected = base64.b64decode(data['ws_integrity'][7:])
    if hashlib.sha512(dependency).digest() != expected:
        raise ValueError('WebSocket dependency integrity mismatch.')
    ws_files = dependency_files(dependency)
    node_binary = member_bytes(node, f'node-v{NODE_VERSION}-linux-x64/bin/node')
    caddy_binary = member_bytes(caddy, 'caddy')
    caddy_license = member_bytes(caddy, 'LICENSE', optional=True, maximum=1024 * 1024)
    node_license = member_bytes(node, f'node-v{NODE_VERSION}-linux-x64/LICENSE', maximum=1024 * 1024)
    preflight()  # Downloads take time; recheck all host guards before writing.
    BASE.mkdir(mode=0o755)
    write_file(BASE / 'bin/node', node_binary, 0o755)
    write_file(BASE / 'bin/caddy', caddy_binary, 0o755)
    write_file(BASE / 'legal/node-LICENSE', node_license)
    if caddy_license is not None:
        write_file(BASE / 'legal/caddy-LICENSE', caddy_license)
    for name, source in data['files'].items():
        write_file(BASE / 'app' / name, source)
    for name, source in ws_files.items():
        write_file(BASE / 'app/node_modules/ws' / name, source)
    if command(str(BASE / 'bin/node'), '--version') != 'v' + NODE_VERSION:
        raise RuntimeError('Unexpected Node.js version.')
    for name in ('index.mjs', 'protocol.mjs'):
        command(str(BASE / 'bin/node'), '--check', str(BASE / 'app' / name))
    write_file(BASE / 'Caddyfile', tls_config())
    command(str(BASE / 'bin/caddy'), 'adapt', '--config', str(BASE / 'Caddyfile'), '--adapter', 'caddyfile')
    for username in ('hollowdeep-web', 'hollowdeep-tls'):
        command('useradd', '--system', '--user-group', '--no-create-home', '--home-dir', str(BASE), '--shell', '/usr/sbin/nologin', username)
    tls_user = pwd.getpwnam('hollowdeep-tls')
    for name in ('tls-data', 'tls-config'):
        target = BASE / name
        target.mkdir(mode=0o700)
        os.chown(target, tls_user.pw_uid, tls_user.pw_gid)
    write_file(BASE / 'bridge.env', '\n'.join((
        'HOST=127.0.0.1', 'PORT=8788', 'MORDOR_HOST=127.0.0.1', 'MORDOR_PORT=4040',
        'BRIDGE_PUBLIC_KEY_SPKI=' + data['public_key_spki'], 'ALLOWED_ORIGINS=' + data['origin'],
    )) + '\n', 0o600)
    write_file(BASE / 'install.json', json.dumps({'payload_sha256': PAYLOAD_SHA256, 'node': NODE_VERSION, 'caddy': CADDY_VERSION}, indent=2) + '\n', 0o600)
    for unit, source in service_files().items():
        write_file(SYSTEMD / unit, source)
    if shutil.which('ufw') and command('ufw', 'status').splitlines()[0:1] == ['Status: active']:
        for port in (80, 443):
            command('ufw', 'allow', f'{port}/tcp', 'comment', 'Hollowdeep browser access')
    command('systemctl', 'daemon-reload')
    command('systemctl', 'enable', '--now', *UNITS)
    print('Bridge services installed. Checking trusted HTTPS; certificate issuance may take a moment…', flush=True)
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f'https://{TARGET_IP}/health', timeout=3) as response:
                health = json.loads(response.read(4096))
            if health.get('ok') is True and health.get('engine') is True:
                print('Trusted HTTPS and the game connection are verified.', flush=True)
                print('Open ' + data['origin'] + ' and sign in with ChatGPT.', flush=True)
                return
        except (OSError, ValueError):
            pass
        time.sleep(2)
    print('Bridge services are installed, but trusted HTTPS is not verified yet.', flush=True)
    print('If a Linode Cloud Firewall is attached, allow inbound TCP 80 and 443 for certificate issuance and browser access.', flush=True)
    print('Check: journalctl -u hollowdeep-web-tls.service -n 40 --no-pager', flush=True)
    print(f'Then retry: curl --fail https://{TARGET_IP}/health', flush=True)
    raise SystemExit(2)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, tarfile.TarError) as error:
        print(f'Browser setup stopped: {error}', file=sys.stderr)
        print('Keep existing files and output for diagnosis. The native game service was not changed.', file=sys.stderr)
        sys.exit(1)
