"""الصلاحيات الإدارية — أدوار وتوكنات، بلا أسرار في الكود.

كل دور له توكن خاص يُقرأ من البيئة:
    ALRAJHI_ADMIN_TOKEN      → admin     (كل شيء، بما فيه القفل)
    ALRAJHI_OPERATOR_TOKEN   → operator  (استعلام واسترداد وقائمة الأوامر)
    ALRAJHI_VIEWER_TOKEN     → viewer    (قراءة فقط: من أنا، الأوامر، التدقيق)

الدور الأعلى يملك صلاحيات الأدنى. التوكنات تُقارَن بـ hmac.compare_digest
(زمن ثابت) ولا تُسجَّل ولا تُعاد في أي رد — تُذكر مقنّعة كـ adm…xyz فقط.
توكن فارغ أو غير مضبوط = الدور معطّل.
"""

from __future__ import annotations

import hmac
import os
import secrets
from dataclasses import dataclass, field
from enum import Enum

from fastapi import Header, HTTPException, status


class Role(str, Enum):
    VIEWER = "viewer"
    OPERATOR = "operator"
    ADMIN = "admin"


# الأعلى يضمّ الأدنى
_RANK = {Role.VIEWER: 1, Role.OPERATOR: 2, Role.ADMIN: 3}


def outranks(role: Role, required: Role) -> bool:
    return _RANK[role] >= _RANK[required]


def _token(role: Role) -> str:
    return os.environ.get(f"ALRAJHI_{role.value.upper()}_TOKEN", "").strip()


def mask(token: str) -> str:
    """adm…f3a2 — ما يكفي للتمييز، ولا يكشف التوكن."""
    if not token:
        return "—"
    if len(token) <= 6:
        return "*" * len(token)
    return f"{token[:3]}…{token[-4:]}"


@dataclass(frozen=True)
class Principal:
    role: Role
    token_hint: str = field(default="")

    def can(self, required: Role) -> bool:
        return outranks(self.role, required)


def resolve(token: str) -> Principal | None:
    """يعيد أعلى دور يطابق التوكن، أو None."""
    if not token:
        return None
    token = token.strip()
    for role in (Role.ADMIN, Role.OPERATOR, Role.VIEWER):
        expected = _token(role)
        if expected and hmac.compare_digest(token, expected):
            return Principal(role=role, token_hint=mask(token))
    return None


def require(required: Role):
    """اعتمادية FastAPI: تتحقق من ترويسة X-Admin-Token وترفع 401/403."""

    async def dependency(x_admin_token: str = Header(default="", alias="X-Admin-Token")) -> Principal:
        principal = resolve(x_admin_token)
        if principal is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="توكن إداري مفقود أو غير صالح.",
                headers={"WWW-Authenticate": "Token"},
            )
        if not principal.can(required):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"الدور {principal.role.value} لا يملك صلاحية {required.value}.",
            )
        return principal

    return dependency


def bootstrap_admin_token() -> str:
    """عند غياب ALRAJHI_ADMIN_TOKEN في وضع TEST: يولّد توكنًا عشوائيًا للجلسة
    ويضعه في البيئة. في PROD لا يُولَّد شيء — الخدمة تبقى مقفلة حتى يُضبط التوكن."""
    existing = _token(Role.ADMIN)
    if existing or os.environ.get("ALRAJHI_MODE", "TEST").upper() == "PROD":
        return existing
    generated = secrets.token_urlsafe(24)
    os.environ["ALRAJHI_ADMIN_TOKEN"] = generated
    return generated


def roles_enabled() -> dict[str, bool]:
    return {role.value: bool(_token(role)) for role in Role}
