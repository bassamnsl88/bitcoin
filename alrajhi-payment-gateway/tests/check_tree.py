"""يتحقّق من اكتمال شجرة AppStore والمشروع، ويطابق البيانات المحفوظة مع بيانات Apple الحيّة.

    python tests/check_tree.py            # فحص محلي فقط
    python tests/check_tree.py --online   # + مقارنة مع iTunes Lookup API

يرجع 0 إن كانت كل الفحوص ناجحة، و1 إن فشل واحد أو أكثر.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
STORE = ROOT / "AppStore"

EXPECTED = [
    "AppStore/README.md",
    "AppStore/appstore/1472508112.json",
    "AppStore/appstore/reviews.json",
    "AppStore/metadata/metadata.json",
    "AppStore/metadata/reviews.md",
    "AppStore/metadata/release-notes.md",
    "AppStore/metadata/description-ar.md",
    "AppStore/assets/icon.png",
    *[f"AppStore/assets/iphone/0{i}.png" for i in range(1, 5)],
    *[f"AppStore/assets/ipad/0{i}.jpg" for i in range(1, 7)],
]

failures: list[str] = []


checks_run = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global checks_run
    checks_run += 1
    print(("✅ " if ok else "✘  ") + name + ("" if ok else f"  — {detail}"))
    if not ok:
        failures.append(name)


def siblings(suffix: str) -> list[pathlib.Path]:
    """ملفات بنفس الامتداد خارج AppStore — أثر نقل ناقص."""
    out = []
    for p in ROOT.glob(f"*{suffix}"):
        if p.is_file():
            out.append(p)
    return out


# ---------------------------------------------------------------- 1) الوجود
missing = [rel for rel in EXPECTED if not (ROOT / rel).is_file()]
check(f"كل الملفات المتوقعة موجودة ({len(EXPECTED)})", not missing, ", ".join(missing))

stray = siblings(".png") + siblings(".jpg")
check("لا صور سائبة في جذر المشروع", not stray, ", ".join(p.name for p in stray))

# JSON لم يكن في الجذر أصلًا؛ نتحقق أنه لم يبق أثر لملفات AppStore خارجها
stray_json = [p for p in siblings(".json") if p.name not in {"composer.json"}]
check("لا JSON سائب في جذر المشروع", not stray_json, ", ".join(p.name for p in stray_json))

# صور لا يُسمح بتكرارها في root
check("الأيقونة حجم > 0", (STORE / "assets/icon.png").stat().st_size > 0 if (STORE / "assets/icon.png").exists() else False)

# ------------------------------------------------------- 2) صور سليمة البنية
def image_kind(path: pathlib.Path) -> str:
    head = path.read_bytes()[:8]
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8"):
        return "jpeg"
    return "unknown"


for rel in EXPECTED:
    if rel.endswith((".png", ".jpg")):
        p = ROOT / rel
        if not p.is_file():
            continue
        kind = image_kind(p)
        check(f"صورة سليمة: {rel}", kind in {"png", "jpeg"}, f"نوع غير معروف ({p.stat().st_size} بايت)")

# ---------------------------------------------------------------- 3) JSON
app = json.loads((STORE / "appstore/1472508112.json").read_text(encoding="utf-8"))
results = app.get("results") or []
check("ملف App Store يحمل نتيجة واحدة", len(results) == 1, str(len(results)))
r = results[0] if results else {}
check("معرّف التطبيق 1472508112", r.get("trackId") == 1472508112, str(r.get("trackId")))
check("حزمة التطبيق صحيحة", r.get("bundleId") == "sa.alrajhibank.retailapp", str(r.get("bundleId")))
check("إصدار معلن", bool(r.get("version")), str(r.get("version")))
check("وصف غير فارغ", len(r.get("description") or "") > 200, str(len(r.get("description") or "")))
check("عدد لقطات iPhone مطابق للمحفوظ (4 أو 6)", len(r.get("screenshotUrls") or []) in {4, 6},
      str(len(r.get("screenshotUrls") or [])))

feed = json.loads((STORE / "appstore/reviews.json").read_text(encoding="utf-8"))
entries = feed.get("feed", {}).get("entry", [])
rated = [e for e in entries if "im:rating" in e]
check("RSS التقييمات يحوي تقييمات", len(rated) >= 40, str(len(rated)))

md = (STORE / "metadata/reviews.md").read_text(encoding="utf-8")
check("reviews.md يذكر العدد الصحيح", f"**{len(rated)}**" in md, "عدد غير مطابق")
check("reviews.md يحوي جدول التوزيع", "★★★★★" in md)

meta = json.loads((STORE / "metadata/metadata.json").read_text(encoding="utf-8"))
check("metadata.json يطابق المصدر (trackId)", meta.get("trackId") == r.get("trackId"), str(meta.get("trackId")))
check("metadata.json يطابق المصدر (bundleId)", meta.get("bundleId") == r.get("bundleId"), str(meta.get("bundleId")))

desc = (STORE / "metadata/description-ar.md").read_text(encoding="utf-8")
check("الوصف العربي محفوظ كاملًا", "تطبيق \" الراجحي \" الجديد كلياً" in desc and len(desc) > 800,
      f"{len(desc)} حرفًا")

# ------------------------------------------------------- 4) المشروع يصحّ
try:
    sys.path.insert(0, str(ROOT))
    from app.client import AlRajhiClient  # noqa: E402
    from app.config import Settings  # noqa: E402

    c = AlRajhiClient(Settings(tranportal_id="t", tranportal_password="p",
                               resource_key="0123456789abcdef0123456789abcdef"))
    check("تشفير/فك التشفير يعمل", c.decrypt(c.encrypt("action=1&amt=10.00")) == "action=1&amt=10.00")
except Exception as exc:  # noqa: BLE001
    check("تشفير/فك التشفير يعمل", False, repr(exc))

# ---------------------------------------------------------------- 5) أونلاين
if "--online" in sys.argv:
    try:
        with urllib.request.urlopen(
            "https://itunes.apple.com/lookup?id=1472508112&country=sa&lang=ar_sa", timeout=30
        ) as resp:
            live = json.loads(resp.read().decode())["results"][0]
        for key in ("trackId", "bundleId"):
            check(f"مطابقة حيّة: {key}", live.get(key) == r.get(key),
                  f"{live.get(key)} ≠ {r.get(key)}")
        check("مطابقة حيّة: عدد لقطات iPhone", len(live.get("screenshotUrls") or []) == len(r.get("screenshotUrls") or []),
              f"{len(live.get('screenshotUrls') or [])} ≠ {len(r.get('screenshotUrls') or [])}")
        print(f"   الإصدار الحيّ: {live.get('version')} · المحفوظ: {r.get('version')}")
    except Exception as exc:  # noqa: BLE001
        check("الاتصال بـ Apple", False, repr(exc))

print()
if failures:
    print(f"فشل {len(failures)} من {checks_run} فحصًا: " + "; ".join(failures))
    raise SystemExit(1)
print(f"الشجرة مكتملة وسليمة — {checks_run} فحصًا نجحت كلها.")
