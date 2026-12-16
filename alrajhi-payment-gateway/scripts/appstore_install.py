"""يولّد AppStore/metadata/official.json من المصادر المحفوظة — دون شبكة.

نفس منطق scripts/appstore_official.py، لكن يُركَّب داخل المشروع ويعمل offline
، فتنصلح سلسلة «الملف مشتق من السكربت» إن غاب أي منهما.

المدخلات (من AppStore/appstore/):
  1472508112.json         iTunes Lookup ar_sa
  1472508112-en.json      iTunes Lookup بلا lang (الإنجليزية)
  version-history-ar.html صفحة apps.apple.com/... ?l=ar
المخرجات:
  AppStore/metadata/official.json
"""
import json
import re
import sys
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APPSTORE = ROOT / "AppStore"
LOOKUP_AR = APPSTORE / "appstore" / "1472508112.json"
LOOKUP_EN = APPSTORE / "appstore" / "1472508112-en.json"
PAGE_AR = APPSTORE / "appstore" / "version-history-ar.html"
OUT = APPSTORE / "metadata" / "official.json"

PAGE_URL = "https://apps.apple.com/sa/app/alrajhi-bank/id1472508112?see-all=reviews&platform=iphone"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))["results"][0]


def arabic_to_ascii(s):
    return "".join(str("٠١٢٣٤٥٦٧٨٩".index(c)) if c in "٠١٢٣٤٥٦٧٨٩" else c for c in s)


def text_of(html):
    html = re.sub(r"<!--\s*HTML_TAG_(START|END)\s*-->", "", html)
    html = re.sub(r"<br\s*/?>", "\n", html)
    html = re.sub(r"<[^>]+>", "", html)
    html = unescape(html).replace("\u00a0", " ").replace("\r", "")
    out, blank = [], True
    for ln in html.split("\n"):
        ln = ln.strip()
        if ln:
            out.append(ln)
            blank = False
        elif not blank:
            out.append("")
            blank = True
    return "\n".join(out).strip()


def stars_from_page(html):
    dist = {}
    for n, pct in re.findall(r'aria-label="([^"]*?)، (\d+)%"', html):
        label = n.replace("\u200f", "")
        if "نجمة واحدة" in label:
            key = 1
        else:
            digits = re.sub(r"\D", "", arabic_to_ascii(label))
            if not digits:
                continue
            key = int(digits[0])
        dist[key] = int(pct)
    return dict(sorted(dist.items(), reverse=True))


def versions_from_page(html):
    block = re.search(
        r'id="mostRecentVersion".*?<dialog.*?</dialog>.*?<div class="container  overview',
        html, re.S,
    )
    if not block:
        return []
    items = re.findall(
        r'<span class="svelte-epwvmp">(.*?)</span>.*?<span class="svelte-1t5dyc5">([\d.]+)</span>\s*'
        r'<time datetime="([\d-]+)"',
        block.group(0), re.S,
    )
    return [{"version": v, "date": d, "notes": text_of(n)} for n, v, d in items]


def reviews_from_page(html):
    out = []
    for card in re.finditer(
        r'<div class="container svelte-1b79zq6" aria-labelledby="review-(\d+)-title"(.*?)'
        r'(?=<div class="container svelte-1b79zq6"|<li class="shelf-grid__list-item'
        r'|<section id="mostRecentVersion"|\Z)',
        html, re.S,
    ):
        rid, chunk = card.group(1), card.group(2)
        title = re.search(r'class="title svelte-1b79zq6">(.*?)</h3>', chunk, re.S)
        stars = re.search(r'aria-label="([^"]+)"', chunk)
        date = re.search(r'<time class="date svelte-1b79zq6" datetime="([\d-]+)', chunk)
        author = re.search(r'<span class="author svelte-1b79zq6">(.*?)</span>', chunk, re.S)
        review = re.search(
            r'data-testid="truncate-text"[^>]*><!-- HTML_TAG_START -->(.*?)<!-- HTML_TAG_END -->',
            chunk, re.S,
        )
        dev = re.search(r'developer-response-container.*?<!-- HTML_TAG_START -->(.*?)<!-- HTML_TAG_END -->', chunk, re.S)
        n = arabic_to_ascii(re.sub(r"[^\d٠-٩]", "", stars.group(1).split("نجمة")[0])) if stars else ""
        out.append({
            "id": int(rid),
            "title": unescape(re.sub(r"<[^>]+>", "", title.group(1))).strip() if title else "",
            "stars": int(n) if n else None,
            "date": date.group(1) if date else "",
            "author": unescape(author.group(1)).strip() if author else "",
            "review": text_of(review.group(1)) if review else "",
            "developerResponse": text_of(dev.group(1)) if dev else "",
        })
    return out


def build():
    ar, en = load(LOOKUP_AR), load(LOOKUP_EN)
    html = PAGE_AR.read_text(encoding="utf-8", errors="replace")

    rate_m = re.search(r'class="stats__main svelte-z92vmb"[^>]*>([^<]+)<', html)
    count_m = re.search(r'amp-rating__rating-count-text">([^<]+)<', html)
    rank_m = re.search(r'scroll-link" href="#information".*?<span class="text-container svelte-qmqa7g">#(\d+)</span>', html, re.S)
    icon_m = re.search(r"/v4/([0-9a-f/]{20})/AppIcon", ar["artworkUrl512"])

    return {
        "source": {
            "page": "https://apps.apple.com/sa/app/alrajhi-bank/id1472508112?l=ar",
            "lookupAr": "https://itunes.apple.com/lookup?id=1472508112&country=sa&lang=ar_sa",
            "lookupEn": "https://itunes.apple.com/lookup?id=1472508112&country=sa",
            "reviewsPage": PAGE_URL,
        },
        "app": {
            "id": ar["trackId"],
            "name": ar["trackName"],
            "bundleId": ar["bundleId"],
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
            "iconId": icon_m.group(1) if icon_m else "",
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
            "countShown": count_m.group(1).replace("\u00a0", " ").strip() if count_m else "",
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


def main():
    official = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(official, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    print("versions:", len(official["versionHistory"]), "| distribution:", official["rating"]["distribution"])
    print("reviews on page:", official["reviewsShownOnPage"]["count"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
