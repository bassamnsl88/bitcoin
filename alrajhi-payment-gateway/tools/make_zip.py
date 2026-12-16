"""يضغط المشروع كاملًا — مع مجلد .git — في dist/alrajhi-payment-gateway-full.zip.

    python tools/make_zip.py --with-git

بدون --with-git: الأرشيف العادي بلا .git.
"""

from __future__ import annotations

import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREFIX = "alrajhi-payment-gateway"
SKIP_ALWAYS = {"dist", "__pycache__", ".pytest_cache", "node_modules"}
SKIP_EXT = {".pyc", ".pyo"}


def build(with_git: bool = False) -> tuple[str, int]:
    name = "alrajhi-payment-gateway-full.zip" if with_git else "alrajhi-payment-gateway.zip"
    out = os.path.join(ROOT, "dist", name)
    skip = set(SKIP_ALWAYS) if with_git else SKIP_ALWAYS | {".git"}
    os.makedirs(os.path.dirname(out), exist_ok=True)

    count = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for base, dirs, files in os.walk(ROOT):
            dirs[:] = sorted(d for d in dirs if d not in skip)
            for fname in sorted(files):
                if os.path.splitext(fname)[1] in SKIP_EXT:
                    continue
                full = os.path.join(base, fname)
                z.write(full, os.path.join(PREFIX, os.path.relpath(full, ROOT)))
                count += 1
    return out, count


def main() -> int:
    with_git = "--with-git" in sys.argv
    out, count = build(with_git)
    with zipfile.ZipFile(out) as z:
        entries = z.namelist()
        bad = z.testzip()
    git_files = sum(1 for e in entries if "/.git/" in e)
    print(f"الأرشيف: dist/{os.path.basename(out)}")
    print(f"الملفات: {count} · المدخلات: {len(entries)} · السلامة: {bad or 'سليم'}")
    print(f"ملفات .git: {git_files}")
    print(f"الحجم: {os.path.getsize(out)} بايت")
    return 0 if bad is None and count == len(entries) else 1


if __name__ == "__main__":
    raise SystemExit(main())
