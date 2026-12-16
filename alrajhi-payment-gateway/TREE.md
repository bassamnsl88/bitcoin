# شجرة ملفات alrajhi-payment-gateway

المسار الجذري: `Documents/projects/alrajhi-payment-gateway/`
الإحصاء: 27 مجلدًا (منها `.git`) · 46 ملفًا. مولَّد يدويًا؛ لتوليده آليًا: `python tests/check_tree.py`.

```text
alrajhi-payment-gateway/
├── .env.example                        # قالب متغيرات البيئة (يشمل توكنات الأدوار)
├── .gitignore
├── composer.json                       # مكتبة PHP · PSR-4 AlRajhi\ → src/
├── diagram.svg                         # مخطط البوابة
├── main.py                             # FastAPI app + /health
├── pytest.ini
├── README.md
├── TREE.md                             # هذا الملف
├── requirements.txt
│
├── app/                                # نسخة Python / FastAPI
│   ├── __init__.py
│   ├── admin_routes.py                 # /admin/whoami · /commands · /state · /audit · /roles
│   ├── auth.py                         # الأدوار viewer/operator/admin + التوكنات
│   ├── client.py                       # AES-256-CBC · رابط الدفع · استعلام · استرداد · رد البنك
│   ├── commands.py                     # بنية الأوامر: whoami · status · sync-config · inquiry · refund · lock
│   ├── config.py                       # الإعدادات من ALRAJHI_*
│   ├── models.py                       # PaymentRequest · RefundRequest · GatewayResult · رسائل الأخطاء
│   └── routes.py                       # /payment/*
│
├── src/                                # نسخة PHP (مكتبة)
│   ├── Config.php
│   ├── Encryption/
│   │   └── AesCrypt.php
│   ├── Exceptions/
│   │   └── GatewayException.php
│   ├── Http/
│   │   ├── Transport.php
│   │   ├── Controllers/
│   │   │   └── CallbackController.php
│   │   └── Requests/
│   │       └── PaymentRequest.php
│   └── Services/
│       ├── InquiryService.php
│       ├── PaymentService.php
│       └── RefundService.php
│
├── config/
│   └── alrajhi.php                     # إعدادات نسخة PHP
│
├── tests/
│   ├── check_tree.py                   # طبع الشجرة والتحقق منها
│   ├── test_admin.py                   # 41 فحصًا: الأدوار · الأوامر · القفل · التدقيق
│   ├── test_app_asgi.py                # 22 فحصًا: /health · OpenAPI · مسارات /payment و/admin
│   ├── test_appstore_install.py
│   ├── test_gateway.py
│   ├── test_smoke.py                   # 10 فحوص للتشفير والنماذج
│   ├── GatewayTest.php
│   └── smoke.php
│
├── scripts/                            # أدوات بيانات App Store
│   ├── appstore_install.py
│   ├── appstore_official.py
│   ├── appstore_preview.py
│   └── appstore_reviews.py
│
└── AppStore/                           # بيانات صفحة تطبيق الراجحي في App Store
    ├── README.md
    ├── app.jsx
    ├── index.html
    ├── preview.html
    ├── appstore/
    │   ├── 1472508112.json             # رد iTunes lookup (العربية)
    │   ├── 1472508112-en.json          # رد iTunes lookup (الإنجليزية)
    │   ├── reviews.json
    │   └── version-history-ar.html
    ├── metadata/
    │   ├── description-ar.md
    │   ├── metadata.json               # الملخص المشترك (1164 بايت)
    │   ├── official.json               # البيانات الرسمية الكاملة (وصف · صور · تقييمات · سجل الإصدارات)
    │   ├── release-notes.md
    │   └── reviews.md
    └── assets/
        ├── icon.png
        ├── iphone/
        │   └── 01.png … 06.png
        └── ipad/
            └── 01.jpg … 06.jpg
```
