# Contributing

Thanks for helping improve the TS.48 eSIM Profile Inspector.

## Development setup

```bash
git clone https://github.com/bevog/ts48-esim-inspector.git
cd ts48-esim-inspector
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
# Optional PC/SC support (needs libpcsclite on Linux):
# pip install -e ".[pcsc]"
```

From a checkout you can also run without installing:

```bash
pip install -r requirements-dev.txt
python -m src.cli --help
python -m pytest
```

## Pull requests

1. Branch from `main`.
2. Keep changes focused; include or update tests under `tests/`.
3. Run `python -m pytest` locally (CI runs the same on Python 3.9–3.12).
4. Do not commit customer profile dumps, PINs, or secrets.
5. Prefer `python -m src.cli …` examples in docs so they work from a source tree.

## Project layout

- `src/` — application package (`cli`, `webapp`, `app_service`, transports, …)
- `reference_data/` — bundled TS.48 summary (also packaged under `src/reference_data/`)
- `tests/` — pytest suite (offline; optional package tests skip without `TS48_PACKAGE` / `PYSIM_PATH`)
- `docs/` — user manual

## Code of conduct

Please follow [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Be respectful in issues and reviews; harassment or abusive behavior is not welcome.
