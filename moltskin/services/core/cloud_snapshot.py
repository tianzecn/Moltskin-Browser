"""Pack a profile into a portable snapshot for account sync, and apply one to a profile.

A snapshot is a gzip tar with:

``profile.json``
    The profile configuration in the profile export format plus its extensions.
    It also lists the tabs that were open (see ``open_tabs``).
``cookies.json``
    Cookies as plain records. Chromium's cookie database is encrypted with a key held by
    the operating system of the machine that wrote it, so the files are not portable;
    the records are written back through ``cookies.write_chromium_cookies`` instead.
``credentials.json``
    The profile's account login and the vault entries bound to it (see ``profile_credentials``).
``data/<path>``
    The same browser state files a full backup keeps (Local/Session Storage, IndexedDB,
    the Origin Private File System, extension storage, preferences), plus bookmarks and browsing history. SQLite databases
    travel with their ``-wal``/``-journal`` files, which may hold the last writes.
``extensions/<id>/<path>``
    The unpacked extensions assigned to the profile.

The whole snapshot is encrypted on this device before upload (see ``sync_crypto``).

``FORMAT`` is written to the manifest and to the encrypted listing metadata. Bump it when a
snapshot gains content an older version would reject or silently drop: a version that meets
a newer format then says so before downloading (from the metadata) or before extracting
anything else (the manifest is the first member), instead of failing on an unknown file.
Additions every reader since the last bump handles (optional members, manifest keys) keep it.
Every earlier format must stay readable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tarfile
from typing import Any, BinaryIO

from . import backup, config, cookies, db, extensions, open_tabs, profile_credentials
from .state_sync import SQLITE_SIDECARS

FORMAT = 1
DIGEST_VERSION = 2
MANIFEST = "profile.json"
COOKIES = "cookies.json"
CREDENTIALS = "credentials.json"
DATA_PREFIX = "data/"
EXTENSIONS_PREFIX = "extensions/"
MAX_MEMBERS = backup.MAX_BACKUP_MEMBERS
MAX_UNPACKED_BYTES = backup.MAX_BACKUP_UNCOMPRESSED
MAX_JSON_BYTES = 64 * 1024 * 1024

EXTENSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
BOOKMARKS = "Default/Bookmarks"
HISTORY = "Default/History"
# Files a snapshot carries beyond what a backup keeps. Bookmarks are written atomically and
# History is a SQLite database, consistent once the browser has stopped together with its sidecars.
EXTRA_FILES = (BOOKMARKS, HISTORY, *(HISTORY + suffix for suffix in SQLITE_SIDECARS))
# Root files describe this installation (and hold the OS-protected cookie key on Windows),
# and the cookie files only decrypt on the machine that wrote them; cookies travel as records.
NOT_PORTABLE = frozenset((
    "Last Version",
    "Local State",
    cookies.CHROMIUM_PORTABLE_FILENAME,
    cookies.PENDING_SESSION_FILENAME,
    "Default/Cookies",
    "Default/Cookies-journal",
    "Default/Network/Cookies",
    "Default/Network/Cookies-journal",
))


class SnapshotError(ValueError):
    """The snapshot is malformed, too large, or contains paths outside what a snapshot may hold."""


class SnapshotTooNew(SnapshotError):
    """Written by a newer Moltskin in a format this version cannot read."""


TOO_NEW_MESSAGE = "这个环境由更新版本的 Moltskin 上传，请升级 Moltskin 后再下载"


def too_new(value: Any) -> bool:
    """Whether a snapshot format (from the manifest or the listing metadata) is newer than this version reads."""
    return isinstance(value, int) and not isinstance(value, bool) and value > FORMAT


def _check_format(manifest: Any) -> None:
    if not isinstance(manifest, dict):
        raise SnapshotError("快照中的环境配置格式不正确")
    value = manifest.get("format")
    if too_new(value):
        raise SnapshotTooNew(TOO_NEW_MESSAGE)
    # Every earlier format stays readable, so a device that upgrades first keeps syncing.
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise SnapshotError("快照格式版本不受支持")


def _portable_files(profile_dir: Path) -> list[tuple[Path, str]]:
    files = [(path, rel) for path, rel in backup.iter_chromium_state_files(profile_dir) if rel not in NOT_PORTABLE]
    return files + _extra_files(profile_dir)


def _extra_files(profile_dir: Path) -> list[tuple[Path, str]]:
    found = []
    for rel in EXTRA_FILES:
        path = profile_dir.joinpath(*rel.split("/"))
        if path.is_file() and not path.is_symlink():
            found.append((path, rel))
    return found


def _portable_cookies(profile_dir: Path) -> tuple[list[dict[str, Any]], int]:
    """Stored and pending session cookies, minus partitioned ones Moltskin cannot write back."""
    merged: dict[tuple[str, str, str], dict[str, Any]] = {}
    skipped = 0
    for item in [*cookies.read_chromium_cookies(profile_dir), *cookies.read_pending_session_cookies(profile_dir)]:
        if item.get("partitionKey") or item.get("isPartitionedAttributeSet") or item.get("originAttributes"):
            skipped += 1
            continue
        merged[(item["domain"], item["path"], item["name"])] = item
    return list(merged.values()), skipped


def _profile_extensions(profile_id: str) -> list[dict[str, Any]]:
    with db.session() as conn:
        rows = conn.execute(
            "SELECT e.id, e.name, e.version, e.description, e.filename, e.size, e.enabled FROM profile_extensions pe "
            "JOIN extensions e ON e.id = pe.ext_id WHERE pe.profile_id=? ORDER BY e.id",
            (profile_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def _digest_files(profile_dir: Path) -> dict[str, Path]:
    files = dict((rel, path) for path, rel in backup.iter_chromium_state_files(profile_dir))
    files.update((rel, path) for path, rel in _extra_files(profile_dir))
    return files


def state_digest(profile_id: str, profile_dir: Path) -> str:
    """Fingerprint of everything a snapshot is built from (file sizes and times, extensions, vault).

    Comparing it with the one taken at the last sync tells whether the profile changed while
    its browser was closed, e.g. by a cookie import or copying state from another profile.
    It starts with ``DIGEST_VERSION``; bump that whenever what the digest covers changes, so
    a digest recorded by another version is never mistaken for a local change.
    """
    digest = hashlib.sha256()
    files = _digest_files(profile_dir)
    for rel in sorted(files):
        try:
            stat = files[rel].stat()
        except FileNotFoundError:
            continue  # removed while walking
        digest.update(f"{rel}\0{stat.st_size}\0{stat.st_mtime_ns}\n".encode())
    for ext in _profile_extensions(profile_id):
        digest.update(f"ext\0{ext['id']}\0{ext['version']}\0{ext['enabled']}\n".encode())
    for line in profile_credentials.digest_lines(profile_id):
        digest.update(f"{line}\n".encode())
    return f"{DIGEST_VERSION}:{digest.hexdigest()}"


def same_digest_version(recorded: str, current: str) -> bool:
    """Whether two digests cover the same things (older versions wrote a bare hex digest)."""
    return recorded.partition(":")[0] == current.partition(":")[0] and ":" in recorded


def changed_since(profile_id: str, profile_dir: Path, since: str) -> bool:
    """Whether a file a snapshot is built from, or a bound vault entry, was modified after ``since``.

    Coarser than the digest (deleted files and extension assignments go unnoticed); it is
    only used for a digest recorded by an older version, which cannot be compared.
    """
    cutoff = datetime.fromisoformat(since).timestamp()
    for path in _digest_files(profile_dir).values():
        try:
            if path.stat().st_mtime > cutoff:
                return True
        except FileNotFoundError:
            continue  # removed while walking
    return profile_credentials.last_change(profile_id) > since


def _add_bytes(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mode = 0o600
    tar.addfile(info, io.BytesIO(data))


def pack(profile_id: str, profile_dir: Path, profile: dict[str, Any], host_os: str, out: BinaryIO) -> dict[str, Any]:
    """Write the snapshot of a stopped profile to ``out``; returns counts for the result message."""
    ext_rows = _profile_extensions(profile_id)
    items, skipped_cookies = _portable_cookies(profile_dir)
    tabs = open_tabs.saved(profile_id)
    credentials = profile_credentials.export(profile_id)
    manifest = {
        "format": FORMAT,
        "os": host_os,
        "profile": profile,
        "extensions": [row for row in ext_rows if extensions.addon_dir(row["id"]).is_dir()],
        "tabs": tabs,
    }
    files = _portable_files(profile_dir)
    with tarfile.open(fileobj=out, mode="w|gz", format=tarfile.PAX_FORMAT) as tar:
        _add_bytes(tar, MANIFEST, json.dumps(manifest, ensure_ascii=False).encode("utf-8"))
        _add_bytes(tar, COOKIES, json.dumps(items, ensure_ascii=False).encode("utf-8"))
        _add_bytes(tar, CREDENTIALS, json.dumps(credentials, ensure_ascii=False).encode("utf-8"))
        for path, rel in files:
            tar.add(path, arcname=DATA_PREFIX + rel, recursive=False)
        for row in manifest["extensions"]:
            root = extensions.addon_dir(row["id"])
            for item in sorted(root.rglob("*")):
                if item.is_file() and not item.is_symlink():
                    tar.add(item, arcname=f"{EXTENSIONS_PREFIX}{row['id']}/{item.relative_to(root).as_posix()}",
                            recursive=False)
    return {
        "files": len(files),
        "cookies": len(items),
        "skipped_cookies": skipped_cookies,
        "extensions": len(manifest["extensions"]),
        "tabs": len(tabs),
        "vault_items": len(credentials["vault"]),
    }


@dataclass
class Snapshot:
    """A snapshot unpacked into ``root`` and checked; nothing has been applied yet."""

    root: Path
    manifest: dict[str, Any]
    cookies: list[dict[str, Any]]
    data_files: list[str] = field(default_factory=list)
    # None for snapshots from versions that did not carry logins; those leave them untouched.
    credentials: dict[str, Any] | None = None

    @property
    def os(self) -> str:
        return str(self.manifest.get("os") or "")

    @property
    def profile(self) -> dict[str, Any]:
        return self.manifest["profile"]

    @property
    def extensions(self) -> list[dict[str, Any]]:
        return self.manifest["extensions"]

    @property
    def tabs(self) -> list[dict[str, str]] | None:
        """None for snapshots from versions that did not record tabs."""
        return open_tabs.clean(self.manifest["tabs"]) if "tabs" in self.manifest else None


def _member_target(name: str) -> tuple[str, str]:
    """Classify a member name, rejecting anything a snapshot may not contain."""
    path = PurePosixPath(name)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts) or "\\" in name:
        raise SnapshotError(f"快照包含不安全的路径：{name}")
    if name in (MANIFEST, COOKIES, CREDENTIALS):
        return "json", name
    if name.startswith(DATA_PREFIX):
        rel = name[len(DATA_PREFIX):]
        if rel in NOT_PORTABLE or not (rel in EXTRA_FILES or backup.is_allowed_chromium_restore_rel(rel)):
            raise SnapshotError(f"快照包含不允许恢复的文件：{rel}")
        return "data", rel
    if name.startswith(EXTENSIONS_PREFIX):
        ext_id, _, rest = name[len(EXTENSIONS_PREFIX):].partition("/")
        if not EXTENSION_ID_RE.match(ext_id) or not rest:
            raise SnapshotError(f"快照中的扩展路径不合法：{name}")
        return "extension", name[len(EXTENSIONS_PREFIX):]
    raise SnapshotError(f"快照包含未知内容：{name}")


def unpack(source: Path, root: Path) -> Snapshot:
    """Extract ``source`` into the empty directory ``root`` and validate it."""
    total = 0
    members = 0
    data_files: list[str] = []
    try:
        with tarfile.open(source, mode="r|gz") as tar:
            for member in tar:
                members += 1
                if members > MAX_MEMBERS:
                    raise SnapshotError("快照包含的文件过多")
                if not member.isreg():
                    raise SnapshotError(f"快照包含非普通文件：{member.name}")
                kind, rel = _member_target(member.name)
                total += member.size
                if total > MAX_UNPACKED_BYTES or (kind == "json" and member.size > MAX_JSON_BYTES):
                    raise SnapshotError("快照解压后过大")
                target = root / kind / rel
                target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                handle = tar.extractfile(member)
                if handle is None:
                    raise SnapshotError(f"无法读取快照中的文件：{member.name}")
                with handle, target.open("xb") as dst:
                    shutil.copyfileobj(handle, dst, 1024 * 1024)
                if kind == "data":
                    data_files.append(rel)
                if kind == "json" and rel == MANIFEST:
                    # A newer format may hold members this version does not know; say so first.
                    try:
                        early = json.loads(target.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        early = None  # reported below with the other manifest checks
                    if isinstance(early, dict):
                        _check_format(early)
    except (tarfile.TarError, EOFError, OSError) as exc:
        if isinstance(exc, FileExistsError):
            raise SnapshotError("快照包含重复的文件") from exc
        raise SnapshotError(f"快照无法解开：{exc}") from exc

    try:
        manifest = json.loads((root / "json" / MANIFEST).read_text(encoding="utf-8"))
        cookie_items = json.loads((root / "json" / COOKIES).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SnapshotError("快照缺少环境配置或 Cookie 清单") from exc
    _check_format(manifest)
    if not isinstance(manifest.get("profile"), dict) or not isinstance(cookie_items, list):
        raise SnapshotError("快照中的环境配置格式不正确")
    ext_rows = manifest.get("extensions")
    if not isinstance(ext_rows, list) or any(
        not isinstance(row, dict) or not EXTENSION_ID_RE.match(str(row.get("id") or "")) for row in ext_rows
    ):
        raise SnapshotError("快照中的扩展列表格式不正确")
    for row in ext_rows:
        if not (root / "extension" / row["id"] / "manifest.json").is_file():
            raise SnapshotError(f"快照缺少扩展「{row.get('name') or row['id']}」的文件")
    credentials = None
    credentials_path = root / "json" / CREDENTIALS
    if credentials_path.is_file():
        try:
            raw = json.loads(credentials_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise SnapshotError("快照中的账号凭证无法读取") from exc
        try:
            credentials = profile_credentials.validate(raw)
        except ValueError as exc:
            raise SnapshotError(str(exc)) from exc
    return Snapshot(root=root, manifest=manifest, cookies=cookie_items, data_files=data_files, credentials=credentials)


def apply(snapshot: Snapshot, profile_id: str, profile_dir: Path) -> dict[str, Any]:
    """Replace the profile's portable browser state, cookies and extensions with the snapshot's.

    The caller holds the profile's data reservation, so the browser is not running.
    """
    # Cookies go first: malformed records are rejected before any file is replaced.
    written = cookies.write_chromium_cookies(profile_dir, snapshot.cookies, mode="replace")
    for path, _rel in _portable_files(profile_dir):
        # A leftover write-ahead log would be replayed onto the snapshot's database of the same name.
        for leftover in (path, *(Path(f"{path}{suffix}") for suffix in ("-wal", "-shm", "-journal"))):
            leftover.unlink(missing_ok=True)
    (profile_dir / "Default" / "Bookmarks.bak").unlink(missing_ok=True)
    for rel in snapshot.data_files:
        target = profile_dir.joinpath(*rel.split("/"))
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.replace(snapshot.root / "data" / rel, target)
    installed = _apply_extensions(snapshot, profile_id)
    result = {"files": len(snapshot.data_files), "cookies": written["applied"], "extensions_installed": installed}
    if snapshot.credentials is not None:
        result["vault_items"] = profile_credentials.apply(profile_id, snapshot.credentials)
    if snapshot.tabs is not None:
        open_tabs.received(profile_id, snapshot.tabs)
        result["tabs"] = len(snapshot.tabs)
    return result


def _apply_extensions(snapshot: Snapshot, profile_id: str) -> int:
    """Install extensions this machine does not have yet, then assign exactly the snapshot's set."""
    installed = 0
    with db.session() as conn:
        known = {row["id"] for row in conn.execute("SELECT id FROM extensions").fetchall()}
    for row in snapshot.extensions:
        if row["id"] in known:
            continue
        target = extensions.addon_dir(row["id"])
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(snapshot.root / "extension" / row["id"], target)
        with db.session() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO extensions(id, name, version, description, filename, size, enabled, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (row["id"], str(row.get("name") or row["id"])[:80], str(row.get("version") or "")[:40],
                 str(row.get("description") or "")[:200], str(row.get("filename") or "")[:200],
                 int(row.get("size") or 0), int(bool(row.get("enabled", True))), db.now()),
            )
        installed += 1
    with db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM profile_extensions WHERE profile_id=?", (profile_id,))
        conn.executemany(
            "INSERT INTO profile_extensions(profile_id, ext_id) VALUES (?, ?)",
            [(profile_id, row["id"]) for row in snapshot.extensions],
        )
    return installed


def staging_dir() -> Path:
    """A private scratch directory on the data volume, so applying files is a rename."""
    path = config.DATA_DIR / "tmp"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path
