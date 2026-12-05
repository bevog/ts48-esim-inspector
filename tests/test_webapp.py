"""Browser GUI API: local-only access, a full load/compare/export round trip, no secrets."""

import http.client
import json
import time

from tests.synthetic import FAKE_SECRET, build_profile


def request(port, method, path, body=None, headers=None, host='127.0.0.1'):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=30)
    head = {'Host': f'{host}:{port}'}
    head.update(headers or {})
    if isinstance(body, (dict, list)):
        body = json.dumps(body).encode()
        head.setdefault('Content-Type', 'application/json')
    conn.request(method, path, body=body, headers=head)
    response = conn.getresponse()
    data = response.read()
    conn.close()
    return response.status, data, dict(response.getheaders())


def post(port, path, body=None, **kwargs):
    headers = {'X-Inspector': '1'}
    headers.update(kwargs.pop('headers', {}))
    return request(port, 'POST', path, body if body is not None else {}, headers=headers, **kwargs)


def wait_job(port):
    for _ in range(600):
        status, data, _ = request(port, 'GET', '/api/job')
        job = json.loads(data)
        if job['state'] != 'running':
            return job
        time.sleep(0.05)
    raise AssertionError('job did not finish')


def saved_scan(tmp_path):
    """The synthetic profile as a JSON dump, the format a saved scan uses."""
    profile = build_profile()
    records = [dict(rec) for rec in profile.file_records]
    path = tmp_path / 'scan.json'
    path.write_text(json.dumps({'complete': True, 'applications': profile.applications, 'files': records}))
    return path


def test_static_page_and_meta(server):
    status, data, headers = request(server, 'GET', '/')
    assert status == 200 and b'TS.48 eSIM Profile Inspector' in data
    assert b'Try sample profile' in data
    assert 'default-src' in headers['Content-Security-Policy']
    meta = json.loads(request(server, 'GET', '/api/meta')[1])
    assert set(meta['interfaces']) == {'pcsc', 'at', 'spi', 'i2c', 'i3c', 'simulated'}
    assert set(meta['formats']) == {'md', 'json', 'xlsx', 'csv', 'docx', 'pptx'}
    assert meta['demo_available'] is True
    assert meta['environment']['demo_scan'] is True


def test_foreign_host_is_refused(server):
    assert request(server, 'GET', '/api/meta', host='evil.example')[0] == 403


def test_post_without_inspector_header_is_refused(server):
    status, _, _ = request(server, 'POST', '/api/cancel', {})
    assert status == 403


def test_path_traversal_is_refused(server):
    assert request(server, 'GET', '/../webapp.py')[0] == 404


def test_simulated_scan_compare_and_export(server, tmp_path):
    source = saved_scan(tmp_path)
    status, data, _ = post(server, '/api/upload', source.read_bytes(), headers={'X-Filename': 'scan.json'})
    token = json.loads(data)['upload']
    status, _, _ = post(server, '/api/scan', {
        'kind': 'simulated', 'upload': token, 'depth': 'full', 'include_euicc': False, 'pin': '1234',
        'baseline': {'kind': 'file', 'path': str(source)}})
    assert status == 200
    job = wait_job(server)
    assert job['state'] == 'done', job
    assert '1234' not in json.dumps(job)

    result = json.loads(request(server, 'GET', '/api/result')[1])
    assert result['verdict'] == 'MATCH'
    profile = json.loads(request(server, 'GET', '/api/profile')[1])
    assert any(row['Path'] == 'ADF.USIM/6FC5' for row in profile['files'])
    assert FAKE_SECRET not in json.dumps(profile)

    detail = json.loads(request(server, 'GET', '/api/file?key=ADF.USIM/6F08')[1])
    assert FAKE_SECRET not in json.dumps(detail)
    pnn = json.loads(request(server, 'GET', '/api/file?key=ADF.USIM/6FC5')[1])
    assert pnn['records_hex'] == ['FF' * 20] * 5

    for fmt in ('md', 'xlsx', 'csv'):
        status, data, _ = post(server, '/api/export', {'format': fmt})
        assert status == 200
        url = json.loads(data)['url']
        status, payload, headers = request(server, 'GET', url)
        assert status == 200 and payload
        assert FAKE_SECRET.encode() not in payload
        assert 'attachment' in headers['Content-Disposition']


def test_compare_again_against_summary_is_not_a_match(server):
    status, data, _ = post(server, '/api/compare', {'baseline': {'kind': 'ts48', 'variant': 'summary'}})
    assert status == 200
    assert json.loads(data)['verdict'] != 'MATCH'


def test_demo_endpoint_loads_bundled_sample(server):
    status, data, _ = post(server, '/api/demo', {'baseline': {'kind': 'ts48', 'variant': 'summary'}})
    assert status == 200, data
    job = wait_job(server)
    assert job['state'] == 'done', job
    profile = json.loads(request(server, 'GET', '/api/profile')[1])
    assert profile.get('source')
    assert FAKE_SECRET not in json.dumps(profile) + json.dumps(job)
    result = json.loads(request(server, 'GET', '/api/result')[1])
    assert result['verdict'] != 'MATCH'
    assert result['rows']


def test_save_scan_download_has_no_secrets(server):
    status, data, _ = post(server, '/api/save-scan', {})
    assert status == 200, data
    payload = json.loads(data)
    status, body, headers = request(server, 'GET', payload['url'])
    assert status == 200 and body
    assert 'attachment' in headers['Content-Disposition']
    assert FAKE_SECRET.encode() not in body
    scan = json.loads(body)
    assert scan.get('format') == 'esim-profile-inspector/1'
    assert scan.get('records')


def test_file_edit_api_updates_content(server, tmp_path):
    source = saved_scan(tmp_path)
    status, data, _ = post(server, '/api/upload', source.read_bytes(), headers={'X-Filename': 'scan.json'})
    token = json.loads(data)['upload']
    post(server, '/api/scan', {
        'kind': 'simulated', 'upload': token, 'depth': 'catalog', 'include_euicc': False,
        'baseline': {'kind': 'none'}})
    wait_job(server)
    status, data, _ = post(server, '/api/file/validate', {'key': 'ADF.USIM/6F3E', 'content_hex': 'ZZ'})
    assert status == 200
    assert json.loads(data)['ok'] is False
    status, data, _ = post(server, '/api/file/edit', {'key': 'ADF.USIM/6F3E', 'content_hex': 'BEEF'})
    assert status == 200, data
    payload = json.loads(data)
    assert payload['ok'] is True
    assert payload['profile']['edited'] is True
    assert 'ADF.USIM/6F3E' in payload['edited_keys']
    assert any(row['Path'] == 'ADF.USIM/6F3E' and row.get('Edited') for row in payload['profile']['files'])
    detail = json.loads(request(server, 'GET', '/api/file?key=ADF.USIM/6F3E')[1])
    assert detail['content_hex'] == 'BEEF'
    assert detail['edit']['editable'] is True
    assert detail['edited'] is True
    status, data, _ = post(server, '/api/file/edit', {'key': 'ADF.USIM/6F08', 'content_hex': '00' * 17})
    assert status == 400
