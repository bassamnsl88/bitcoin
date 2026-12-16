"""إعدادات البوابة — تُقرأ من البيئة، ولا تحمل قيمًا سرية في الكود."""

from __future__ import annotations

import os
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

try:  # اختياري: قراءة .env تلقائيًا عند توفّر pydantic-settings
    from pydantic_settings import BaseSettings, SettingsConfigDict
except ModuleNotFoundError:  # pragma: no cover
    BaseSettings = BaseModel  # type: ignore[misc,assignment]
    SettingsConfigDict = None  # type: ignore[assignment]


def _env(name: str, default: str) -> str:
    return os.environ.get(f"ALRAJHI_{name.upper()}", default)


class Settings(BaseSettings):  # type: ignore[misc]
    if SettingsConfigDict is not None:
        model_config = SettingsConfigDict(  # type: ignore[assignment]
            env_prefix="ALRAJHI_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
        )

    tranportal_id: str = Field(default_factory=lambda: _env("tranportal_id", ""))
    tranportal_password: str = Field(default_factory=lambda: _env("tranportal_password", ""))
    resource_key: str = Field(default_factory=lambda: _env("resource_key", ""))

    bank_host: str = Field(default_factory=lambda: _env("bank_host", "https://securepay.alrajhibank.com.sa/"))
    mode: Literal["TEST", "PROD"] = Field(default_factory=lambda: _env("mode", "TEST").upper())  # type: ignore[arg-type]
    payment_type: Literal["bank_hosted", "merchant_hosted"] = Field(  # type: ignore[arg-type]
        default_factory=lambda: _env("payment_type", "bank_hosted")
    )

    response_url: str = Field(default_factory=lambda: _env("response_url", "https://example.test/payment/response"))
    error_url: str = Field(default_factory=lambda: _env("error_url", "https://example.test/payment/error"))

    merchant_name: str = Field(default_factory=lambda: _env("merchant_name", "Merchant"))
    merchant_currency: str = Field(default_factory=lambda: _env("merchant_currency", "SAR"))
    alias_name: str = Field(default_factory=lambda: _env("alias_name", "alias"))

    timeout: int = Field(default_factory=lambda: int(_env("timeout", "30")), ge=1, le=300)
    verify_ssl: bool = Field(
        default_factory=lambda: _env("verify_ssl", "true").strip().lower() not in {"0", "false", "no", ""}
    )


    @field_validator("mode", mode="before")
    @classmethod
    def _upper_mode(cls, v: object) -> object:
        return v.upper() if isinstance(v, str) else v

    @field_validator("merchant_currency")
    @classmethod
    def _currency(cls, v: str) -> str:
        if not (len(v) == 3 and v.isalpha()):
            raise ValueError("merchant_currency يجب أن يكون رمزًا من ثلاثة أحرف مثل SAR")
        return v.upper()

    @property
    def is_production(self) -> bool:
        return self.mode == "PROD"

    @property
    def base_url(self) -> str:
        return self.bank_host.rstrip("/") + "/"

    def assert_ready(self) -> None:
        missing = [
            name
            for name in ("tranportal_id", "tranportal_password", "resource_key")
            if not getattr(self, name)
        ]
        if missing:
            raise RuntimeError("إعدادات ناقصة: " + ", ".join(missing))


def get_settings() -> Settings:
    """إعدادات واحدة لكل عملية — تُبنى عند أول طلب."""
    global _settings_instance
    if _settings_instance is None:
        _settings_instance = Settings()
    return _settings_instance


_settings_instance: Settings | None = None
