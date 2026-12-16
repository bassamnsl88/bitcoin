"""يرفع المشروع إلى GitHub عبر Contents API (يعمل على مستودع فارغ).

    python tools/push_github.py
"""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request

TOKEN = os.environ.get("GITHUB_TOKEN", "") or os.environ.get("github_token", "")
REPO = "bassamnsl88/alrajhi-payment-gateway"
API = "https://api.github.com"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"dist", ".git", "__pycache__", ".pytest_cache", "node_modules"}
SKIP_EXT = {".pyc", ".pyo"}
MESSAGE = "Initial commit: بوابة الراجحي (Python/FastAPI + PHP) مع الصلاحيات الإدارية وبيانات App Store"


def call(method, path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={
            "Authorization": "Bearer " + TOKEN,
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "tester-agent",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:600]
        raise SystemExit(f"{method} {path} → {exc.code}: {detail}")


def collect(root):
    files = []
    for base, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(names):
            if os.path.splitext(name)[1] in SKIP_EXT:
                continue
            full = os.path.join(base, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            with open(full, "rb") as fh:
                files.append((rel, fh.read()))
    return files


def existing_sha(rel):
    req = urllib.request.Request(
        f"{API}/repos/{REPO}/contents/{rel}?ref=main",
        headers={"Authorization": "Bearer " + TOKEN, "User-Agent": "tester-agent"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read()).get("sha")
    except urllib.error.HTTPError:
        return None


def put_file(rel, content, message):
    payload = {
        "message": message,
        "content": base64.b64encode(content).decode(),
        "branch": "main",
    }
    sha = existing_sha(rel)
    if sha:
        payload["sha"] = sha
    return call("PUT", f"/repos/{REPO}/contents/{rel}", payload)


def main():
    if not TOKEN:
        raise SystemExit("التوكن غير مضبوط في variables[github_token].")

    files = collect(ROOT)
    files.sort(key=lambda item: (item[0].count("/"), item[0]))
    print("الملفات:", len(files))

    first_rel, first_content = files[0]
    put_file(first_rel, first_content, MESSAGE)
    print("أول commit عبر:", first_rel)

    done = 1
    for rel, content in files[1:]:
        put_file(rel, content, f"Add {rel}")
        done += 1
        if done % 10 == 0:
            print("مرفوع:", done)

    repo = call("GET", f"/repos/{REPO}")
    print("المستودع:", repo["html_url"])
    print("branch:", repo["default_branch"], "· private:", repo["private"])
    print("المرفوع:", done, "من", len(files))
    return 0 if done == len(files) else 1


if __name__ == "__main__":
    raise SystemExit(main())
