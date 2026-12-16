"""يفكّ الأرشيف ويتحقق منه: يبني dist/alrajhi-payment-gateway.zip من كامل
المشروع، يفكّه إلى dist/extracted/، ويقارن كل مدخل بايتًا ببايت مع ملفه الأصلي.

    python tools/verify_zip.py
"""

from __future__ import annotations

import os
import shutil
import zipfile

PREFIX = "alrajhi-payment-gateway"
SKIP_DIRS = {"dist", ".git", "__pycache__", ".pytest_cache", "node_modules"}
SKIP_EXT = {".pyc", ".pyo"}


def main() -> int:
    root = os.getcwd()  # جذر المشروع = مجلد العمل في هذه البيئة
    archive = os.path.join(root, "dist", "alrajhi-payment-gateway.zip")
    dest = os.path.join(root, "dist", "extracted")
    os.makedirs(os.path.dirname(archive), exist_ok=True)

    count = 0
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for base, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(files):
                if os.path.splitext(name)[1] in SKIP_EXT:
                    continue
                full = os.path.join(base, name)
                z.write(full, os.path.join(PREFIX, os.path.relpath(full, root)))
                count += 1

    shutil.rmtree(dest, ignore_errors=True)
    with zipfile.ZipFile(archive) as z:
        bad = z.testzip()
        entries = z.namelist()
        z.extractall(dest)

    base_dir = os.path.join(dest, PREFIX)
    differ: list[str] = []
    checked = 0
    for entry in entries:
        rel = entry[len(PREFIX) + 1:]
        if not rel:
            continue
        with open(os.path.join(base_dir, rel), "rb") as fh:
            got = fh.read()
        with open(os.path.join(root, rel), "rb") as fh:
            want = fh.read()
        checked += 1
        if got != want:
            differ.append(rel)

    print(f"الأرشيف: dist/{os.path.basename(archive)} · {os.path.getsize(archive)} بايت")
    print(f"الملفات المضغوطة: {count} · المدخلات: {len(entries)} · السلامة: {bad or 'سليم'}")
    print(f"فُكّ إلى: dist/extracted/{PREFIX}/")
    print(f"مطابق بايتًا ببايت: {checked - len(differ)} من {checked}")
    print(f"مختلف: {len(differ)}")
    for rel in differ[:20]:
        print("  " + rel)
    return 0 if bad is None and not differ else 1


if __name__ == "__main__":
    raise SystemExit(main())
