"""Secret vault credential management routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from ..core import team_access, vault as secret_vault

router = APIRouter()


@router.get("/api/v1/vault")
def list_vault_items(q: str = "", profile_id: str = "", platform: str = ""):
    items = secret_vault.list_items(q=q, profile_id=profile_id, platform=platform)
    restricted = team_access.use_only_ids()
    for item in items:
        item["use_only"] = item["profile_id"] in restricted
    return {"data": items}


def _item_profile(item_id: str) -> str:
    try:
        return secret_vault.item_profile(item_id)
    except KeyError as exc:
        raise HTTPException(404, detail={"code": "NOT_FOUND", "message": str(exc)}) from exc


@router.post("/api/v1/vault", status_code=201)
def create_vault_item(payload: dict[str, Any]):
    team_access.require_editable(str(payload.get("profile_id") or ""))
    try:
        item = secret_vault.create_item(
            title=str(payload.get("title") or ""),
            platform=str(payload.get("platform") or ""),
            site_url=str(payload.get("site_url") or ""),
            username=str(payload.get("username") or ""),
            password=str(payload.get("password") or ""),
            totp_secret=str(payload.get("totp_secret") or ""),
            profile_id=str(payload.get("profile_id") or ""),
            notes=str(payload.get("notes") or ""),
        )
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "INVALID_VAULT_ITEM", "message": str(exc)}) from exc
    return {"data": item}


@router.patch("/api/v1/vault/{item_id}")
def update_vault_item(item_id: str, payload: dict[str, Any]):
    team_access.require_editable(_item_profile(item_id), str(payload.get("profile_id") or ""))
    try:
        item = secret_vault.update_item(item_id, payload)
    except KeyError as exc:
        raise HTTPException(404, detail={"code": "NOT_FOUND", "message": str(exc)}) from exc
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "INVALID_VAULT_ITEM", "message": str(exc)}) from exc
    return {"data": item}


@router.delete("/api/v1/vault/{item_id}")
def delete_vault_item(item_id: str):
    team_access.require_editable(_item_profile(item_id))
    try:
        secret_vault.delete_item(item_id)
    except KeyError as exc:
        raise HTTPException(404, detail={"code": "NOT_FOUND", "message": str(exc)}) from exc
    return {"data": {"deleted": item_id}}


@router.post("/api/v1/vault/{item_id}/reveal")
def reveal_vault_item(item_id: str):
    team_access.require_credentials_visible(_item_profile(item_id))
    try:
        return {"data": secret_vault.reveal_secret(item_id)}
    except KeyError as exc:
        raise HTTPException(404, detail={"code": "NOT_FOUND", "message": str(exc)}) from exc


@router.post("/api/v1/vault/{item_id}/autofill")
def autofill_vault_item(item_id: str, payload: dict[str, Any] | None = None):
    body = payload or {}
    bound = _item_profile(item_id)
    target = str(body.get("profile_id") or "").strip()
    if target and target != bound:
        # Filling a use-only login into another profile would let the member read it there.
        team_access.require_credentials_visible(bound)
    try:
        res = secret_vault.autofill_item(
            item_id,
            profile_id=str(body.get("profile_id") or ""),
            submit=bool(body.get("submit", False)),
        )
    except KeyError as exc:
        raise HTTPException(404, detail={"code": "NOT_FOUND", "message": str(exc)}) from exc
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "VAULT_AUTOFILL_ERROR", "message": str(exc)}) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, detail={"code": "VAULT_AUTOFILL_FAILED", "message": str(exc)}) from exc
    return {"data": res}


@router.post("/api/v1/vault/import-from-profiles")
def import_vault_from_profiles():
    return {"data": secret_vault.import_from_profiles(skip_profiles=team_access.use_only_ids())}


@router.get("/api/v1/vault/generate-password")
def generate_vault_password(length: int = 18):
    return {"data": {"password": secret_vault.generate_password(length)}}
