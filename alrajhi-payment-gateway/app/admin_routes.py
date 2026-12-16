"""مسارات إدارية: من أنا، الأوامر، سجل التدقيق، وحالة التحكم.

كلها محمية بترويسة X-Admin-Token، وكل تنفيذ أمر يُقيَّد في سجل تدقيق داخل العملية
(آخر 500 سطر). لا يُسجَّل التوكن كاملًا — فقط بصمة مقنّعة مثل adm…f3a2.
"""

from __future__ import annotations

import time
from collections import deque
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from . import commands
from .auth import Principal, Role, require, roles_enabled

router = APIRouter(prefix="/admin", tags=["admin"])

AUDIT_LIMIT = 500
_audit: deque[dict[str, Any]] = deque(maxlen=AUDIT_LIMIT)


def record(event: str, p: Principal, **extra: Any) -> None:
    _audit.append(
        {
            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "event": event,
            "role": p.role.value,
            "token": p.token_hint,
            **extra,
        }
    )


class CommandRequest(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    args: dict[str, Any] = Field(default_factory=dict)


@router.get("/whoami")
async def whoami(p: Principal = Depends(require(Role.VIEWER))) -> dict[str, Any]:
    return {"role": p.role.value, "token": p.token_hint, "can": commands.catalogue(p)}


@router.get("/roles")
async def roles(p: Principal = Depends(require(Role.ADMIN))) -> dict[str, Any]:
    """أي الأدوار مضبوطة بتوكن — دون كشف التوكنات."""
    return {"roles": roles_enabled()}


@router.get("/commands")
async def list_commands(p: Principal = Depends(require(Role.VIEWER))) -> dict[str, Any]:
    return {"commands": commands.catalogue(p), "locked": commands.is_locked()}


@router.post("/commands")
async def run_command(req: CommandRequest, p: Principal = Depends(require(Role.VIEWER))) -> dict[str, Any]:
    """ينفّذ أمرًا ويعيد نتيجته وسجلّه.

    البوابة هنا على مستوى viewer، والصلاحية الدقيقة يفرضها كل أمر حسب دوره؛
    رفض الصلاحية يعود ok:false مع السبب (لا 403) حتى يعرف العميل ما يملك.
    """
    result = commands.execute(req.name, req.args, p)
    record(
        "command.ok" if result.ok else "command.failed",
        p,
        command=result.name,
        id=result.id,
        took_ms=result.took_ms,
        error=result.error,
    )
    return {
        "id": result.id,
        "name": result.name,
        "ok": result.ok,
        "by": result.by,
        "took_ms": result.took_ms,
        "output": result.output,
        "error": result.error,
    }


@router.get("/state")
async def control_state(p: Principal = Depends(require(Role.VIEWER))) -> dict[str, Any]:
    return commands.state()


@router.get("/audit")
async def audit(limit: int = 50, p: Principal = Depends(require(Role.ADMIN))) -> dict[str, Any]:
    limit = max(1, min(limit, AUDIT_LIMIT))
    return {"count": len(_audit), "entries": list(_audit)[-limit:][::-1]}
