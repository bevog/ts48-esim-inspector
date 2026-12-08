"""
Browser GUI. A small HTTP server bound to 127.0.0.1 only, with a JSON API and a
single-page front end in ``src/web``.

Requests must name this machine in the Host header, and every POST must carry the
per-session ``X-Inspector`` token (injected into the page from ``/api/meta``), which a
page from another site cannot read without a CORS grant this server never gives. The
PIN travels only in the scan request body and is not logged or kept.
"""

import json
import mimetypes
import os
import secrets
import shutil
import tempfile
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, unquote, urlparse

try:
    from . import app_service as svc
    from .card_reader import inventory_rows
    from .diff import MARKS
    from .euicc import euicc_rows
    from .exporters import SecretLeakError
    from .help_topics import help_catalog
    from .manual_view import render_user_manual
    from .paths import find_user_manual
    from .security import redact_file_for_display
except ImportError:
    import app_service as svc
    from card_reader import inventory_rows
    from diff import MARKS
    from euicc import euicc_rows
    from exporters import SecretLeakError
    from help_topics import help_catalog
    from manual_view import render_user_manual
    from paths import find_user_manual
    from security import redact_file_for_display

WEB_DIR = Path(__file__).resolve().parent / 'web'
DEFAULT_PORT = 48148
MAX_UPLOAD = 64 * 1024 * 1024


class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.profile = None
        self.diff = None
        self.job: Dict[str, Any] = {'state': 'idle', 'log': [], 'error': ''}
        self.cancel = threading.Event()
        self.workdir = Path(tempfile.mkdtemp(prefix='esim-inspector-'))
        self.uploads: Dict[str, Path] = {}
        self.downloads: Dict[str, Path] = {}
        self.csrf = secrets.token_urlsafe(32)

    def log(self, message: str) -> None:
        with self.lock:
            self.job['log'].append(message)
            if len(self.job['log']) > 5000:
                del self.job['log'][:1000]


STATE = State()


def _path_allowed(path: Path) -> bool:
    """Local FAE tool: allow explicit paths under home, cwd, temp, or the session workdir."""
    if os.environ.get('INSPECTOR_ALLOW_ANY_PATH', '').strip() in ('1', 'true', 'yes'):
        return True
    resolved = path.resolve()
    roots = [
        STATE.workdir.resolve(),
        Path.cwd().resolve(),
        Path.home().resolve(),
        Path(tempfile.gettempdir()).resolve(),
    ]
    for root in roots:
        try:
            resolved.relative_to(root)
            return True
        except ValueError:
            continue
    return False


def _safe_user_path(raw: str) -> Path:
    if not raw or '\x00' in raw:
        raise ValueError('Invalid path')
    path = Path(raw).expanduser()
    if not path.exists():
        raise FileNotFoundError(f'File not found: {path}')
    if not _path_allowed(path):
        raise PermissionError(
            'Path is outside the allowed folders (home, current directory, temp, session). '
            'Move the file there, or set INSPECTOR_ALLOW_ANY_PATH=1 for this local session.'
        )
    return path.resolve()


