"""يستخرج تقييمات App Store من RSS إلى جدول Markdown.

    python scripts/appstore_reviews.py AppStore/appstore/reviews.json AppStore/metadata/reviews.md
"""

from __future__ import annotations

import json
import pathlib
import sys


def rows(feed: dict) -> list[dict]:
    entries = feed.get("feed", {}).get("entry", [])
    out = []
    for e in entries:
        if "im:rating" not in e:  # أول عنصر في RSS يكون بيانات التطبيق نفسه
            continue
        out.append(
            {
                "rating": int(e["im:rating"]["label"]),
                "version": e.get("im:version", {}).get("label", ""),
                "date": e.get("updated", {}).get("label", "")[:10],
                "author": e.get("author", {}).get("name", {}).get("label", ""),
                "title": e.get("title", {}).get("label", "").replace("|", "\\|"),
                "content": e.get("content", {}).get("label", "").replace("\n", " ").replace("|", "\\|"),
            }
        )
    return out


def render(items: list[dict]) -> str:
    stars = [i["rating"] for i in items]
    dist = {n: stars.count(n) for n in range(1, 6)}
    avg = round(sum(stars) / len(stars), 2) if stars else 0.0
    lines = [
        "# تقييمات App Store — alrajhi bank",
        "",
        f"عدد التقييمات المستخرجة: **{len(items)}** · المتوسط: **{avg}** من 5",
        "",
        "| النجوم | العدد |",
        "|:--:|--:|",
    ]
    for n in range(5, 0, -1):
        lines.append(f"| {'★' * n} | {dist[n]} |")

    lines += ["", "## أحدث التقييمات", "", "| التاريخ | ★ | النسخة | العنوان | النص |", "|---|:--:|---|---|---|"]
    for i in items:
        lines.append(f"| {i['date']} | {i['rating']} | {i['version']} | {i['title']} | {i['content'][:160]} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    feed = json.loads(pathlib.Path(argv[1]).read_text(encoding="utf-8"))
    items = rows(feed)
    out = pathlib.Path(argv[2])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(items), encoding="utf-8")
    print(f"✅ {len(items)} تقييمًا → {out}")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:  # مشغّل التطبيق لا يمرّر sys.argv
        args = ["AppStore/appstore/reviews.json", "AppStore/metadata/reviews.md"]
    raise SystemExit(main(["script", *args]))
