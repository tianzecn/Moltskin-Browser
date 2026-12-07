# Contributing to Moltskin

Thanks for contributing! Moltskin is a local-first desktop multi-profile browser workspace built around a pinned, custom-patched Chromium engine (`chromium/patches/0001`–`0010`), a local FastAPI control service (`moltskin/`), and a zero-build web panel (`web/`).

## Development setup

```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.txt
uv run uvicorn moltskin.services.core.main:app --host 127.0.0.1 --port 8765
```

Open <http://127.0.0.1:8765>. Interactive API docs: <http://127.0.0.1:8765/docs>.

To build the custom Chromium engine from source, see:
- macOS / Linux: [chromium/README.md](chromium/README.md) & [chromium/build_linux.py](chromium/build_linux.py)
- Windows x64: [WINDOWS_AGENT_GUIDE.md](WINDOWS_AGENT_GUIDE.md) & [chromium/build_windows.py](chromium/build_windows.py)

## Tests & lint gates (required before every PR)

```bash
# Lint gate (must match .github/workflows/ci.yml)
uv tool run ruff check --select E9,F chromium moltskin tests

# Core Python test suite
uv run pytest -q
```

## Pull requests

- Keep changes scoped to one concern per PR.
- Add or update unit/integration tests whenever behavior changes.
- Keep `README.md`, `docs/i18n/README.zh-CN.md`, and `chromium/fingerprint-coverage.md` accurate — describe technical mechanisms and verified scope rather than making unverified outcome guarantees.
- Never commit build outputs (`dist/`, `out/`, `*.exe`, `*.apk`), local profile data (`data/`), proxy credentials, or API keys.

## Code style

- Python 3.10+ typing with `from __future__ import annotations`.
- Keep runtime dependencies minimal and cross-platform (`platforms/macos.py`, `platforms/windows.py`, `platforms/posix.py`).
- Desktop panel UI (`web/`): plain HTML/CSS/JS, zero build step.
- Never log proxy passwords, vault secrets, cookies, or API tokens.
