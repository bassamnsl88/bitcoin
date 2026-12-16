"""اختبارات الصلاحيات الإدارية وبنية الأوامر — عبر ASGI بلا شبكة.

    python tests/test_admin.py
"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

os.environ.update(
    {
        "ALRAJHI_TRANPORTAL_ID": "test-id",
        "ALRAJHI_TRANPORTAL_PASSWORD": "test-password",
        "ALRAJHI_RESOURCE_KEY": "0123456789abcdef0123456789abcdef",
        "ALRAJHI_BANK_HOST": "https://securepay.example.test/",
        "ALRAJHI_VERIFY_SSL": "false",
        "ALRAJHI_ADMIN_TOKEN": "admin-token-0000000000000000000001",
        "ALRAJHI_OPERATOR_TOKEN": "operator-token-000000000000000002",
        "ALRAJHI_VIEWER_TOKEN": "viewer-token-000000000000000003",
    }
)

import importlib.util  # noqa: E402


def _load_local(module_name: str, filename: str):
    """يحمّل ملفًا محليًا بمساره (محرّك ASGI المشترك) دون اعتباره حزمة PyPI."""
    spec = importlib.util.spec_from_file_location(module_name, os.path.join(ROOT, filename))
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


_asgi = _load_local("test_app_asgi_driver", "tests/test_app_asgi.py")
main = sys.modules["main"]  # حمّله محرّك ASGI المشترك أعلاه
_Immediate, _drive = _asgi._Immediate, _asgi._drive

ADMIN = {"X-Admin-Token": "admin-token-0000000000000000000001"}
OPERATOR = {"X-Admin-Token": "operator-token-000000000000000002"}
VIEWER = {"X-Admin-Token": "viewer-token-000000000000000003"}
BAD = {"X-Admin-Token": "nope"}

failures: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    print(("✅ " if condition else "✘  ") + name + ("" if condition else f"  — {detail[:200]}"))
    if not condition:
        failures.append(name)


def call(method, path, headers=None, body=None, query=""):
    # run_app لا يقبل ترويسات إضافية: نستدعي التطبيق مباشرة بـ scope فيه الترويسة.
    scope_headers = headers or {}
    state = {"sent": False}
    collected: list[dict] = []
    raw = b"" if body is None else json.dumps(body).encode()

    def receive(*_):
        if not state["sent"]:
            state["sent"] = True
            return _Immediate({"type": "http.request", "body": raw, "more_body": False})
        return _Immediate({"type": "http.disconnect"})

    def send(message):
        collected.append(message)
        return _Immediate(None)

    hdrs = [
        (b"host", b"testserver"),
        (b"content-type", b"application/json"),
        (b"content-length", str(len(raw)).encode()),
    ] + [(k.lower().encode(), v.encode()) for k, v in scope_headers.items()]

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
        "headers": hdrs,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
        "state": {},
    }
    _drive(main.app(scope, receive, send))
    status, out = 500, b""
    for m in collected:
        if m["type"] == "http.response.start":
            status = m["status"]
        elif m["type"] == "http.response.body":
            out += m.get("body", b"")
    try:
        return status, json.loads(out or b"{}")
    except json.JSONDecodeError:
        return status, {"_raw": out.decode(errors="replace")}


def run_cmd(headers, name, args=None):
    return call("POST", "/admin/commands", headers, {"name": name, "args": args or {}})


# ------------------------------------------------------------ بلا توكن
status, _ = call("GET", "/admin/whoami")
check("بلا توكن → 401", status == 401, str(status))

status, _ = call("GET", "/admin/whoami", BAD)
check("توكن خاطئ → 401", status == 401, str(status))

# ------------------------------------------------------------ الأدوار
status, body = call("GET", "/admin/whoami", VIEWER)
check("viewer: whoami 200", status == 200 and body.get("role") == "viewer", str(body))
check("viewer: التوكن مقنّع", "…" in str(body.get("token")), str(body.get("token")))
check("viewer: التوكن الكامل لا يظهر", "viewer-token-000" not in json.dumps(body), "leak")

status, body = call("GET", "/admin/whoami", ADMIN)
check("admin: whoami 200", status == 200 and body.get("role") == "admin", str(body))
check("admin: يملك 6 أوامر", len(body.get("can", [])) == 6, str(len(body.get("can", []))))

status, body = call("GET", "/admin/roles", ADMIN)
check("admin: /roles", status == 200 and all(body.get("roles", {}).values()), str(body))
status, _ = call("GET", "/admin/roles", OPERATOR)
check("operator: /roles ممنوع 403", status == 403, str(status))

# ------------------------------------------------------------ الأوامر
status, body = call("GET", "/admin/commands", VIEWER)
names = {c["name"] for c in body.get("commands", [])}
check("قائمة الأوامر 6", names == {"whoami", "status", "sync-config", "inquiry", "refund", "lock"}, str(names))

status, body = run_cmd(VIEWER, "whoami")
check("viewer ينفّذ whoami", status == 200 and body.get("ok") is True, str(body))

status, body = run_cmd(VIEWER, "lock", {"locked": True})
check("viewer لا يقفل → ok:false", status == 200 and body.get("ok") is False, str(body))
check("سبب الرفض يذكر الدور", "viewer" in str(body.get("error")), str(body.get("error")))

status, body = run_cmd(ADMIN, "nope")
check("أمر غير معروف يُرفض", body.get("ok") is False and "غير معروف" in str(body.get("error")), str(body))

status, body = run_cmd(ADMIN, "refund", {"trans_id": "x"})
check("وسائط ناقصة → ok:false", body.get("ok") is False and "amount" in str(body.get("error")), str(body))

status, body = run_cmd(ADMIN, "status")
check("status يعيد الحالة", body.get("ok") is True and "gateway_locked" in body.get("output", {}), str(body))

status, body = run_cmd(ADMIN, "lock", {"locked": True, "reason": "صيانة"})
check("admin يقفل البوابة", body.get("ok") is True and body["output"]["gateway_locked"] is True, str(body))

status, body = call("POST", "/payment/create", body={"amt": "10.5", "id": "INV-LOCK"})
check("الدفع مقفل → 423", status == 423, str(status))
check("رسالة القفل عربية", "مقفلة" in str(body.get("detail")), str(body))

status, body = run_cmd(OPERATOR, "sync-config")
check("order operator + القفل: sync-config مسموح", body.get("ok") is True, str(body))
status, body = run_cmd(OPERATOR, "inquiry", {"value": "INV-1"})
check("الاستعلام عند القفل يُرفض", body.get("ok") is False and "مقفلة" in str(body.get("error")), str(body))

status, body = run_cmd(ADMIN, "lock", {"locked": False})
check("رفع القفل", body.get("ok") is True and body["output"]["gateway_locked"] is False, str(body))

# ------------------------------------------------------------ التدقيق
status, body = call("GET", "/admin/audit", ADMIN)
entries = body.get("entries", [])
check("سجل التدقيق متاح للأدمن", status == 200 and len(entries) >= 6, str(len(entries)))
check("التدقيق لا يحوي توكنًا كاملًا", "admin-token-000" not in json.dumps(body), "leak")
check("التدقيق يحمل أحداث lock", any(e.get("command") == "lock" for e in entries), str([e.get("command") for e in entries]))

status, _ = call("GET", "/admin/audit", VIEWER)
check("viewer: التدقيق ممنوع 403", status == 403, str(status))

status, body = call("GET", "/health")
check("/health يعرض الأدوار", all(body.get("admin_roles", {}).values()), str(body.get("admin_roles")))

if failures:
    print(f"\nفشل {len(failures)} فحصًا.")
    sys.exit(1)
print("\nالصلاحيات والأوامر تعمل: كل الفحوص نجحت.")
