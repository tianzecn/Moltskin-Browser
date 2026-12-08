"""环境登录态同步与全量备份/恢复 API 路由。"""

from __future__ import annotations

from datetime import datetime
import shutil

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from ..core import backup as backup_store, db, launcher, state_sync, team_access
from .common import get_profile_basic

router = APIRouter(tags=["backup-sync"])


class SyncToRequest(BaseModel):
    target_ids: list[str] = Field(min_length=1, max_length=500)
    parts: list[str] = Field(min_length=1)


def _parts_or_422(raw) -> list[str]:
    try:
        return state_sync.parse_parts(raw)
    except state_sync.StateSyncError as exc:
        raise HTTPException(exc.status, detail={"code": exc.code, "message": exc.message}) from exc


def _run_sync(source_id: str, target_ids: list[str], parts: list[str]) -> list[dict]:
    try:
        return state_sync.sync_profiles(source_id, target_ids, parts)
    except (state_sync.StateSyncError, launcher.LaunchError) as exc:
        raise HTTPException(exc.status, detail={"code": exc.code, "message": exc.message}) from exc


@router.get("/api/v1/profiles/{profile_id}/state-size")
def profile_state_size(profile_id: str):
    row = get_profile_basic(profile_id)
    return {"data": state_sync.size_of(row["user_data_dir"], engine="chromium")}


@router.post("/api/v1/profiles/{profile_id}/sync-from/{source_id}")
def sync_profile_state(profile_id: str, source_id: str, parts: str = "cookies,storage"):
    """把源环境的所选内容覆盖到目标环境（复制文件时两个环境都要先关闭）。"""
    team_access.require_editable(profile_id, source_id)
    if profile_id == source_id:
        raise HTTPException(422, detail={"code": "SAME_PROFILE", "message": "不能从自己同步"})
    get_profile_basic(profile_id)
    wanted = _parts_or_422(parts.split(","))
    result = _run_sync(source_id, [profile_id], wanted)[0]
    if not result["ok"]:
        raise HTTPException(result["status"], detail={"code": result["code"], "message": result["message"]})
    return {"data": {key: value for key, value in result.items() if key not in ("id", "ok")}}


@router.post("/api/v1/profiles/{source_id}/sync-to")
def sync_profile_to_targets(source_id: str, payload: SyncToRequest):
    """把一个环境的所选内容覆盖到多个环境，逐个返回结果；运行中的目标会被跳过。"""
    team_access.require_editable(source_id, *payload.target_ids)
    get_profile_basic(source_id)
    wanted = _parts_or_422(payload.parts)
    target_ids = list(dict.fromkeys(payload.target_ids))
    if source_id in target_ids:
        raise HTTPException(422, detail={"code": "SAME_PROFILE", "message": "目标环境不能包含源环境"})
    results = _run_sync(source_id, target_ids, wanted)
    return {
        "data": {
            "parts": wanted,
            "succeeded": sum(1 for item in results if item["ok"]),
            "failed": sum(1 for item in results if not item["ok"]),
            "results": results,
        }
    }


@router.get("/api/v1/backup")
def download_backup(include_profiles: bool = False):
    if include_profiles:
        with db.session() as conn:
            running = conn.execute(
                "SELECT COUNT(*) AS n FROM profiles WHERE status='running'"
            ).fetchone()["n"]
        if running:
            raise HTTPException(
                409,
                detail={
                    "code": "PROFILES_RUNNING",
                    "message": f"还有 {running} 个环境在运行，请先关闭再导出登录态",
                },
            )
    try:
        path = backup_store.create(include_profiles=include_profiles)
    except ValueError as exc:
        raise HTTPException(409, detail={"code": "INVALID_PROFILE_DIRECTORY", "message": str(exc)}) from exc
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    db.log("backup.create", None, {"include_profiles": include_profiles})
    return FileResponse(
        path,
        media_type="application/zip",
        filename=f"moltskin-backup-{stamp}.zip",
        background=BackgroundTask(lambda: shutil.rmtree(path.parent, ignore_errors=True)),
    )


@router.post("/api/v1/backup/restore")
def restore_backup(file: UploadFile = File(...)):
    with db.session() as conn:
        running = conn.execute("SELECT COUNT(*) AS n FROM profiles WHERE status='running'").fetchone()["n"]
    if running:
        raise HTTPException(
            409, detail={"code": "PROFILES_RUNNING", "message": f"还有 {running} 个环境在运行，请先关闭"}
        )
    archive = file.file.read()
    if len(archive) > 2 * 1024 * 1024 * 1024:
        raise HTTPException(413, detail={"code": "TOO_LARGE", "message": "备份文件过大"})
    try:
        result = backup_store.restore(archive)
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "BAD_BACKUP", "message": str(exc)})
    db.init_db()
    db.log("backup.restore", None, {"profiles": result["profiles"]})
    return {"data": result}
