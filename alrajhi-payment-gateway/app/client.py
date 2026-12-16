"""عميل البوابة: تشفير trandata، بناء رابط الدفع، والاستعلام/الاسترداد."""

from __future__ import annotations

import binascii
from urllib.parse import urlencode

import httpx
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

from .config import Settings
from .models import GatewayResult, PaymentRequest, RefundRequest


class GatewayError(RuntimeError):
    """خطأ في التشفير أو في الاتصال بالبوابة."""


class AlRajhiClient:
    """ربط HTTP مع بوابة الراجحي (Tranportal).

    التشفير: مفتاح المورد يُضبط على 32 بايت، والمتجه الابتدائي 16 بايت،
    ثم AES-256-CBC مع حشو PKCS#7، والناتج يُرمَّز hex.
    """

    IV = b"PGKEYENCDECIVSHD"

    def __init__(self, settings: Settings, transport: httpx.Client | None = None) -> None:
        self.settings = settings
        self._transport = transport
        self._key = self._prepare_key(settings.resource_key)

    # ---------------------------------------------------------------- crypto
    @staticmethod
    def _prepare_key(resource_key: str) -> bytes:
        if not resource_key:
            raise GatewayError("مفتاح التشفير (resource_key) مطلوب.")
        return resource_key.ljust(32, "0")[:32].encode("ascii", errors="ignore").ljust(32, b"0")

    def encrypt(self, plain: str) -> str:
        cipher = AES.new(self._key, AES.MODE_CBC, self.IV)
        return binascii.hexlify(cipher.encrypt(pad(plain.encode("utf-8"), 16))).decode()

    def decrypt(self, hex_data: str) -> str:
        try:
            raw = binascii.unhexlify(hex_data.strip())
        except (binascii.Error, ValueError) as exc:
            raise GatewayError("trandata ليس hex صالحًا.") from exc
        try:
            cipher = AES.new(self._key, AES.MODE_CBC, self.IV)
            return unpad(cipher.decrypt(raw), 16).decode("utf-8")
        except ValueError as exc:
            raise GatewayError("فشل فك التشفير: المفتاح غير مطابق أو الرد مزوّر.") from exc

    def decrypt_params(self, hex_data: str) -> dict[str, str]:
        from urllib.parse import parse_qsl

        return dict(parse_qsl(self.decrypt(hex_data), keep_blank_values=True))

    # --------------------------------------------------------------- payload
    def build_query(self, req: PaymentRequest) -> dict[str, str]:
        s = self.settings
        return {
            "id": s.tranportal_id,
            "password": s.tranportal_password,
            "action": req.action.value,
            "amt": req.amount_str(),
            "currency": req.currency or s.merchant_currency,
            "responseURL": s.response_url,
            "errorURL": s.error_url,
            "trackid": req.id,
            "udf1": req.id,
        }

    def redirect_url(self, req: PaymentRequest) -> str:
        """رابط تحويل المتصفح إلى البوابة (Bank Hosted)."""
        self.settings.assert_ready()
        trandata = self.encrypt(urlencode(self.build_query(req)))
        return f"{self.settings.base_url}servlets/tran.jsp?trandata={trandata}"

    # ----------------------------------------------------------------- http
    def _client(self) -> httpx.Client:
        return self._transport or httpx.Client(
            timeout=self.settings.timeout, verify=self.settings.verify_ssl, follow_redirects=False
        )

    def _post(self, trandata_plain: str) -> GatewayResult:
        self.settings.assert_ready()
        form = {"trandata": self.encrypt(trandata_plain), "aliasName": self.settings.alias_name}
        url = f"{self.settings.base_url}servlets/tran.jsp"
        with self._client() as client:
            resp = client.post(url, data=form)
        if resp.status_code >= 400:
            raise GatewayError(f"البوابة ردّت بحالة HTTP {resp.status_code}.")

        body = resp.text
        from urllib.parse import parse_qsl

        parsed = dict(parse_qsl(body, keep_blank_values=True))
        if parsed.get("trandata"):
            parsed = self.decrypt_params(parsed["trandata"])
        return self._result(parsed)

    def _result(self, data: dict[str, str]) -> GatewayResult:
        return GatewayResult(
            ok=data.get("result") == "0",
            result=data.get("result", "-"),
            track_id=data.get("trackid"),
            trans_id=data.get("transid"),
            amount=data.get("amt"),
            status=data.get("status"),
            error_text=data.get("error_text"),
            raw=data,
        )

    # ------------------------------------------------------------- services
    def purchase(self, req: PaymentRequest) -> GatewayResult:
        return self._post(urlencode(self.build_query(req)))

    def inquiry(self, value: str, by_track_id: bool = True) -> GatewayResult:
        s = self.settings
        query = urlencode(
            {
                "id": s.tranportal_id,
                "password": s.tranportal_password,
                "action": "2" if by_track_id else "8",
                "amt": "0",
                "currency": s.merchant_currency,
                "trackid": value if by_track_id else "",
                "transid": "" if by_track_id else value,
            }
        )
        return self._post(query)

    def refund(self, req: RefundRequest) -> GatewayResult:
        s = self.settings
        query = urlencode(
            {
                "id": s.tranportal_id,
                "password": s.tranportal_password,
                "action": "3",
                "amt": f"{req.amount:.3f}".rstrip("0").rstrip("."),
                "currency": s.merchant_currency,
                "transid": req.trans_id,
                "trackid": req.track_id,
            }
        )
        return self._post(query)

    def handle_callback(self, trandata: str) -> GatewayResult:
        """يفك رد Return URL — بلا شبكة. يرفع GatewayError إن كان الرد غير صالح."""
        return self._result(self.decrypt_params(trandata))
