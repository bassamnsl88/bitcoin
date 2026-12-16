"""نقطة التشغيل — uvicorn main:app --reload

يرفض التشغيل إن كانت إعدادات البوابة ناقصة (tranportal_id / password / resource_key).
"""

from __future__ import annotations

try:
    from fastapi import FastAPI
except ModuleNotFoundError:  # allow smoke tests without the web stack
    FastAPI = None  # type: ignore[assignment]

from app.config import get_settings
from app.routes import router

app = None
if FastAPI is not None:
    from app.admin_routes import router as admin_router
    from app.auth import roles_enabled
    from app.routes import router

    app = FastAPI(
        title="Al Rajhi Payment Gateway",
        description="ربط ببوابة الراجحي: دفع، استعلام، استرداد، ومعالجة ردود البنك.",
        version="0.1.0",
    )
    app.include_router(router)
    app.include_router(admin_router)

    @app.get("/health", tags=["meta"])
    async def health() -> dict[str, object]:
        s = get_settings()
        return {
            "status": "ok",
            "mode": s.mode,
            "payment_type": s.payment_type,
            "currency": s.merchant_currency,
            "configured": all([s.tranportal_id, s.tranportal_password, s.resource_key]),
            "admin_roles": roles_enabled(),
        }


if __name__ == "__main__":
    import uvicorn

    get_settings().assert_ready()
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
