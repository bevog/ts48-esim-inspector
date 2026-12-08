#!/usr/bin/env python3
"""Capture browser GUI screenshots for PR documentation (visual only)."""

from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

from src.baseline import serialize_profile
from tests.synthetic import build_profile

PORT = 48148
BASE = f'http://127.0.0.1:{PORT}'
OUT = Path('/opt/cursor/artifacts')
OUT.mkdir(parents=True, exist_ok=True)


def api(path: str, body=None):
    data = None
    headers = {'Host': f'127.0.0.1:{PORT}', 'X-Inspector': '1'}
    if body is not None:
        data = json.dumps(body).encode()
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method='POST' if body is not None else 'GET')
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode())


def upload_profile() -> str:
    payload = json.dumps(serialize_profile(build_profile())).encode()
    req = urllib.request.Request(
        BASE + '/api/upload',
        data=payload,
        headers={
            'Host': f'127.0.0.1:{PORT}',
            'X-Inspector': '1',
            'X-Filename': 'synthetic.json',
            'Content-Type': 'application/octet-stream',
        },
        method='POST',
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode())['upload']


def wait_job():
    for _ in range(200):
        job = api('/api/job')
        if job.get('state') != 'running':
            return job
        time.sleep(0.1)
    raise RuntimeError('job timeout')


def main():
    token = upload_profile()
    api('/api/scan', {
        'kind': 'simulated',
        'upload': token,
        'depth': 'catalog',
        'include_euicc': False,
        'baseline': {'kind': 'ts48', 'variant': 'summary'},
    })
    job = wait_job()
    if job.get('state') == 'error':
        raise RuntimeError(job.get('error'))

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 1440, 'height': 900})
        page.goto(BASE + '/', wait_until='networkidle')
        page.wait_for_timeout(800)
        page.screenshot(path=str(OUT / 'browser-overview.png'), full_page=False)

        page.click('.tab[data-tab="files"]')
        page.wait_for_timeout(300)
        row = page.query_selector('#files-table tbody tr:nth-child(2)') or page.query_selector('#files-table tbody tr')
        if row:
            row.click()
            page.wait_for_timeout(450)
            page.screenshot(path=str(OUT / 'browser-file-detail.png'), full_page=False)
            page.click('#drawer-close')
            page.wait_for_timeout(250)
        page.screenshot(path=str(OUT / 'browser-files.png'), full_page=False)

        page.click('.tab[data-tab="compare"]')
        page.wait_for_timeout(250)
        crow = page.query_selector('#compare-table tbody tr')
        if crow:
            crow.click()
            page.wait_for_timeout(400)
            page.click('#drawer-close')
            page.wait_for_timeout(200)
        page.screenshot(path=str(OUT / 'browser-compare.png'), full_page=False)
        browser.close()

    for name in ('browser-overview.png', 'browser-files.png', 'browser-file-detail.png', 'browser-compare.png'):
        path = OUT / name
        print(f'{path} exists={path.exists()} size={path.stat().st_size if path.exists() else 0}')


if __name__ == '__main__':
    main()
