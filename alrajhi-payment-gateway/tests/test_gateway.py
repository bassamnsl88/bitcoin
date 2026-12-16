"""اختبارات pytest: الإعدادات، النماذج، التشفير، ورد البنك — بلا شبكة."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.client import AlRajhiClient, GatewayError
from app.config import Settings
from app.models import PaymentRequest, RefundRequest, user_message

KEY = "0123456789abcdef0123456789abcdef"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        tranportal_id="test-id",
        tranportal_password="test-password",
        resource_key=KEY,
        bank_host="https://securepay.example.test/",
        verify_ssl=False,
    )


@pytest.fixture
def client(settings: Settings) -> AlRajhiClient:
    return AlRajhiClient(settings)


def test_encrypt_is_hex(client: AlRajhiClient) -> None:
    value = client.encrypt("amt=1.00")
    assert value and all(c in "0123456789abcdef" for c in value)


def test_roundtrip(client: AlRajhiClient) -> None:
    plain = "id=test-id&trackid=INV-1"
    assert client.decrypt(client.encrypt(plain)) == plain


def test_wrong_key_rejected(client: AlRajhiClient) -> None:
    hex_value = client.encrypt("secret=1")
    with pytest.raises(GatewayError):
        AlRajhiClient(Settings(resource_key="a-different-key", tranportal_id="x",
                               tranportal_password="y")).decrypt(hex_value)


def test_amount_format() -> None:
    assert PaymentRequest(amt=Decimal("10.50"), id="INV-1").amount_str() == "10.5"


def test_reject_four_decimals() -> None:
    with pytest.raises(ValueError):
        PaymentRequest(amt=Decimal("1.2345"), id="INV-2")


def test_redirect_url(client: AlRajhiClient) -> None:
    url = client.redirect_url(PaymentRequest(amt=Decimal("9.99"), id="INV-3"))
    assert url.startswith("https://securepay.example.test/servlets/tran.jsp?trandata=")


def test_callback_success(client: AlRajhiClient) -> None:
    payload = client.encrypt("result=0&trackid=INV-9&transid=77&status=CAPTURED")
    result = client.handle_callback(payload)
    assert result.ok and result.track_id == "INV-9"


def test_refund_model() -> None:
    refund = RefundRequest(trans_id="77", amount=Decimal("5.00"), track_id="R-1")
    assert refund.track_id == "R-1"


def test_arabic_error_text() -> None:
    assert "أُلغيت" in user_message("1")
