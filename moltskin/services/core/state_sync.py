"""Moltskin Chromium 环境之间的数据同步。

按分项把源环境覆盖到目标环境：

- ``cookies``：``Default/Network/Cookies`` 及便携加密快照
- ``storage``：LocalStorage、IndexedDB、OPFS（File System）、扩展数据等目录
- ``bookmarks``：``Default/Bookmarks``
- ``extensions``：扩展挂载列表（数据库）
- ``startup``：启动页与启动网址（数据库）

文件分项要求两个环境都已关闭，否则浏览器可能正在写入。同步是“覆盖”语义。
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path
import shutil
from typing import Any

from . import config, cookies as cookie_store, db, launcher

FILE_PARTS = ("cookies", "storage", "bookmarks")
SETTING_PARTS = ("extensions", "startup")
SYNC_PARTS = FILE_PARTS + SETTING_PARTS

# Chromium keeps Local/Session Storage in SQLite. The newest writes may still sit in the
# write-ahead log when the browser exits, so a database is its main file plus these sidecars.
SQLITE_SIDECARS = ("-wal", "-journal")
CHROMIUM_STORAGE_FILES = (
    "LocalStorage",
    "LocalStorage-journal",
    "LocalStorage-wal",
    "SessionStorage",
    "SessionStorage-journal",
    "SessionStorage-wal",
)
CHROMIUM_STORAGE_DIRS = (
    "Local Storage",
    "Session Storage",
    "IndexedDB",
    "File System",  # Origin Private File System (navigator.storage.getDirectory)
    "WebStorage",
    "Local Extension Settings",
    "Sync Extension Settings",
    "Managed Extension Settings",
    "Extension State",
)
CHROMIUM_EXCLUDED_SUBDIRS = frozenset(
    {"Cache", "Code Cache", "CacheStorage", "GPUCache", "ScriptCache", "blob_storage"}
)


def _copy_file(src: Path, dst: Path) -> int:
    """拷贝单个 SQLite 数据库：先清掉目标残留的 -wal/-shm/-journal，再连同源的 -wal/-journal 一起拷贝。

    目标残留的 -wal 会在下次打开时被重放到新拷贝的主文件上；源的 -wal 里可能还有未写回主文件的数据。
    """
    if not src.is_file() or src.is_symlink():
        return 0
    dst.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("-wal", "-shm", "-journal"):
        Path(str(dst) + suffix).unlink(missing_ok=True)
    shutil.copy2(src, dst)
    total = dst.stat().st_size
    for suffix in SQLITE_SIDECARS:
        side = Path(str(src) + suffix)
        if side.is_file() and not side.is_symlink():
            shutil.copy2(side, Path(str(dst) + suffix))
            total += side.stat().st_size
    return total


def _copy_tree(src: Path, dst: Path, *, excluded_names: frozenset[str] = frozenset()) -> int:
    if not src.is_dir() or src.is_symlink():
        return 0
    if dst.exists():
        shutil.rmtree(dst, ignore_errors=True)
    total = 0
    for item in src.rglob("*"):
        if item.is_symlink() or not item.is_file():
            continue
        rel = item.relative_to(src)
        if any(part in excluded_names for part in rel.parts) or rel.name == "LOCK":
            continue
        out = dst / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, out)
        total += out.stat().st_size
    return total


class StateSyncError(Exception):
    def __init__(self, code: str, message: str, status: int = 409):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def parse_parts(raw: Iterable[str]) -> list[str]:
    """Validate requested parts and return them in canonical order."""
    wanted = {str(part).strip() for part in raw if str(part).strip()}
    unknown = wanted - set(SYNC_PARTS)
    if unknown:
        raise StateSyncError("INVALID_SYNC_PARTS", f"未知的同步内容：{', '.join(sorted(unknown))}", 422)
    if not wanted:
        raise StateSyncError("INVALID_SYNC_PARTS", "请至少选择一项同步内容", 422)
    return [part for part in SYNC_PARTS if part in wanted]


def needs_stopped_source(parts: Iterable[str]) -> bool:
    return any(part in FILE_PARTS for part in parts)


def sync(
    target_dir: str | Path,
    source_dir: str | Path,
    parts: Iterable[str] = ("cookies", "storage"),
    *,
    engine: str = "chromium",
) -> dict[str, Any]:
    """Copy the file parts of ``parts`` from ``source_dir`` to ``target_dir``; other parts are ignored."""
    target = Path(target_dir)
    source = Path(source_dir)
    wanted = set(parts)
    result: dict[str, Any] = {
        "parts": sorted(wanted), "bytes": 0, "cookies": 0, "storage": False, "bookmarks": False,
    }

    if "cookies" in wanted:
        items = cookie_store.read_chromium_cookies(source)
        for item in items:
            if item.get("partitionKey") or item.get("isPartitionedAttributeSet") or item.get("originAttributes"):
                raise cookie_store.CookieImportError("此批 Cookie 含有分区、容器或第一方限制，暂不支持导入或复制")
        copied_bytes = 0
        for rel in (
            Path("Default") / "Network" / "Cookies",
            Path("Default") / "Cookies",
            Path(cookie_store.CHROMIUM_PORTABLE_FILENAME),
        ):
            src_file = source / rel
            dst_file = target / rel
            if src_file.is_file() and not src_file.is_symlink():
                copied_bytes += _copy_file(src_file, dst_file)
            else:
                dst_file.unlink(missing_ok=True)
        if items:
            cookie_store.write_chromium_cookies(target, items, mode="merge")
            result["cookies"] = len(items)
        elif copied_bytes > 0:
            result["cookies"] = 1
        result["bytes"] += copied_bytes

    if "storage" in wanted:
        total = 0
        src_default = source / "Default"
        dst_default = target / "Default"
        for fname in ("LocalStorage", "SessionStorage"):
            src_f = src_default / fname
            dst_f = dst_default / fname
            if src_f.is_file() and not src_f.is_symlink():
                total += _copy_file(src_f, dst_f)
            else:
                for suffix in ("", "-wal", "-shm", "-journal"):
                    Path(str(dst_f) + suffix).unlink(missing_ok=True)
        for name in CHROMIUM_STORAGE_DIRS:
            src_sub = src_default / name
            dst_sub = dst_default / name
            if src_sub.is_dir():
                total += _copy_tree(src_sub, dst_sub, excluded_names=CHROMIUM_EXCLUDED_SUBDIRS)
            elif dst_sub.exists():
                shutil.rmtree(dst_sub, ignore_errors=True)
        result["storage"] = total > 0
        result["bytes"] += total

    if "bookmarks" in wanted:
        src_file = source / "Default" / "Bookmarks"
        dst_file = target / "Default" / "Bookmarks"
        # Chromium falls back to Bookmarks.bak when the main file fails to load; a stale
        # backup from the target would resurrect its old bookmarks.
        Path(str(dst_file) + ".bak").unlink(missing_ok=True)
        if src_file.is_file() and not src_file.is_symlink():
            result["bytes"] += _copy_file(src_file, dst_file)
            result["bookmarks"] = True
        else:
            dst_file.unlink(missing_ok=True)
    return result


def copy_settings(conn, target_id: str, source_id: str, parts: Iterable[str]) -> dict[str, Any]:
    """Copy the database parts of ``parts``; the caller owns the transaction."""
    wanted = set(parts)
    result: dict[str, Any] = {}
    if "extensions" in wanted:
        ext_ids = [
            row["ext_id"]
            for row in conn.execute(
                "SELECT ext_id FROM profile_extensions WHERE profile_id=? ORDER BY ext_id", (source_id,)
            ).fetchall()
        ]
        conn.execute("DELETE FROM profile_extensions WHERE profile_id=?", (target_id,))
        conn.executemany(
            "INSERT INTO profile_extensions(profile_id, ext_id) VALUES (?, ?)",
            [(target_id, ext_id) for ext_id in ext_ids],
        )
        result["extensions"] = len(ext_ids)
    if "startup" in wanted:
        source = conn.execute(
            "SELECT startup_page, startup_urls FROM profiles WHERE id=?", (source_id,)
        ).fetchone()
        conn.execute(
            "UPDATE profiles SET startup_page=?, startup_urls=?, updated_at=? WHERE id=?",
            (source["startup_page"], source["startup_urls"], db.now(), target_id),
        )
        result["startup"] = True
    return result


def _profile_dir(profile_id: str) -> Path:
    with db.session() as conn:
        row = conn.execute("SELECT user_data_dir FROM profiles WHERE id=?", (profile_id,)).fetchone()
    if row is None:
        raise StateSyncError("PROFILE_NOT_FOUND", "环境不存在", 404)
    try:
        return config.stored_profile_directory(profile_id, row["user_data_dir"])
    except (ValueError, OSError) as exc:
        raise StateSyncError("INVALID_PROFILE_DIRECTORY", "环境目录异常，请检查数据目录。") from exc


def sync_pair(source_id: str, target_id: str, parts: Sequence[str]) -> dict[str, Any]:
    """Sync one target. Callers must hold reservations from ``launcher.reserve_profiles_for_data``."""
    result: dict[str, Any] = {"parts": list(parts), "bytes": 0}
    if needs_stopped_source(parts):
        result.update(sync(_profile_dir(target_id), _profile_dir(source_id), parts))
        result["parts"] = list(parts)
    setting_parts = [part for part in parts if part in SETTING_PARTS]
    if setting_parts:
        with db.session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("SELECT 1 FROM profiles WHERE id=?", (target_id,)).fetchone() is None:
                raise StateSyncError("PROFILE_NOT_FOUND", "环境不存在", 404)
            result.update(copy_settings(conn, target_id, source_id, setting_parts))
    return result


def sync_profiles(source_id: str, target_ids: Sequence[str], parts: Sequence[str]) -> list[dict[str, Any]]:
    """Sync one source into many targets and report each target separately.

    A running or busy target is skipped without affecting the others. The source stays
    reserved for the whole run when file parts are copied.
    """
    _profile_dir(source_id)
    source_reservation = [source_id] if needs_stopped_source(parts) else []
    results: list[dict[str, Any]] = []
    with launcher.reserve_profiles_for_data(source_reservation):
        for target_id in target_ids:
            try:
                if target_id == source_id:
                    raise StateSyncError("SAME_PROFILE", "不能从自己同步", 422)
                with launcher.reserve_profiles_for_data([target_id]):
                    outcome = sync_pair(source_id, target_id, parts)
            except (StateSyncError, launcher.LaunchError) as exc:
                results.append({"id": target_id, "ok": False, "code": exc.code, "message": exc.message, "status": exc.status})
                continue
            except cookie_store.CookieImportError as exc:
                results.append({"id": target_id, "ok": False, "code": "INVALID_COOKIES", "message": str(exc), "status": 422})
                continue
            except OSError as exc:
                results.append({"id": target_id, "ok": False, "code": "COPY_FAILED", "message": f"复制数据失败：{exc}", "status": 500})
                continue
            db.log("profile.sync", target_id, {"from": source_id, **outcome})
            results.append({"id": target_id, "ok": True, **outcome})
    return results


def size_of(user_data_dir: str | Path, *, engine: str = "chromium") -> dict[str, int]:
    base = Path(user_data_dir)
    cookies_bytes = 0
    for rel in (
        Path("Default") / "Network" / "Cookies",
        Path("Default") / "Cookies",
        Path(cookie_store.CHROMIUM_PORTABLE_FILENAME),
    ):
        p = base / rel
        if p.is_file() and not p.is_symlink():
            try:
                cookies_bytes += p.stat().st_size
            except OSError:
                pass
    storage_bytes = 0
    default_dir = base / "Default"
    if default_dir.is_dir():
        for fname in CHROMIUM_STORAGE_FILES:
            fp = default_dir / fname
            if fp.is_file() and not fp.is_symlink():
                try:
                    storage_bytes += fp.stat().st_size
                except OSError:
                    pass
        for name in CHROMIUM_STORAGE_DIRS:
            sub = default_dir / name
            if sub.is_dir() and not sub.is_symlink():
                for f in sub.rglob("*"):
                    if f.is_file() and not f.is_symlink():
                        if any(part in CHROMIUM_EXCLUDED_SUBDIRS for part in f.relative_to(sub).parts):
                            continue
                        try:
                            storage_bytes += f.stat().st_size
                        except OSError:
                            pass
    return {"cookies_bytes": cookies_bytes, "storage_bytes": storage_bytes}
