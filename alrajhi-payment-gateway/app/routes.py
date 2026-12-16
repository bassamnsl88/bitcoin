"""مسارات FastAPI: إنشاء دفع، استعلام، استرداد، واستقبال ردود البنك."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

# كل المسارات async: fastapi يشغّل المسارات المتزامنة في threadpool،
# وبيئة التشغيل هنا لا تسمح بخيوط جديدة.

from . import commands
from .client import AlRajhiClient, GatewayError
from .config import get_settings
from .models import GatewayResult, PaymentRequest, RefundRequest, user_message

router = APIRouter(prefix="/payment", tags=["alrajhi"])


async def require_unlocked() -> None:
    """قفل إداري (/admin/commands name=lock) يوقف كل عمليات الدفع فورًا."""
    if commands.is_locked():
        raise HTTPException(status_code=423, detail="البوابة مقفلة إداريًا — " + (commands._state["lock_reason"] or "بلا سبب مسجّل"))


async def get_client() -> AlRajhiClient:
    """عميل واحد لكل عملية — يُبنى مرة واحدة عند أول طلب."""
    global _client
    if _client is None:
        _client = AlRajhiClient(get_settings())
    return _client


_client: AlRajhiClient | None = None


@router.post("/create", response_model=GatewayResult, dependencies=[Depends(require_unlocked)])
async def create_payment(req: PaymentRequest, c: AlRajhiClient = Depends(get_client)) -> GatewayResult:
    """دفع من الخادم (Merchant Hosted) أو استعلام فوري."""
    try:
        return c.purchase(req)
    except GatewayError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/redirect", dependencies=[Depends(require_unlocked)])
async def redirect_to_bank(req: PaymentRequest, c: AlRajhiClient = Depends(get_client)) -> RedirectResponse:
    """تحويل المتصفح إلى صفحة البوابة (Bank Hosted)."""
    try:
        return RedirectResponse(c.redirect_url(req), status_code=303)
    except GatewayError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/inquiry/{value}", response_model=GatewayResult)
async def inquiry(value: str, by_track_id: bool = True, c: AlRajhiClient = Depends(get_client)) -> GatewayResult:
    try:
        return c.inquiry(value, by_track_id=by_track_id)
    except GatewayError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/refund", response_model=GatewayResult, dependencies=[Depends(require_unlocked)])
async def refund(req: RefundRequest, c: AlRajhiClient = Depends(get_client)) -> GatewayResult:
    try:
        return c.refund(req)
    except GatewayError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/response", response_class=HTMLResponse, operation_id="payment_response_get")
async def response_url(request: Request, c: AlRajhiClient = Depends(get_client)) -> HTMLResponse:
    """صفحة العودة من البنك (GET) — المستخدم يعود برابط يحتوي trandata."""
    return _handle_callback(dict(request.query_params), c)


@router.post("/response", response_class=HTMLResponse, operation_id="payment_response_post")
async def response_url_post(request: Request, c: AlRajhiClient = Depends(get_client)) -> HTMLResponse:
    """صفحة العودة من البنك (POST) — البوابة ترسل trandata في الجسم."""
    form = dict(await request.form())
    return _handle_callback(form, c)


def _handle_callback(values: dict, c: AlRajhiClient) -> HTMLResponse:
    trandata = str(values.get("trandata", ""))
    if not trandata:
        return HTMLResponse(_page(False, "—", "trandata مفقود"), status_code=400)
    try:
        result = c.handle_callback(trandata)
    except GatewayError:
        return HTMLResponse(_page(False, "—", "تعذّر فك التشفير — قد يكون الرد مزوّرًا."), status_code=400)
    return HTMLResponse(_page(result.ok, result.track_id or "—", result.error_text or ""))


@router.get("/error")
async def error_url() -> JSONResponse:
    return JSONResponse({"ok": False, "message": "عاد المستخدم من صفحة خطأ البوابة."}, status_code=200)


def _page(ok: bool, track_id: str, note: str) -> str:
    title = "تمت العملية بنجاح" if ok else "لم تكتمل العملية"
    safe_id = _escape(track_id)
    safe_note = _escape(note)
    extra = f"<p>{safe_note}</p>" if safe_note else ""
    return (
        "<!DOCTYPE html><html lang=\"ar\" dir=\"rtl\"><head><meta charset=\"utf-8\">"
        f"<title>{title}</title></head><body style=\"font-family:system-ui\">"
        f"<h1>{title}</h1><p>رقم العملية: <code>{safe_id}</code></p>{extra}</body></html>"
    )

def _escape(value: str) -> str:
    return (
        value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )
