"""استخراج بيانات صفحة App Store الرسمية (النسخة العربية + الإنجليزية).

المصادر:
  AppStore/appstore/1472508112.json      iTunes Lookup (country=sa, lang=ar_sa)
  AppStore/appstore/1472508112-en.json   iTunes Lookup (country=sa, بلا lang -> الإنجليزية)
  AppStore/appstore/version-history-ar.html  صفحة apps.apple.com/sa/app/alrajhi-bank/id1472508112?l=ar

المخرجات:
  AppStore/metadata/official.json

التشغيل: بلا وسائط (يقرأ المسارات الافتراضية).
"""
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APPSTORE = ROOT / "AppStore"
LOOKUP_AR = APPSTORE / "appstore" / "1472508112.json"
LOOKUP_EN = APPSTORE / "appstore" / "1472508112-en.json"
PAGE_AR = APPSTORE / "appstore" / "version-history-ar.html"
OUT = APPSTORE / "metadata" / "official.json"

PAGE_URL = "https://apps.apple.com/sa/app/alrajhi-bank/id1472508112?see-all=reviews&platform=iphone"

LOOKUP_AR_URL = "https://itunes.apple.com/lookup?id=1472508112&country=sa&lang=ar_sa"
LOOKUP_EN_URL = "https://itunes.apple.com/lookup?id=1472508112&country=sa"
PAGE_AR_URL = "https://apps.apple.com/sa/app/alrajhi-bank/id1472508112?l=ar"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))["results"][0]


def arabic_number_digits(s):
    digits = "٠١٢٣٤٥٦٧٨٩"
    return "".join(str(digits.index(c)) if c in digits else c for c in s)


def text_of(html):
    html = re.sub(r"<!--\s*HTML_TAG_(START|END)\s*-->", "", html)
    html = re.sub(r"<br\s*/?>", "\n", html)
    html = re.sub(r"<[^>]+>", "", html)
    html = unescape(html).replace("\u00a0", " ").replace("\r", "")
    lines = [ln.strip() for ln in html.split("\n")]
    out, blank = [], True
    for ln in lines:
        if ln:
            out.append(ln)
            blank = False
        elif not blank:
            out.append("")
            blank = True
    return "\n".join(out).strip()


def stars_from_page(html):
    """توزيع النجوم كما تعرضه صفحة المتجر (aria-label=\"5 نجوم، 85%\")."""
    dist = {}
    for n, pct in re.findall(r'aria-label="([^"]*?)، (\d+)%"', html):
        m = re.search(r"\d|نجمة|نجوم", n)
        if not m:
            continue
        digits = arabic_number_digits(re.sub(r"[^\d٠-٩]", "", n.split("،")[0]))
        key = int(digits) if digits else 1
        dist[key] = int(pct)
    return dict(sorted(dist.items(), reverse=True))


def versions_from_page(html):
    """سجل الإصدارات: version + datetime + الملاحظات."""
    block = re.search(
        r'id="mostRecentVersion".*?<dialog.*?</dialog>.*?<div class="container  overview',
        html,
        re.S,
    )
    if not block:
        return []
    body = block.group(0)
    items = re.findall(
        r'<span class="svelte-epwvmp">(.*?)</span>.*?<span class="svelte-1t5dyc5">([\d.]+)</span>\s*'
        r'<time datetime="([\d-]+)"',
        body,
        re.S,
    )
    return [
        {"version": v, "date": d, "notes": text_of(n)}
        for n, v, d in items
    ]


