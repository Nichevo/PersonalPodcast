"""Upload an episode MP3 to Cloudflare R2 and update the feed's episode list.

Uses `npx wrangler` (free; log in once with `npx wrangler login`).
The Worker in worker/ builds feed.xml from episodes.json in the bucket.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path


def wrangler(args: list[str], cwd: Path) -> str:
    cmd = ["npx", "wrangler", *args]
    res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, shell=sys.platform == "win32")
    if res.returncode != 0:
        sys.exit(f"wrangler failed: {' '.join(args)}\n{res.stderr}")
    return res.stdout


def mp3_seconds(path: Path) -> int:
    res = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    try:
        return int(float(res.stdout.strip()))
    except ValueError:
        return 0


def summary_from_brief(brief: str) -> str:
    m = re.search(r"core story\**\s*(.+?)(\n#|\n\d\.|\Z)", brief, re.I | re.S)
    text = (m.group(1) if m else brief[:600]).strip()
    return re.sub(r"\s+", " ", text)[:800]


def publish(ep: Path, mp3: Path, meta: dict, cfg: dict, brief: str) -> None:
    if not cfg.get("enabled"):
        print("  publishing is off (set [publish].enabled = true in config.toml)")
        return
    if not mp3.exists():
        sys.exit(f"{mp3} not found; run the assemble stage first")
    root = ep.parent.parent
    worker = root / "worker"
    bucket = cfg["bucket"]
    key = f"audio/{mp3.name}"
    wrangler(["r2", "object", "put", f"{bucket}/{key}", "--file", str(mp3.resolve()),
              "--content-type", "audio/mpeg", "--remote"], worker)

    index_path = root / "episodes" / "episodes.json"
    episodes = json.loads(index_path.read_text()) if index_path.exists() else []
    episodes = [e for e in episodes if e["key"] != key]
    episodes.insert(0, {
        "key": key,
        "title": meta["title"],
        "summary": meta.get("summary") or summary_from_brief(brief),
        "published": dt.datetime.now(dt.timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT"),
        "bytes": mp3.stat().st_size,
        "seconds": mp3_seconds(mp3),
    })
    index_path.write_text(json.dumps(episodes, indent=2))
    wrangler(["r2", "object", "put", f"{bucket}/episodes.json", "--file", str(index_path.resolve()),
              "--content-type", "application/json", "--remote"], worker)
    print(f"  published {key}; Pocket Casts picks it up on its next refresh")
