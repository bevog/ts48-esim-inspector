# Security policy

## Scope

The TS.48 eSIM Profile Inspector is a **local, read-only** tool. It never writes to a card. It is meant to run on an engineer’s machine, not as a multi-user internet service.

## Reporting a vulnerability

Please open a [private security advisory](https://github.com/bevog/ts48-esim-inspector/security/advisories/new) on GitHub, or email the maintainer via the address on the GitHub profile. Do not file a public issue for secrets-handling or remote-attack bugs.

Include: affected version/commit, impact, and a minimal reproduction. Do **not** attach live profile dumps that contain Ki, OPc, ADM, PIN, or PUK.

## Hardening already in place

- Card APDUs are allow-listed (SELECT / READ / STATUS / channel open-close / VERIFY PIN / read-only ES10 payloads only).
- Secrets are redacted in displays and exports; exports are scanned for leaks before they are kept.
- The browser GUI binds to `127.0.0.1` only, checks the `Host` header, and requires a per-session `X-Inspector` token on every POST.
- Explicit filesystem paths from the browser are limited to the session workdir, current directory, home, and the system temp directory (override with `INSPECTOR_ALLOW_ANY_PATH=1` only when you trust the local session).

## Operator caveats

- **Transport plugins** (`module:Class` or `file.py:Class`) load and execute local code. They are **disabled by default**; set `INSPECTOR_ALLOW_PLUGINS=1` only for plug-ins you trust. Do not point the browser UI at untrusted plugin paths.
- **`PYSIM_PATH` / `--pysim-path`** adds that folder to `sys.path`. Point it only at a pySim checkout you trust.
- Running the browser GUI and then browsing untrusted sites on the same machine is the residual local threat model; keep the token confidential to that session.
