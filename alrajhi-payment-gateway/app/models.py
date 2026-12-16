"""نماذج الطلبات والردود (pydantic v2)."""

from __future__ import annotations

from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator

# 1 دفع · 2 استعلام بالمعرّف · 3 استرداد · 4 استعلام بالمعرّف البنكي · 8 استعلام بـ transid
ACTIONS = {"1", "2", "3", "4", "5", "8"}


class PaymentAction(str, Enum):
    PURCHASE = "1"
    INQUIRY_BY_TRACK = "2"
    REFUND = "3"
    INQUIRY_BY_TRANS = "8"


class PaymentRequest(BaseModel):
    amt: Decimal = Field(gt=0, le=Decimal("999999999"), description="المبلغ بالعملة")
    id: str = Field(min_length=1, max_length=64, description="معرّف العملية عند التاجر")
    action: PaymentAction = PaymentAction.PURCHASE
    currency: str | None = Field(default=None, description="رمز العملة ISO-4217")

    @field_validator("amt")
    @classmethod
    def _three_dp(cls, v: Decimal) -> Decimal:
        if v.as_tuple().exponent < -3:
            raise ValueError("المبلغ لا يقبل أكثر من ثلاث خانات عشرية")
        return v

    @field_validator("currency")
    @classmethod
    def _currency(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if not (len(v) == 3 and v.isalpha()):
            raise ValueError("العملة يجب أن تكون ثلاثة أحرف مثل SAR")
        return v.upper()

    def amount_str(self) -> str:
        return f"{self.amt:.3f}".rstrip("0").rstrip(".") or "0"


class RefundRequest(BaseModel):
    trans_id: str = Field(min_length=1, max_length=64)
    amount: Decimal = Field(gt=0)
    track_id: str = Field(min_length=1, max_length=64)

    @field_validator("amount")
    @classmethod
    def _three_dp(cls, v: Decimal) -> Decimal:
        if v.as_tuple().exponent < -3:
            raise ValueError("المبلغ لا يقبل أكثر من ثلاث خانات عشرية")
        return v


class GatewayResult(BaseModel):
    ok: bool
    result: str
    track_id: str | None = None
    trans_id: str | None = None
    amount: str | None = None
    status: str | None = None
    error_text: str | None = None
    raw: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _fill_ok(self) -> "GatewayResult":
        self.ok = self.result == "0"
        return self


ERROR_MESSAGES: dict[str, str] = {
    "0": "تمت العملية بنجاح.",
    "1": "أُلغيت العملية من العميل.",
    "2": "انتهت مهلة العملية.",
    "3": "فشل التحقق من الحزمة — راجع المفتاح والكلمة السرية.",
    "4": "حزمة تحمل خطأ غير مسمّى.",
    "5": "فشل التحقق من الحزمة أو رفضها.",
    "6": "تعارض في الحزمة الواردة.",
    "7": "رفض بنك العميل العملية.",
    "8": "المبلغ أكبر من الحد المسموح.",
    "9": "البيانات ناقصة في الطلب.",
}


def user_message(code: str) -> str:
    return ERROR_MESSAGES.get(code, "تعذّر إتمام العملية، حاول لاحقًا.")
