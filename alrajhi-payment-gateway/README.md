# alrajhi-payment-gateway

مكتبة ربط ببوابة **الراجحي** للدفع (Neo / Tranportal) بنسختين:

- **Python / FastAPI** — `main.py` + `app/` (التنفيذ الأساسي، مختبر).
- **PHP** — `composer.json` + `src/` (نسخة مكتبة، لم تُشغَّل هنا).

العمليات: إنشاء طلب دفع (Bank/Merchant Hosted)، الاستعلام، الاسترداد، واستقبال ردود البنك — مع تشفير حزم `trandata`.

## بنية نسخة Python

```
alrajhi_payment_gateway/
├── .env.example
├── requirements.txt
├── app/
│   ├── __init__.py
│   ├── config.py      # الإعدادات من متغيرات البيئة
│   ├── models.py      # PaymentRequest · RefundRequest · GatewayResult · رسائل الأخطاء
│   ├── client.py      # تشفير AES-256-CBC · بناء رابط الدفع · استعلام · استرداد · رد البنك
│   ├── auth.py        # الأدوار (viewer/operator/admin) والتوكنات
│   ├── commands.py    # بنية الأوامر وصلاحيتها وحالتها
│   ├── admin_routes.py # /admin/whoami · /commands · /state · /audit · /roles
│   └── routes.py      # /payment/create · /redirect · /inquiry/{value} · /refund · /response · /error
└── main.py            # app = FastAPI(...) + /health
```

## التشغيل والتشغيل التجريبي

```bash
pip install -r requirements.txt
cp .env.example .env      # املأ Tranportal ID / Password / Resource Key
uvicorn main:app --reload
```

فحص التطبيق نفسه دون خادم ولا شبكة (يمرّر الطلبات عبر ASGI مباشرة):

```bash
python tests/test_app_asgi.py   # 22 فحصًا: /health · OpenAPI · مسارات /payment و/admin
python tests/test_smoke.py      # 10 فحوص للتشفير والنماذج
pytest -q                       # 15 اختبارًا
python tests/test_admin.py      # 26 فحصًا: الأدوار · الأوامر · القفل · التدقيق
```

```bash
# رابط تحويل المتصفح إلى البوابة
curl -X POST localhost:8000/payment/redirect \
  -H 'content-type: application/json' \
  -d '{"amt":"10.50","id":"INV-2026-0001","action":"1"}'
```

## الاختبار

```bash
python tests/test_smoke.py     # فحص ذاتي بلا اعتماديات خارجية
pytest -q                      # 9 اختبارات — كلها ناجحة
```

## الصلاحيات الإدارية والأوامر

ثلاثة أدوار، كل دور له توكن في البيئة يُرسل كترويسة `X-Admin-Token`:

| الدور | التوكن | يملك |
|---|---|---|
| `viewer` | `ALRAJHI_VIEWER_TOKEN` | `whoami` · `status` · قائمة الأوامر · `/admin/state` |
| `operator` | `ALRAJHI_OPERATOR_TOKEN` | + `inquiry` · `refund` · `sync-config` |
| `admin` | `ALRAJHI_ADMIN_TOKEN` | + `lock` · `/admin/roles` · `/admin/audit` |

```bash
# تنفيذ أمر
curl -X POST localhost:8000/admin/commands \
  -H 'X-Admin-Token: {{admin_token}}' -H 'content-type: application/json' \
  -d '{"name":"lock","args":{"locked":true,"reason":"صيانة"}}'

# من أنا وما أوامري
curl localhost:8000/admin/whoami -H 'X-Admin-Token: {{viewer_token}}'
```

- أمر `lock` يوقف `/payment/create` و`/redirect` و`/refund` برد **423** فورًا؛ رفعه بـ `{"locked":false}`.
- كل تنفيذ أمر يُقيَّد في سجل تدقيق (آخر 500) على `/admin/audit`.
- التوكنات مقارنة بزمن ثابت، ولا تظهر كاملة في أي رد أو سجل (بصمة `adm…f3a2`).
- في `TEST` وغياب توكن الأدمن يُولَّد توكن للجلسة؛ في `PROD` تبقى الإدارة مقفلة حتى تُضبط.

```bash
python tests/test_admin.py   # 26 فحصًا للصلاحيات والأوامر والقفل والتدقيق
```

## الأمان

- لا مفاتيح في الكود؛ تُقرأ من `.env` أو البيئة.
- `.env` و`*.key` و`*.pem` مستثناة في `.gitignore`.
- لا تُطفئ `ALRAJHI_VERIFY_SSL` في الإنتاج.

## الرخصة

MIT. هذا الربط غير رسمي ولا يمثّل بنك الراجحي؛ راجع وثائق بوابة التاجر في عقدك.