def _sanitize_baseline(baseline: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not baseline:
        return baseline
    cleaned = dict(baseline)
    upload = cleaned.get('upload')
    if upload and upload in STATE.uploads:
        cleaned['path'] = str(STATE.uploads[upload])
        return cleaned
    raw = cleaned.get('path') or ''
    if raw:
        cleaned['path'] = str(_safe_user_path(raw))
    return cleaned


def _profile_summary(profile) -> Dict[str, Any]:
    if profile is None:
        return {}
    edited_keys = sorted(getattr(profile, 'edited_keys', set()) or set())
    rows = inventory_rows(profile)
    for row in rows:
        key = row.get('Path') or ''
        row['Editable'] = svc.is_editable(profile, key)
        row['Edited'] = key in edited_keys
    return {
        'source': profile.label,
        'source_type': profile.source_type,
        'interface': profile.interface,
        'complete': profile.complete,
        'coverage': profile.coverage,
        'package': profile.package,
        'applications': profile.applications,
        'files': rows,
        'euicc': [list(pair) for pair in euicc_rows(profile.euicc)],
        'errors': profile.errors,
        'warnings': profile.warnings,
        'edited': bool(getattr(profile, 'edited', False)),
        'edited_keys': edited_keys,
    }


def _run_job(kind: str, target, *args) -> None:
    STATE.cancel.clear()
    with STATE.lock:
        STATE.job = {'state': 'running', 'kind': kind, 'log': [], 'error': '', 'started': time.time()}

    def worker():
        try:
            target(*args)
            with STATE.lock:
                STATE.job['state'] = 'done'
        except Exception as exc:
            with STATE.lock:
                STATE.job['state'] = 'error'
                STATE.job['error'] = str(exc)
    threading.Thread(target=worker, daemon=True).start()


def _scan_job(kind, options, pin, depth, include_euicc, baseline, pin2=None, adm=None, adm_ref=None):
    profile = svc.scan(kind, options, pin=pin, pin2=pin2, adm=adm, adm_ref=adm_ref,
                       depth=depth, include_euicc=include_euicc,
                       progress=STATE.log, should_stop=STATE.cancel.is_set)
    _finish_load(profile, baseline)


def _load_job(path, baseline):
    STATE.log(f'Loading {Path(path).name}')
    _finish_load(svc.load_file(path), baseline)


def _finish_load(profile, baseline):
    with STATE.lock:
        STATE.profile, STATE.diff = profile, None
    for error in profile.errors:
        STATE.log(f'Error: {error}')
    STATE.log(f"Read {sum(1 for r in profile.file_records if r.get('read_status') != 'missing')} files")
    if baseline and baseline.get('kind') != 'none' and (profile.files or profile.applications):
        _compare(baseline)


def _compare(baseline: Dict[str, Any]):
    path = baseline.get('path') or ''
    if baseline.get('upload'):
        path = str(STATE.uploads.get(baseline['upload'], ''))
    STATE.log('Comparing with ' + ('TS.48 v7' if baseline.get('kind') == 'ts48' else Path(path).name or 'baseline'))
    diff = svc.run_compare(STATE.profile, baseline.get('kind', 'ts48'), variant=baseline.get('variant') or 'auto',
                           path=path or None, member=baseline.get('member') or None)
    with STATE.lock:
        STATE.diff = diff
    if diff:
        STATE.log(f'Verdict: {diff.verdict}')


class Handler(BaseHTTPRequestHandler):
    server_version = 'eSIMInspector/2'

    def log_message(self, format, *args):  # noqa: A002 - silence request logging (bodies may hold a PIN)
        return

    # ---- plumbing ----------------------------------------------------
    def _host_ok(self) -> bool:
        host = (self.headers.get('Host') or '').split(':')[0]
        return host in ('127.0.0.1', 'localhost')

    def _send(self, status: int, body: bytes, content_type: str, extra: Optional[Dict[str, str]] = None):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self' 'unsafe-inline'")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: Any, status: int = 200):
        self._send(status, json.dumps(data, default=str, ensure_ascii=False).encode('utf-8'), 'application/json')

    def _error(self, message: str, status: int = 400):
        self._json({'error': message}, status)

    def _body(self) -> bytes:
        length = int(self.headers.get('Content-Length') or 0)
        if length > MAX_UPLOAD:
            raise ValueError('Upload too large')
        return self.rfile.read(length) if length else b''

    # ---- routes ------------------------------------------------------
    def do_GET(self):
        if not self._host_ok():
            return self._error('Forbidden host', 403)
        url = urlparse(self.path)
        query = {key: values[0] for key, values in parse_qs(url.query).items()}
        route = url.path
        try:
            if route == '/api/meta':
                return self._json(self._meta())
            if route == '/api/help':
                return self._json(help_catalog())
            if route == '/api/self-test':
                return self._json(svc.run_self_tests())
            if route == '/api/inspect':
                if STATE.profile is None:
                    return self._error('Read a card or load a file first', 404)
                return self._json(svc.inspect_profile(STATE.profile))
            if route == '/api/find':
                if STATE.profile is None:
                    return self._error('Read a card or load a file first', 404)
                return self._json({'query': query.get('q', ''), 'hits': svc.find_files(STATE.profile, query.get('q', ''))})
            if route == '/api/devices':
                return self._json({'devices': svc.list_devices(query.get('kind', ''))})
            if route == '/api/job':
                with STATE.lock:
                    job = dict(STATE.job)
                    since = int(query.get('since', 0))
                    job['log'] = STATE.job['log'][since:]
                    job['log_total'] = len(STATE.job['log'])
                return self._json(job)
            if route == '/api/profile':
                return self._json(_profile_summary(STATE.profile))
            if route == '/api/result':
                return self._json(STATE.diff.to_dict() if STATE.diff else None)
            if route == '/api/file':
                key = query.get('key', '')
                record = STATE.profile.files.get(key) if STATE.profile else None
                if record is None:
                    return self._error('No such file', 404)
                safe = redact_file_for_display(record)
                payload = {name: value for name, value in safe.items() if name != 'content'}
                payload['edit'] = svc.describe_edit_target(STATE.profile, key)
                payload['edited'] = key in (getattr(STATE.profile, 'edited_keys', set()) or set())
                return self._json(payload)
            if route.startswith('/api/download/'):
                token = route.rsplit('/', 1)[-1]
                path = STATE.downloads.get(token)
                if not path or not path.exists():
                    return self._error('Expired download', 404)
                return self._send(200, path.read_bytes(), mimetypes.guess_type(path.name)[0] or 'application/octet-stream',
                                  {'Content-Disposition': f'attachment; filename="{path.name}"'})
            if route == '/manual':
                manual = find_user_manual()
                if not manual.is_file():
                    return self._error('User Manual not found', 404)
                page = render_user_manual(manual)
                return self._send(200, page.encode('utf-8'), 'text/html; charset=utf-8')
            if route == '/manual.md':
                manual = find_user_manual()
                if not manual.is_file():
                    return self._error('User Manual not found', 404)
                return self._send(200, manual.read_bytes(), 'text/markdown; charset=utf-8',
                                  {'Content-Disposition': 'inline; filename="USER_MANUAL.md"'})
            return self._static(route)
        except Exception as exc:
            return self._error(str(exc), 500)

    def do_POST(self):
        if not self._host_ok():
            return self._error('Forbidden host', 403)
        provided = self.headers.get('X-Inspector') or ''
        if len(provided) != len(STATE.csrf) or not secrets.compare_digest(provided, STATE.csrf):
            return self._error('Missing or invalid X-Inspector token', 403)
        route = urlparse(self.path).path
        try:
            if route == '/api/upload':
                name = Path(unquote(self.headers.get('X-Filename') or 'upload.bin')).name
                token = uuid.uuid4().hex
                folder = STATE.workdir / token
                folder.mkdir()
                target = folder / name
                target.write_bytes(self._body())
                STATE.uploads[token] = target
                return self._json({'upload': token, 'name': name})
            data = json.loads(self._body() or b'{}')
            if route == '/api/scan':
                if STATE.job.get('state') == 'running':
                    return self._error('A job is already running', 409)
                options = dict(data.get('options') or {})
                kind = data.get('kind', 'pcsc')
                if kind == 'simulated':
                    if data.get('upload'):
                        options['source'] = str(STATE.uploads.get(data['upload'], ''))
                    elif not options.get('source'):
                        options['source'] = 'virtual'
                baseline = _sanitize_baseline(data.get('baseline'))
                _run_job('scan', _scan_job, kind, options, data.get('pin') or None,
                         data.get('depth', 'catalog'), bool(data.get('include_euicc', True)), baseline,
                         data.get('pin2') or None, data.get('adm') or None, data.get('adm_ref') or '0x0A')
                for secret in ('pin', 'pin2', 'adm'):
                    data.pop(secret, None)
                return self._json({'started': True})
            if route == '/api/load':
                if STATE.job.get('state') == 'running':
                    return self._error('A job is already running', 409)
                upload = data.get('upload', '')
                if upload and upload in STATE.uploads:
                    path = str(STATE.uploads[upload])
                elif data.get('path'):
                    path = str(_safe_user_path(str(data['path'])))
                else:
                    return self._error('File not found')
                _run_job('load', _load_job, path, _sanitize_baseline(data.get('baseline')))
                return self._json({'started': True})
            if route == '/api/demo':
                if STATE.job.get('state') == 'running':
                    return self._error('A job is already running', 409)
                path = svc.demo_scan_path()
                if not path.is_file():
                    return self._error('Bundled sample profile is missing', 404)
                baseline = _sanitize_baseline(data.get('baseline')) or {'kind': 'ts48', 'variant': 'auto'}
                _run_job('demo', _load_job, str(path), baseline)
                return self._json({'started': True, 'source': path.name})
            if route == '/api/compare':
                if STATE.profile is None:
                    return self._error('Read a card or load a file first')
                _compare(_sanitize_baseline(data.get('baseline')) or {'kind': 'ts48'})
                return self._json(STATE.diff.to_dict() if STATE.diff else None)
            if route == '/api/cancel':
                STATE.cancel.set()
                return self._json({'cancelled': True})
            if route == '/api/export':
                if STATE.profile is None:
                    return self._error('Nothing to export yet')
                fmt = data.get('format', 'md')
                stamp = time.strftime('%Y%m%d-%H%M%S')
                base = 'esim-comparison' if STATE.diff else 'esim-inventory'
                folder = STATE.workdir / uuid.uuid4().hex
                (folder / 'out').mkdir(parents=True)
                report = svc.make_report(STATE.profile, STATE.diff,
                                         differences_only=bool(data.get('differences_only')))
                written = svc.export_report(report, str(folder / 'out' / f'{base}-{stamp}.{fmt}'), fmt)
                if len(written) > 1:
                    archive = shutil.make_archive(str(folder / f'{base}-{stamp}-csv'), 'zip', folder / 'out')
                    written = [Path(archive)]
                token = uuid.uuid4().hex
                STATE.downloads[token] = written[0]
                return self._json({'url': f'/api/download/{token}', 'name': written[0].name})
            if route == '/api/save-scan':
                if STATE.profile is None:
                    return self._error('Nothing to save yet')
                stamp = time.strftime('%Y%m%d-%H%M%S')
                folder = STATE.workdir / uuid.uuid4().hex
                folder.mkdir(parents=True)
                written = svc.save_scan(STATE.profile, str(folder / f'esim-scan-{stamp}.json'))
                token = uuid.uuid4().hex
                STATE.downloads[token] = written
                return self._json({'url': f'/api/download/{token}', 'name': written.name})
            if route == '/api/file/validate':
                if STATE.profile is None:
                    return self._error('Read a card or load a file first')
                key = data.get('key') or ''
                ok, message = svc.validate_file_content(
                    STATE.profile, key,
                    content_hex=data.get('content_hex'),
                    records_hex=data.get('records_hex'))
                return self._json({'ok': ok, 'key': key, 'message': message})
            if route == '/api/file/edit':
                if STATE.profile is None:
                    return self._error('Read a card or load a file first')
                key = data.get('key') or ''
                ok, message = svc.validate_file_content(
                    STATE.profile, key,
                    content_hex=data.get('content_hex'),
                    records_hex=data.get('records_hex'))
                if not ok:
                    return self._error(message, 400)
                svc.set_file_content(STATE.profile, key,
                                     content_hex=data.get('content_hex'),
                                     records_hex=data.get('records_hex'))
                STATE.diff = None
                STATE.log(f'Offline edit applied to {key} (not written to a card)')
                return self._json({
                    'ok': True,
                    'key': key,
                    'message': message,
                    'edited': True,
                    'edited_keys': sorted(getattr(STATE.profile, 'edited_keys', set()) or set()),
                    'profile': _profile_summary(STATE.profile),
                })
            if route == '/api/pysim':
                svc.set_pysim_path(data.get('path') or None)
                return self._json(svc.environment_status())
            return self._error('Unknown route', 404)
        except SecretLeakError as exc:
            return self._error(str(exc), 500)
        except Exception as exc:
            return self._error(str(exc), 400)

    def _meta(self) -> Dict[str, Any]:
        env = svc.environment_status()
        return {
            'token': STATE.csrf,
            'interfaces': svc.INTERFACES,
            'interface_options': svc.INTERFACE_OPTIONS,
            'depths': svc.SCAN_DEPTHS,
            'baseline_kinds': svc.BASELINE_KINDS,
            'ts48_variants': svc.ts48_variant_choices(),
            'formats': svc.FORMATS,
            'marks': MARKS,
            'environment': env,
            'demo_available': bool(env.get('demo_scan')),
            'shortcuts': {
                '/': 'Focus the search filter on the active tab',
                'Escape': 'Close the file detail drawer',
            },
        }

    def _static(self, route: str):
        name = 'index.html' if route in ('/', '') else route.lstrip('/')
        target = (WEB_DIR / name).resolve()
        if WEB_DIR not in target.parents or not target.is_file():
            return self._error('Not found', 404)
        content_type = mimetypes.guess_type(target.name)[0] or 'application/octet-stream'
        if content_type.startswith('text/') or content_type.endswith('javascript'):
            content_type += '; charset=utf-8'
        body = target.read_bytes()
        if name == 'index.html':
            # Seed the CSRF token before the first POST (meta is fetched with GET).
            marker = b'<head>'
            inject = (
                b'<head><meta name="inspector-token" content="'
                + STATE.csrf.encode('ascii')
                + b'">'
            )
            if marker in body:
                body = body.replace(marker, inject, 1)
        return self._send(200, body, content_type)


def make_server(port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def run_server(port: int = DEFAULT_PORT, open_browser: bool = True) -> None:
    server = make_server(port)
    url = f'http://127.0.0.1:{port}/'
    print(f'TS.48 eSIM Profile Inspector is running at {url} (this computer only). Press Ctrl+C to stop.')
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        shutil.rmtree(STATE.workdir, ignore_errors=True)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Browser GUI for the TS.48 eSIM Profile Inspector')
    parser.add_argument('--port', type=int, default=int(os.environ.get('INSPECTOR_PORT', DEFAULT_PORT)))
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    run_server(args.port, not args.no_browser)
