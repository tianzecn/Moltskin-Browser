# Security Policy

Moltskin runs a local HTTP service on `127.0.0.1` and stores browser profiles and encrypted credentials on disk.

## Reporting a vulnerability

Please report security issues privately to the maintainers before opening a public issue. Do not include live cookies, proxy credentials, vault secrets, or API tokens in reports.

## Current security model & boundaries

- **Loopback-only API & Anti-DNS-Rebinding**: The FastAPI service binds to `127.0.0.1:8765`. HTTP middleware enforces a strict `Host` allowlist (`127.0.0.1`, `localhost`, `::1`, or explicit `MOLTSKIN_ALLOWED_HOSTS`, plus private LAN IP literals only on Bearer-authenticated `/api/v1/*` requests), blocks cross-site `Origin` headers, verifies Bearer tokens in constant time (`hmac.compare_digest`), and sets `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`.
- **Filesystem permissions**: `data/api.token` is created with mode `0600` and `data/` with mode `0700` on POSIX hosts.
- **Credentials at rest (Fernet + OS Keychain / DPAPI)**:
  - Proxy passwords, vault passwords, and 2FA TOTP secrets are encrypted at rest with Fernet (`AES-128-CBC + HMAC-SHA256`, prefix `enc:v1:`) in `moltskin/services/core/secret_store.py`.
  - When `MOLTSKIN_KEY_BACKEND=auto` (default), newly created master keys are protected using **macOS Keychain** (`security` CLI) on macOS and **Windows DPAPI** (`CryptProtectData`, current-user scope) on Windows when available, so copying `data/` alone to another machine or user account does not expose the raw Fernet key.
  - Existing installations that already have a plaintext `data/proxy.key` continue to work seamlessly (backward-compatible), and headless Linux or restricted CI environments fall back to `data/proxy.key` (`0600`). You can explicitly force `MOLTSKIN_KEY_BACKEND=file` or `os` as needed.
- **Proxy credential isolation**: Proxy passwords are kept in the local proxy bridge rather than passed directly on the Chromium command line.
- **Archive & extension safety**: Backup restore and extension extraction check for path traversal, symlinks, and archive size limits.
- **Chromium upstream security maintenance**: Moltskin pins its Chromium base version and verified commit hash in `chromium/upstream.json` and defines its public security-update SLA (72h target for actively exploited 0-days, 7d for routine security minors, 8-week Extended Stable milestones) plus its semi-automated local rebase workflow (`chromium/rebase_upstream.py`) in [`chromium/UPSTREAM_SLA.md`](chromium/UPSTREAM_SLA.md).
- **No request-signing reverse engineering**: Moltskin does not reverse-engineer, reimplement, or bundle third-party platform signing bypasses (such as `a_bogus`, `x-s`, or CAPTCHA solvers). Built-in site extractors rely solely on legitimate browser navigation, isolated-world DOM reads, and passive CDP `Network` observation of responses already received by the user's own browser session.
- **Honest limitations**:
  - Live browser profile directories (`data/profiles/`) still contain active Chromium session state and cookies. Use OS full-disk encryption (FileVault / BitLocker / LUKS) and treat `data/` as sensitive.
  - Moltskin is a local-first tool and has not yet undergone an independent third-party security audit. Do not entrust high-value production accounts to it without performing your own review and backup drills.
