# شجرة App Store — alrajhi bank

## التركيب الداخلي (بلا شبكة)

```
python scripts/appstore_install.py        # يبني metadata/official.json من ملفات المصدر المحفوظة
python -m pytest tests/test_appstore_install.py -q   # 7 فحوصات للربط بين الملفات
python scripts/appstore_preview.py        # يبني preview.html من نفس البيانات
```

`scripts/appstore_official.py` هو الجالب الوحيد من الشبكة (وضع `--offline` منه يشغّل ما بدونه).
ملف المصدر الإنجليزي: `appstore/1472508112-en.json`، وصفحة المتجر المحفوظة: `appstore/version-history-ar.html`.

مصدر البيانات: صفحة App Store الرسمية (sa، ar) وiTunes Lookup API،
الإصدار **7.8.4** (تاريخ الإصدار 2026-12-12) — منطقة sa، اللغة ar_sa.

```
alrajhi bank (sa.alrajhibank.retailapp)
├── appstore/
│   ├── 1472508112.json     # Lookup (ar_sa) — المصدر الأساسي
│   ├── 1472508112-en.json  # Lookup نفسه باللغة الإنجليزية
│   ├── version-history-ar.html  # صفحة المتجر العربية كما نُزّلت (توزيع النجوم + 25 إصدارًا)
│   └── reviews.json        # آخر 50 تقييمًا من RSS
├── metadata/
│   ├── official.json       # كل ما تعرضه الصفحة الرسمية: تقييم · توزيع · إصدارات · خصوصية
│   ├── description-ar.md   # الوصف الرسمي كما هو
│   ├── metadata.json       # حقول أساسية (bundle, version, size, rating, compatibility)
│   ├── reviews.md          # جدول التقييمات (نجوم · النسخة · العنوان)
│   └── release-notes.md    # ملاحظات الإصدار
└── assets/
    ├── icon.png            # 512×512
    ├── iphone/01..06.png   # لقطات Apple العربية (6 ملفات؛ الصفحة العربية تعرض 4 منها)
    └── ipad/01..06.jpg     # لقطات شاشة
```

صفحات العرض: `preview.html` (نسخة صفحة المتجر) و`index.html` (ملخص) و`app.jsx` (لوحة MVP).

## ملاحظات الاستخراج (Fri 2026-12-12 12:43 UTC)

- **iPhone: 4 لقطات** تعرضها الصفحة العربية، مقابل 6 في النسخة الإنجليزية (en). الاختلاف حقيقي في بيانات Apple لا نقص في الاستخراج.
- **iPad: 6 لقطات** بالعربية.
- **icon.png** محفوظ امتداد `.png` لأنه تحويل JPG من Apple، البايتات JPEG.
- **reviews.json**: 50 تقييمًا فقط هي المتاحة في الصفحة الأولى من RSS؛ توجد صفحات 2–10.
- التقييمات لم تُنظّف من التعليقات المسيئة، فهي نص المستخدمين كما هو.
