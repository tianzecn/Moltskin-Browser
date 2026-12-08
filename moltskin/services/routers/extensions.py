"""浏览器扩展管理与环境挂载 API 路由。"""

from __future__ import annotations

import base64
import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException

from ..core import db, extensions, launcher, team_access
from .common import get_profile_basic, new_id

router = APIRouter(tags=["extensions"])


def _serialize_extension(row: sqlite3.Row) -> dict[str, Any]:
    meta = extensions.metadata(row["id"], row["filename"])
    return {
        "id": row["id"],
        "name": row["name"],
        "version": row["version"],
        "description": row["description"],
        "filename": row["filename"],
        "size": row["size"],
        "enabled": bool(row["enabled"]),
        "created_at": row["created_at"],
        "icon": extensions.icon_data_url(row["id"]),
        "profiles": row["profiles"] if "profiles" in row.keys() else 0,
        **meta,
    }


@router.get("/api/v1/extensions")
def list_extensions():
    with db.session() as conn:
        rows = conn.execute(
            "SELECT e.*, (SELECT COUNT(*) FROM profile_extensions pe WHERE pe.ext_id = e.id) AS profiles "
            "FROM extensions e ORDER BY e.created_at DESC"
        ).fetchall()
        pe_rows = conn.execute("SELECT ext_id, profile_id FROM profile_extensions").fetchall()
    by_ext: dict[str, list[str]] = {}
    for pr in pe_rows:
        by_ext.setdefault(pr["ext_id"], []).append(pr["profile_id"])
    return {
        "data": [
            {**_serialize_extension(row), "profile_ids": by_ext.get(row["id"], [])}
            for row in rows
        ]
    }


@router.post("/api/v1/extensions", status_code=201)
def upload_extension(payload: dict[str, Any]):
    filename = str(payload.get("filename") or "extension.zip")
    content = payload.get("content") or payload.get("content_base64")
    if not content:
        raise HTTPException(422, detail={"code": "EMPTY_FILE", "message": "没有文件内容"})
    try:
        archive = base64.b64decode(content.split(",")[-1])
    except Exception:  # noqa: BLE001
        raise HTTPException(422, detail={"code": "BAD_BASE64", "message": "文件内容无法解码"})
    ext_id = new_id("ext")
    try:
        info = extensions.install(ext_id, archive, filename)
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "BAD_EXTENSION", "message": str(exc)})
    ts = db.now()
    with db.session() as conn:
        conn.execute(
            "INSERT INTO extensions(id, name, version, description, filename, size, enabled, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
            (ext_id, info["name"], info["version"], info["description"], filename,
             extensions.size_of(ext_id), ts),
        )
    db.log("extension.upload", ext_id, {"name": info["name"]})
    with db.session() as conn:
        row = conn.execute("SELECT * FROM extensions WHERE id=?", (ext_id,)).fetchone()
    return {"data": _serialize_extension(row)}


@router.patch("/api/v1/extensions/{ext_id}")
def update_extension(ext_id: str, payload: dict[str, Any]):
    if "enabled" in payload:
        with db.session() as conn:
            conn.execute(
                "UPDATE extensions SET enabled=? WHERE id=?",
                (1 if payload["enabled"] else 0, ext_id),
            )
    return {"data": {"id": ext_id}}


@router.delete("/api/v1/extensions/{ext_id}")
def delete_extension(ext_id: str):
    extensions.remove(ext_id)
    with db.session() as conn:
        conn.execute("DELETE FROM profile_extensions WHERE ext_id=?", (ext_id,))
        conn.execute("DELETE FROM extensions WHERE id=?", (ext_id,))
    db.log("extension.delete", ext_id, {})
    return {"data": {"id": ext_id, "deleted": True}}


@router.put("/api/v1/extensions/{ext_id}/profiles")
def assign_extension_profiles(ext_id: str, payload: dict[str, Any]):
    """Non-destructively set which browser profiles mount `ext_id`, preserving other extensions."""
    raw_ids = [str(x).strip() for x in (payload.get("profile_ids") or []) if str(x).strip()]
    with db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        ext_row = conn.execute("SELECT id, name FROM extensions WHERE id=?", (ext_id,)).fetchone()
        if ext_row is None:
            raise HTTPException(404, detail={"code": "EXTENSION_NOT_FOUND", "message": "扩展不存在"})
        prev_ids = {
            r["profile_id"]
            for r in conn.execute("SELECT profile_id FROM profile_extensions WHERE ext_id=?", (ext_id,)).fetchall()
        }
        valid_rows = (
            conn.execute(
                f"SELECT id, status FROM profiles WHERE id IN ({','.join('?' for _ in raw_ids)})", raw_ids
            ).fetchall()
            if raw_ids
            else []
        )
        valid_ids = {r["id"] for r in valid_rows}
        changed_ids = prev_ids ^ valid_ids
        running_affected = 0
        if changed_ids:
            running_affected = conn.execute(
                f"SELECT COUNT(*) FROM profiles WHERE status='running' AND id IN ({','.join('?' for _ in changed_ids)})",
                tuple(changed_ids),
            ).fetchone()[0]
        conn.execute("DELETE FROM profile_extensions WHERE ext_id=?", (ext_id,))
        for pid in sorted(valid_ids):
            conn.execute(
                "INSERT INTO profile_extensions(profile_id, ext_id) VALUES (?, ?)",
                (pid, ext_id),
            )
    db.log("extension.assign", ext_id, {"count": len(valid_ids)})
    return {
        "data": {
            "ext_id": ext_id,
            "profile_ids": sorted(valid_ids),
            "running_affected": int(running_affected),
        }
    }


@router.get("/api/v1/profiles/{profile_id}/extensions")
def profile_extensions(profile_id: str):
    get_profile_basic(profile_id)
    with db.session() as conn:
        ids = [
            row["ext_id"]
            for row in conn.execute(
                "SELECT ext_id FROM profile_extensions WHERE profile_id=?", (profile_id,)
            ).fetchall()
        ]
    return {"data": {"ids": ids}}


@router.put("/api/v1/profiles/{profile_id}/extensions")
def set_profile_extensions(profile_id: str, payload: dict[str, Any]):
    team_access.require_editable(profile_id)
    row = get_profile_basic(profile_id)
    if row["status"] == "running":
        raise HTTPException(
            409, detail={"code": "PROFILE_RUNNING", "message": "请先关闭环境再修改扩展"}
        )
    ids = [str(x) for x in (payload.get("ids") or [])]
    with db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if launcher._active_session(conn, profile_id):
            raise HTTPException(
                409, detail={"code": "PROFILE_RUNNING", "message": "请先关闭环境再修改扩展"}
            )
        valid = {
            item["id"]
            for item in conn.execute(
                f"SELECT id FROM extensions WHERE id IN ({','.join('?' for _ in ids)})", ids
            ).fetchall()
        } if ids else set()
        conn.execute("DELETE FROM profile_extensions WHERE profile_id=?", (profile_id,))
        for ext_id in valid:
            conn.execute(
                "INSERT INTO profile_extensions(profile_id, ext_id) VALUES (?, ?)",
                (profile_id, ext_id),
            )
    db.log("profile.extensions", profile_id, {"ids": sorted(valid)})
    return {"data": {"ids": sorted(valid)}}
