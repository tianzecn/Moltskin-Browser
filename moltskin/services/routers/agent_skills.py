"""External AI Agent skill discovery & one-click installation routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from moltskin import browser_cli

router = APIRouter()


@router.get("/api/v1/agent-skills")
def get_agent_skills():
    return {"data": browser_cli.detect_agent_skills()}


@router.post("/api/v1/agent-skills/install")
def install_agent_skills(payload: dict[str, Any] | None = None):
    body = payload or {}
    raw_targets = body.get("targets")
    targets: list[str] | None = None
    if isinstance(raw_targets, list):
        targets = [str(t).strip().lower() for t in raw_targets if str(t).strip()]
    try:
        res = browser_cli.install_skills(targets=targets, install_bin=True)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            422, detail={"code": "AGENT_SKILL_INSTALL_ERROR", "message": str(exc)}
        ) from exc
    return {"data": {**browser_cli.detect_agent_skills(), "result": res}}
