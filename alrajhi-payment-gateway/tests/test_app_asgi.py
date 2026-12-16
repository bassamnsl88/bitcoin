"""يشغّل التطبيق فعليًا هنا: بيئة التشغيل لا تسمح بالخيوط (runtime: can't start
new thread) ولا بتشغيل حلقة asyncio من دالة متزامنة (WebLoopPolicy).

الحل: محرّك ASGI متزامن بسيط يمرّر الطلب عبر كل طبقات FastAPI
(التوجيه، التحقق من النماذج، الاستجابات) بلا شبكة وبلا حلقة أحداث.

    python tests/test_app_asgi.py
"""

from __future__ import annotations

import importlib.util
import inspect
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

REQUIRED = ["fastapi", "starlette"]
missing = [name for name in REQUIRED if importlib.util.find_spec(name) is None]
if missing:
    print("⚠️  حزم ناقصة: " + ", ".join(missing) + " — ثبّتها: pip install -r requirements.txt")
    sys.exit(2)

os.environ.update(
    {
        "ALRAJHI_TRANPORTAL_ID": "test-id",
        "ALRAJHI_TRANPORTAL_PASSWORD": "test-password",
        "ALRAJHI_RESOURCE_KEY": "0123456789abcdef0123456789abcdef",
        "ALRAJHI_BANK_HOST": "https://securepay.example.test/",
        "ALRAJHI_VERIFY_SSL": "false",
    }
)

import main  # noqa: E402
from app.client import AlRajhiClient  # noqa: E402
from app.config import get_settings  # noqa: E402

failures: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    print(("✅ " if condition else "✘  ") + name + ("" if condition else f"  — {detail[:200]}"))
    if not condition:
        failures.append(name)


# --------------------------------------------------------------- ASGI driver
# كائنات "منتظرة" تُنهي نفسها فورًا بقيمة جاهزة.
_UNSET = object()


def _drive(coro_like, first_value=_UNSET):
    """يمشي على coroutine ويُرجع قيمته النهائية بلا await."""
    if inspect.iscoroutine(coro_like) or inspect.isgenerator(coro_like):
        gen = coro_like
    else:
        return coro_like

    value = None if first_value is _UNSET else first_value
    while True:
        try:
            yielded = gen.send(value)
        except StopIteration as stop:
            return stop.value
        # كل await يُحلّ فورًا: نُنفّذه بدوره ثم نعطيه نتيجته
        value = _drive(yielded)
        if hasattr(value, "__await__"):  # ما يزال coroutine لم يُنهَ
            value = None


def _call_async_or_sync(fn, *args):
    result = fn(*args)
    if inspect.iscoroutine(result):
        return _drive(result)
    return result


class _Immediate:
    """await على شيء لا يُنفَّذ: يعيده كما هو."""

    def __init__(self, value=None):
        self.value = value

    def __await__(self):
        yield self
        return self.value


def run_app(app, method, path, query="", body=b"", content_type="application/json"):
    state = {"sent": False}
    collected: list[dict] = []

    def receive(*args):
        if not state["sent"]:
            state["sent"] = True
            return _Immediate({"type": "http.request", "body": body, "more_body": False})
        return _Immediate({"type": "http.disconnect"})

    def send(message):
        collected.append(message)
        return _Immediate(None)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": query.encode(),
        "root_path": "",
        "headers": [
            (b"host", b"testserver"),
            (b"content-type", content_type.encode()),
            (b"content-length", str(len(body)).encode()),
        ],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
        "state": {},
    }

    _drive(app(scope, receive, send))

    status = 500
    headers: dict[str, str] = {}
    chunks: list[bytes] = []
    for m in collected:
        if m["type"] == "http.response.start":
            status = m["status"]
            headers.update({k.decode(): v.decode() for k, v in m.get("headers", [])})
        elif m["type"] == "http.response.body":
            chunks.append(m.get("body", b""))
    return status, headers, b"".join(chunks)


# ------------------------------------------------------------------- checks
check("main.app محمَّل", main.app is not None)

status, _, data = run_app(main.app, "GET", "/health")
check("/health يعيد 200", status == 200, data.decode(errors="replace"))
health = json.loads(data or b"{}")
check("/health يرى الإعدادات مكتملة", health.get("configured") is True, str(health))
check("/health يعلن SAR", health.get("currency") == "SAR", str(health))

status, _, data = run_app(main.app, "GET", "/openapi.json")
check("OpenAPI متاح", status == 200, data[:120].decode(errors="replace"))
paths = json.loads(data or b"{}").get("paths", {})
for path in (
    "/payment/create",
    "/payment/redirect",
    "/payment/inquiry/{value}",
    "/payment/refund",
    "/payment/response",
    "/payment/error",
    "/admin/whoami",
    "/admin/commands",
    "/admin/audit",
    "/admin/state",
):
    check(f"المسار مسجَّل: {path}", path in paths, str(sorted(paths)))

status, _, data = run_app(main.app, "POST", "/payment/create", body=b'{"amt":"-1","id":"X"}')
check("مبلغ سالب يُرفض 422", status == 422, data.decode(errors="replace"))

crypto = AlRajhiClient(get_settings())
payload = crypto.encrypt("result=0&trackid=INV-7&transid=88&amt=10.50&status=CAPTURED")

status, _, data = run_app(main.app, "GET", "/payment/response", query=f"trandata={payload}")
text = data.decode(errors="replace")
check("/payment/response GET 200", status == 200, text)
check("الصفحة تعرض INV-7", "INV-7" in text, text)

status, _, _ = run_app(main.app, "GET", "/payment/response", query="trandata=deadbeef")
check("رد مزوّر يُرفض 400", status == 400, str(status))

status, _, _ = run_app(main.app, "GET", "/payment/response")
check("trandata مفقود 400", status == 400, str(status))

status, _, data = run_app(main.app, "GET", "/payment/error")
check("/payment/error 200", status == 200, data.decode(errors="replace"))

status, _, _ = run_app(main.app, "GET", "/admin/whoami")
check("/admin محمي بلا توكن 401", status == 401, str(status))

if failures:
    print(f"\nفشل {len(failures)} فحصًا.")
    sys.exit(1)
print("\nالتطبيق يعمل: كل المسارات نجحت عبر ASGI.")
