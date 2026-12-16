"""فحص سريع بلا شبكة: الإعدادات، النماذج، وتشفير trandata.

    python tests/test_smoke.py
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal  # noqa: E402

os.environ.setdefault("ALRAJHI_RESOURCE_KEY", "0123456789abcdef0123456789abcdef")

from app.client import AlRajhiClient, GatewayError  # noqa: E402
from app.config import Settings  # noqa: E402
from app.models import PaymentRequest, RefundRequest, user_message  # noqa: E402

failures: list[str] = []


def check(name: str, condition: bool) -> None:
    print(("✅ " if condition else "✘  ") + name)
    if not condition:
        failures.append(name)


settings = Settings(
    tranportal_id="test-id",
    tranportal_password="test-password",
    resource_key="0123456789abcdef0123456789abcdef",
    bank_host="https://securepay.example.test/",
    verify_ssl=False,
)
client = AlRajhiClient(settings)

plain = "id=test-id&amt=10.50&trackid=INV-1"
hex_value = client.encrypt(plain)
check("التشفير ينتج hex", bool(hex_value) and all(c in "0123456789abcdef" for c in hex_value))
check("فك التشفير يعيد النص", client.decrypt(hex_value) == plain)
check("فك التشفير إلى قاموس", client.decrypt_params(hex_value)["trackid"] == "INV-1")

other = AlRajhiClient(Settings(resource_key="other-key", tranportal_id="x", tranportal_password="y"))
try:
    other.decrypt(hex_value)
    check("مفتاح خاطئ يُرفض", False)
except GatewayError:
    check("مفتاح خاطئ يُرفض", True)

req = PaymentRequest(amt=Decimal("10.50"), id="INV-1")
check("تنسيق المبلغ", req.amount_str() == "10.5")
check("رابط الدفع يحمل trandata", "servlets/tran.jsp?trandata=" in client.redirect_url(req))

try:
    PaymentRequest(amt=Decimal("1.2345"), id="INV-2")
    check("رفض أربع خانات عشرية", False)
except ValueError:
    check("رفض أربع خانات عشرية", True)

refund = RefundRequest(trans_id="77", amount=Decimal("5.00"), track_id="R-1")
check("طلب استرداد صالح", refund.track_id == "R-1")

callback = client.handle_callback(client.encrypt("result=0&trackid=INV-1&transid=77&status=CAPTURED"))
check("رد ناجح من البنك", callback.ok and callback.track_id == "INV-1")
check("رسالة الخطأ بالعربية", "أُلغيت" in user_message("1"))

if failures:
    print(f"\nفشل {len(failures)} فحصًا.")
    sys.exit(1)
print("\nكل الفحوص نجحت.")