def reviews_from_page(html):
    """بطاقات المراجعات الظاهرة في الصفحة (العنوان/النجوم/التاريخ/الكاتب/النص).

    النصوص الطويلة مسموح بها لأن الملف وسيط داخلي؛ الصفحة لا تعرضها خامًا.
    """
    out = []
    for card in re.finditer(r'<div class="container svelte-1b79zq6" aria-labelledby="review-(\d+)-title"(.*?)(?=<div class="container svelte-1b79zq6"|<li class="shelf-grid__list-item[^"]*" data-test-id="shelf-grid-list-item|<section id="mostRecentVersion"|\Z)', html, re.S):
        rid, chunk = card.group(1), card.group(2)
        title = re.search(r'class="title svelte-1b79zq6">(.*?)</h3>', chunk.strip() and chunk, re.S)
        title = unescape(re.sub(r"<[^>]+>", "", title.group(1))).strip() if title else ""
        stars = re.search(r'aria-label="([^"]+)"', chunk)
        stars_n = arabic_number_digits(re.sub(r"[^\d٠-٩]", "", stars.group(1).split("نجمة")[0])) if stars else ""
        date = re.search(r'<time class="date svelte-1b79zq6" datetime="([\d-]+)', chunk)
        author = re.search(r'<span class="author svelte-1b79zq6">(.*?)</span>', chunk, re.S)
        review = re.search(r'data-testid="truncate-text"[^>]*><!-- HTML_TAG_START -->(.*?)<!-- HTML_TAG_END -->', chunk, re.S)
        dev = re.search(r'developer-response-container.*?<!-- HTML_TAG_START -->(.*?)<!-- HTML_TAG_END -->', chunk, re.S)
        out.append({
            "id": int(rid),
            "title": title,
            "stars": int(stars_n) if stars_n else None,
            "date": date.group(1) if date else "",
            "author": unescape(author.group(1)).strip() if author else "",
            "review": text_of(review.group(1)) if review else "",
            "developerResponse": text_of(dev.group(1)) if dev else "",
        })
    return out


def arabic_to_ascii(s):
    return "".join(str("٠١٢٣٤٥٦٧٨٩".index(c)) if c in "٠١٢٣٤٥٦٧٨٩" else c for c in s)


def output_name(value, key=None):
    return str(key) if key is not None else value


def fetch_sources():
    """الشبكة هنا فقط: يجلب Lookup (عربي/إنجليزي) وصفحة المتجر ويحفظها."""
    for url, dest in (
        (LOOKUP_AR_URL, LOOKUP_AR),
        (LOOKUP_EN_URL, LOOKUP_EN),
        (PAGE_AR_URL, PAGE_AR),
    ):
        dest.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=30) as r:
            dest.write_bytes(r.read())
        print(f"fetched {dest.relative_to(ROOT)}  ({dest.stat().st_size} B)")
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def download_screenshots(ar):
    """ينزّل صور mzstatic إلى assets/ بنفس ترتيب Apple."""
    saved = []
    for sub, urls, ratio in (
        ("iphone", ar["screenshotUrls"], "600x1334bb-60.jpg"),
        ("ipad", ar["ipadScreenshotUrls"], "360x480bb.jpg"),
    ):
        for i, url in enumerate(urls, 1):
            big = re.sub(r"/\d+x\d+bb(-\.+)?\.(png|jpg|PNG)$", "/" + ratio, url)
            ext = "png" if sub == "iphone" else "jpg"
            dest = APPSTORE / "assets" / sub / f"{i:02d}.{ext}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(big, timeout=30) as r:
                dest.write_bytes(r.read())
            saved.append(str(dest.relative_to(ROOT)))
    return saved


