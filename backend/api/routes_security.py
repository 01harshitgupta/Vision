"""Permission decision and audit log endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from agent.schemas import AuditLogEntry, PermissionDecision, PermissionDecisionResponse
from security.audit_log import AuditLog
from security.permissions import PermissionManager

router = APIRouter()


@router.post("/permissions/{request_id}/decision", response_model=PermissionDecisionResponse)
async def submit_permission_decision(
    request_id: str,
    body: PermissionDecision,
    request: Request,
) -> PermissionDecisionResponse:
    permissions: PermissionManager = request.app.state.permissions
    pending = permissions.resolve_decision(request_id, body)
    if pending is None:
        raise HTTPException(
            status_code=404,
            detail=f"Permission request '{request_id}' not found or already resolved.",
        )
    return PermissionDecisionResponse(
        request_id=request_id,
        resolved=True,
        approved=body.approved,
    )


@router.get("/audit", response_model=list[AuditLogEntry])
async def get_audit_log(
    request: Request,
    limit: int = Query(default=50, ge=1, le=500),
) -> list[AuditLogEntry]:
    audit_log: AuditLog = request.app.state.audit_log
    return audit_log.list_recent(limit=limit)
