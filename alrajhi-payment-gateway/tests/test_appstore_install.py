"""تثبيت داخلي: يتحقق أن سلسلة App Store مكتملة وأن كل ملف مشتق موجود.

  python -m tests.test_appstore_install     (أو pytest tests/test_appstore_install.py)

لا يخرج إلى الشبكة. يفحص:
  1) ملفات المصدر (Lookup عربي + إنجليزي، صفحة المتجر المحفوظة)
  2) scripts/appstore_official.py و appstore_preview.py و appstore_install.py
  3) AppStore/metadata/official.json — الحقول الأساسية ومطابقتها لملف Lookup
  4) AppStore/preview.html — يضمّن الإصدار 7.8.4 وتوزيع النجوم والصور المحلية
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APPSTORE = ROOT / "AppStore"

SOURCES = [
    "AppStore/appstore/1472508112.json",
    "AppStore/appstore/1472508112-en.json",
    "AppStore/appstore/version-history-ar.html",
]
SCRIPTS = [
    "scripts/appstore_official.py",
    "scripts/appstore_preview.py",
    "scripts/appstore_install.py",
]
DERIVED = ["AppStore/metadata/official.json", "AppStore/preview.html"]


def _read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_sources_exist():
    for rel in SOURCES + SCRIPTS + DERIVED:
        assert (ROOT / rel).is_file(), f"مفقود: {rel}"


def test_scripts_are_offline_ready():
    """التركيب الداخلي بلا شبكة: البناء والتحقق لا يخرجان إليها."""
    for rel in ("scripts/appstore_install.py", "scripts/appstore_preview.py"):
        src = _read(rel)
        assert "urllib" not in src and "import requests" not in src and "fetch(" not in src, rel
    # الجالب الوحيد للشبكة: وضعه offline متاح ويستخدمه التركيب الداخلي.
    src = _read("scripts/appstore_official.py")
    assert '"--offline" in sys.argv' in src


def test_official_json_matches_lookup():
    official = json.loads(_read("AppStore/metadata/official.json"))
    lookup = json.loads(_read("AppStore/appstore/1472508112.json"))["results"][0]

    assert official["app"]["id"] == lookup["trackId"] == 1472508112
    assert official["app"]["bundleId"] == lookup["bundleId"] == "sa.alrajhibank.retailapp"
    assert official["app"]["version"] == lookup["version"] == "7.8.4"
    assert official["app"]["sizeBytes"] == int(lookup["fileSizeBytes"])
    assert official["app"]["sizeMB"] == round(int(lookup["fileSizeBytes"]) / 1e6, 1)
    assert official["ar"]["releaseNotes"] == lookup["releaseNotes"]
    assert official["rating"]["average"] == round(lookup["averageUserRating"], 1)
    assert official["rating"]["count"] == lookup["userRatingCount"]


def test_official_json_fields():
    official = json.loads(_read("AppStore/metadata/official.json"))
    assert official["rating"]["distribution"] == {"5": 85, "4": 6, "3": 3, "1": 5}
    # Apple يعرض 4 لقطات iPhone للنسخة العربية (6 بالإنجليزية) و6 للـ iPad.
    assert official["ar"]["screenshotCount"] == {"iPhone": 4, "iPad": 6}
    assert official["en"]["screenshotCount"] == {"iPhone": 6, "iPad": 6}
    assert official["app"]["chart"]["position"] == 5
    assert official["versionHistory"][0]["version"] == "7.8.4"
    assert len(official["versionHistory"]) == 25
    assert official["reviewsShownOnPage"]["count"] == len(official["reviewsShownOnPage"]["all"]) == 4
    assert official["privacy"]["purposes"] == ["تحليلات", "تخصيص المنتج", "وظيفة التطبيق"]


def test_preview_html_ties_to_data():
    html = _read("AppStore/preview.html")
    official = json.loads(_read("AppStore/metadata/official.json"))
    assert "7.8.4" in html
    assert official["app"]["name"] in html
    for n in ("85%", "6%", "3%", "5%"):
        assert n in html, n
    assert html.count("AppStore/assets/iphone/") == len(official["ar"]["screenshots"]["iPhone"])
    assert html.count("AppStore/assets/ipad/") == official["ar"]["screenshotCount"]["iPad"]
    assert not re.search(r"<[^>]+>github\.com/bassam", html)


def test_assets_exist():
    for i in range(1, 7):
        assert (APPSTORE / "assets/iphone" / f"0{i}.png").is_file()
        assert (APPSTORE / "assets/ipad" / f"0{i}.jpg").is_file()
    assert (APPSTORE / "assets/icon.png").is_file()


def test_install_script_regenerates_identically():
    """السكربت offline يعيد توليد نفس البيانات بالضبط.

    يُستورد للتحقق بدل تشغيل عملية منفصلة (لا عمليات هنا).
    """
    sys.path.insert(0, str(ROOT / "scripts"))
    import appstore_install

    before = json.loads(_read("AppStore/metadata/official.json"))
    assert appstore_install.build() == before
