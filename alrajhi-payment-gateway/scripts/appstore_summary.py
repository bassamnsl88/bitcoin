"""يبني AppStore/metadata/metadata.json من رد iTunes Lookup الحالي (الصفحة الرسمية).

المصدر: AppStore/appstore/lookup-live-ar.json  (يُجلب من
https://itunes.apple.com/lookup?id=1472508112&country=sa&lang=ar_sa)

    python scripts/appstore_summary.py
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOOKUP = os.path.join(ROOT, "AppStore", "appstore", "lookup-live-ar.json")
OUT = os.path.join(ROOT, "AppStore", "metadata", "metadata.json")


def main() -> int:
    with open(LOOKUP, encoding="utf-8") as fh:
        app = json.load(fh)["results"][0]

    size = int(app["fileSizeBytes"])
    summary = {
        "trackName": app["trackName"],
        "trackId": app["trackId"],
        "bundleId": app["bundleId"],
        "version": app["version"],
        "currentVersionReleaseDate": app["currentVersionReleaseDate"],
        "releaseDate": app["releaseDate"],
        "minimumOsVersion": app["minimumOsVersion"],
        "fileSizeBytes": size,
        "fileSizeHuman": f"{round(size / 1024 / 1024, 1)} MiB",
        "price": float(app["price"]),
        "formattedPrice": app["formattedPrice"],
        "currency": app["currency"],
        "averageUserRating": round(float(app["averageUserRating"]), 4),
        "userRatingCount": app["userRatingCount"],
        "contentAdvisoryRating": app["contentAdvisoryRating"],
        "genres": app["genres"],
        "languages": app["languageCodesISO2A"],
        "sellerName": app["sellerName"],
        "artistId": app["artistId"],
        "country": "sa",
        "trackViewUrl": "https://apps.apple.com/sa/app/alrajhi-bank/id1472508112?l=ar",
        "features": app.get("features", []),
        "screenshotCount": {
            "iphone": len(app.get("screenshotUrls", [])),
            "ipad": len(app.get("ipadScreenshotUrls", [])),
        },
        "releaseNotes": app["releaseNotes"],
        "contact": {
            "phone": "+966 11 2116000",
            "address": "8467 طريق الملك فهد-حي المروج، وحدة رقم (1)، الرياض، 122630 – 2743",
        },
        "extractedFrom": "https://itunes.apple.com/lookup?id=1472508112&country=sa&lang=ar_sa",
        "extractedAt": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    }

    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")

    print(f"wrote {os.path.relpath(OUT, ROOT)}")
    print(f"version: {summary['version']} · rating: {summary['averageUserRating']} "
          f"({summary['userRatingCount']:,}) · {summary['fileSizeHuman']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