def main():
    offline = "--offline" in sys.argv
    fetched_at = None
    if not offline:
        fetched_at = fetch_sources()
    ar, en = load(LOOKUP_AR), load(LOOKUP_EN)
    html = PAGE_AR.read_text(encoding="utf-8", errors="replace")
    shots = [] if offline else download_screenshots(ar)

    rating_count = f'{ar["userRatingCount"]:,}'.replace(",", ".")
    bundle = ar["bundleId"]
    icon_id = re.search(r"/v4/([0-9a-f/]{20})/AppIcon", ar["artworkUrl512"])
    rate_m = re.search(r'<div class="stats__main svelte-z92vmb"[^>]*>([^<]+)<', html)
    count_m = re.search(r'amp-rating__rating-count-text">([^<]+)<', html)
    rank_m = re.search(r'scroll-link" href="#information".*?<span class="text-container svelte-qmqa7g">#(\d+)</span>', html, re.S)
    rank_m = rank_m or re.search(r'#(\d+)</span>', html)

    official = {
        "source": {
            "page": "https://apps.apple.com/sa/app/alrajhi-bank/id1472508112?l=ar",
            "lookupAr": "https://itunes.apple.com/lookup?id=1472508112&country=sa&lang=ar_sa",
            "lookupEn": "https://itunes.apple.com/lookup?id=1472508112&country=sa",
            "reviewsPage": PAGE_URL,
            "fetchedAt": fetched_at,
        },
        "app": {
            "id": ar["trackId"],
            "name": ar["trackName"],
            "bundleId": bundle,
            "category": ar["primaryGenreName"],
            "categoryAr": ar["genres"][0],
            "price": ar["formattedPrice"],
            "sizeBytes": int(ar["fileSizeBytes"]),
            "sizeMB": round(int(ar["fileSizeBytes"]) / 1_000_000, 1),
            "sizeMiB": round(int(ar["fileSizeBytes"]) / 1024 / 1024, 1),
            "version": ar["version"],
            "versionDate": ar["currentVersionReleaseDate"],
            "releaseDate": ar["releaseDate"],
            "minimumOs": ar["minimumOsVersion"],
            "devices": "iPhone · iPad · iPod touch · Apple Vision",
            "languages": "العربية والإنجليزية",
            "languageCodes": ar["languageCodesISO2A"],
            "ageRating": ar["contentAdvisoryRating"],
            "seller": ar["sellerName"],
            "sellerId": ar["artistId"],
            "genres": ar["genres"],
            "chart": {
                "position": int(rank_m.group(1)) if rank_m else None,
                "chart": "الأكثر تحميلًا · خدمات مالية (App Store السعودية)",
            },
            "iconUrl": ar["artworkUrl512"],
            "iconFile": "AppStore/assets/icon.png",
            "iconId": icon_id.group(1) if icon_id else "",
        },
        "ar": {
            "description": ar["description"],
            "releaseNotes": ar["releaseNotes"],
            "screenshotCount": {"iPhone": len(ar["screenshotUrls"]), "iPad": len(ar["ipadScreenshotUrls"])},
            "screenshots": {"iPhone": ar["screenshotUrls"], "iPad": ar["ipadScreenshotUrls"]},
        },
        "en": {
            "description": en["description"],
            "releaseNotes": en["releaseNotes"],
            "version": en["version"],
            "versionDate": en["currentVersionReleaseDate"],
            "screenshotCount": {"iPhone": len(en["screenshotUrls"]), "iPad": len(en["ipadScreenshotUrls"])},
            "screenshots": {"iPhone": en["screenshotUrls"], "iPad": en["ipadScreenshotUrls"]},
        },
        "rating": {
            "average": round(float(ar["averageUserRating"]), 1),
            "averageShown": rate_m.group(1).strip() if rate_m else "",
            "count": ar["userRatingCount"],
            "countShown": count_m.group(1).replace("\u00a0", " ").strip() if count_m else rating_count,
            "distribution": {str(k): v for k, v in stars_from_page(html).items()},
        },
        "privacy": {
            "linked": ["بيانات تشخيص أخرى"],
            "purposes": ["تحليلات", "تخصيص المنتج", "وظيفة التطبيق"],
            "policy": "https://www.alrajhibank.com.sa/Privacy-Notice",
        },
        "versionHistory": versions_from_page(html),
        "reviewsShownOnPage": {
            "count": len(reviews_from_page(html)),
            "link": PAGE_URL,
            "all": reviews_from_page(html),
        },
        "contact": {
            "phone": "+966 11 2116000",
            "address": "8467 طريق الملك فهد-حي المروج، وحدة رقم (1)، الرياض، 122630 – 2743",
        },
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(official, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    print("versions:", len(official["versionHistory"]), "latest:", official["versionHistory"][:1])
    print("distribution:", official["rating"]["distribution"])
    print("reviews on page:", official["reviewsShownOnPage"]["count"])
    print("screenshots:", len(shots))


if __name__ == "__main__":
    main()
