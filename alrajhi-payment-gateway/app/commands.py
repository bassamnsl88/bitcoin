"""بنية الأوامر الإدارية — تعريف الأوامر، صلاحيتها، وتنفيذها.

كل أمر:
    name      اسم الأمر كما يُرسل في POST /admin/commands
    role      أقل دور يملك تنفيذه
    args      النموذج المتوقع للوسائط
    handler   دالة تُنفَّذ وتعيد dict

الأوامر تُنفَّذ داخليًا فقط: لا تفتح شبكة ولا تُرسل أموالًا.
refund/inquiry هنا تمرّ على عميل البوابة إن كان مطلوبًا صراحة؛ وإلا تُسجَّل كطلب.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Callable

from pydantic import BaseModel, Field, ValidationError

from .auth import Principal, Role


# ------------------------------------------------------------------- الوسائط
class EmptyArgs(BaseModel):
    pass


class InquiryArgs(BaseModel):
    value: str = Field(min_length=1, max_length=64)
    by_track_id: bool = True


class RefundArgs(BaseModel):
    trans_id: str = Field(min_length=1, max_length=64)
    track_id: str = Field(min_length=1, max_length=64)
    amount: Decimal = Field(gt=0)


class LockArgs(BaseModel):
    locked: bool = True
    reason: str = Field(default="", max_length=200)


# ------------------------------------------------------------------ الحالة
_state: dict[str, Any] = {
    "locked": False,
    "lock_reason": "",
    "config_version": 1,
    "started_at": time.time(),
}


def state() -> dict[str, Any]:
    """نسخة للقراءة من حالة التحكم."""
    return {**_state, "uptime_s": round(time.time() - _state["started_at"], 1)}


def is_locked() -> bool:
    return bool(_state["locked"])


# -------------------------------------------------------------------- الأوامر
@dataclass(frozen=True)
class Command:
    name: str
    role: Role
    args: type[BaseModel]
    description: str
    handler: Callable[[BaseModel, Principal], dict[str, Any]]


def _whoami(_: BaseModel, p: Principal) -> dict[str, Any]:
    return {"role": p.role.value, "token": p.token_hint, "state": state()}


def _status(_: BaseModel, __: Principal) -> dict[str, Any]:
    return {"gateway_locked": _state["locked"], "reason": _state["lock_reason"], **state()}


def _sync_config(_: BaseModel, __: Principal) -> dict[str, Any]:
    # الإعدادات تُقرأ من البيئة عند كل طلب؛ المزامنة تُصفّر العميل المخزّن.
    from . import routes

    routes._client = None
    _state["config_version"] += 1
    return {"config_version": _state["config_version"], "client_reset": True}


def _lock(args: BaseModel, p: Principal) -> dict[str, Any]:
    a: LockArgs = args  # type: ignore[assignment]
    _state["locked"] = a.locked
    _state["lock_reason"] = a.reason if a.locked else ""
    return {"gateway_locked": a.locked, "reason": _state["lock_reason"], "by": p.role.value}


def _inquiry(args: BaseModel, __: Principal) -> dict[str, Any]:
    a: InquiryArgs = args  # type: ignore[assignment]
    if _state["locked"]:
        raise CommandRejected("البوابة مقفلة — ارفع القفل قبل تنفيذ الاستعلام.")
    from .routes import get_client

    client = _sync(get_client())
    result = client.inquiry(a.value, by_track_id=a.by_track_id)
    return {"ok": result.ok, "result": result.result, "track_id": result.track_id}


def _refund(args: BaseModel, __: Principal) -> dict[str, Any]:
    a: RefundArgs = args  # type: ignore[assignment]
    if _state["locked"]:
        raise CommandRejected("البوابة مقفلة — ارفع القفل قبل تنفيذ الاسترداد.")
    from .models import RefundRequest
    from .routes import get_client

    client = _sync(get_client())
    req = RefundRequest(trans_id=a.trans_id, track_id=a.track_id, amount=a.amount)
    result = client.refund(req)
    return {"ok": result.ok, "result": result.result, "track_id": result.track_id}


class CommandRejected(RuntimeError):
    """رفض منطقي للأمر (لا خطأ في الصياغة)."""


COMMANDS: dict[str, Command] = {
    c.name: c
    for c in (
        Command("whoami", Role.VIEWER, EmptyArgs, "من أنا وما دوري وحالة البوابة", _whoami),
        Command("status", Role.VIEWER, EmptyArgs, "حالة التحكم: القفل، الإصدار، مدة التشغيل", _status),
        Command("sync-config", Role.OPERATOR, EmptyArgs, "إعادة تحميل الإعدادات وصفّر العميل", _sync_config),
        Command("inquiry", Role.OPERATOR, InquiryArgs, "استعلام عن عملية عبر البوابة", _inquiry),
        Command("refund", Role.OPERATOR, RefundArgs, "استرداد عملية عبر البوابة", _refund),
        Command("lock", Role.ADMIN, LockArgs, "قفل/رفع قفل البوابة (يوقف الدفع)", _lock),
    )
}


def catalogue(p: Principal) -> list[dict[str, Any]]:
    """كل الأوامر مع إشارة هل يملك هذا الدور تنفيذها."""
    return [
        {
            "name": c.name,
            "role": c.role.value,
            "description": c.description,
            "allowed": p.can(c.role),
            "args": sorted(c.args.model_fields),
        }
        for c in COMMANDS.values()
    ]


@dataclass
class CommandResult:
    id: str
    name: str
    ok: bool
    by: str
    took_ms: float
    output: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


def execute(name: str, raw_args: dict[str, Any], p: Principal) -> CommandResult:
    started = time.perf_counter()
    cmd_id = uuid.uuid4().hex[:12]
    cmd = COMMANDS.get(name)
    if cmd is None:
        return CommandResult(cmd_id, name, False, p.role.value, _ms(started), error=f"أمر غير معروف: {name}")
    if not p.can(cmd.role):
        return CommandResult(
            cmd_id, name, False, p.role.value, _ms(started),
            error=f"الدور {p.role.value} لا يملك صلاحية {cmd.role.value}",
        )
    try:
        parsed = cmd.args.model_validate(raw_args or {})
    except ValidationError as exc:
        return CommandResult(cmd_id, name, False, p.role.value, _ms(started), error=_flatten(exc))
    try:
        output = cmd.handler(parsed, p)
    except CommandRejected as exc:
        return CommandResult(cmd_id, name, False, p.role.value, _ms(started), error=str(exc))
    except Exception as exc:  # خطأ بوابة/شبكة → يُعاد كفشل أمر لا 500
        return CommandResult(cmd_id, name, False, p.role.value, _ms(started), error=f"{type(exc).__name__}: {exc}")
    return CommandResult(cmd_id, name, True, p.role.value, _ms(started), output=output)


def _ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 1)


def _flatten(exc: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors())


def _sync(factory):
    """ينفّذ معتمديّة FastAPI المتزامنة (get_client) بلا حلقة أحداث."""
    import inspect

    value = factory()
    if inspect.iscoroutine(value):
        raise CommandRejected("العميل غير مهيّأ بعد.")
    return value
