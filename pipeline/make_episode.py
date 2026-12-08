"""Make one episode end to end.

    uv run pipeline/make_episode.py --topic "How dogs smell disease" [--notes notes.md]
    uv run pipeline/make_episode.py --script samples/dog-noses-excerpt.txt --only voice,assemble

Stages: research -> outline -> draft -> critic -> revise -> voice -> assemble -> publish
Each stage writes a file into episodes/<slug>/ and is skipped if that file already
exists, so a failed run can be resumed by running the same command again.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

from tts import render_script  # noqa: E402

STAGES = ["research", "outline", "draft", "critic", "revise", "voice", "assemble", "publish"]


def load_config() -> dict:
    path = ROOT / "config.toml"
    if not path.exists():
        sys.exit("config.toml not found: copy config.example.toml to config.toml and edit it.")
    return tomllib.loads(path.read_text(encoding="utf-8"))


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


def fill(template: str, **values: str) -> str:
    for key, value in values.items():
        template = template.replace("{" + key + "}", str(value))
    return template


def claude(prompt: str, cfg: dict, *, web: bool = False) -> str:
    """Run Claude Code headless. Uses the logged-in Claude subscription, no API key."""
    c = cfg["claude"]
    cmd = [c.get("command", "claude"), "-p", "--model", c.get("model", "opus"), "--output-format", "text"]
    if web:
        cmd += ["--allowedTools", "WebSearch,WebFetch"]
    print(f"  claude ({c.get('model', 'opus')}{', web' if web else ''}) ...", flush=True)
    result = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        sys.exit(f"claude failed:\n{result.stderr}")
    return result.stdout.strip()


def personas() -> str:
    return "\n\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "personas").glob("*.md")))


def clean_script(text: str) -> str:
    """Keep only 'Maya: ...' / 'Tom: ...' lines."""
    lines = [l.strip() for l in text.splitlines()]
    return "\n".join(l for l in lines if re.match(r"^(Maya|Tom):\s*\S", l)) + "\n"


def stage(name: str, out: Path, wanted: set[str], force: bool) -> bool:
    if name not in wanted:
        return False
    if out.exists() and not force:
        print(f"[{name}] exists, skipping ({out.name})")
        return False
    print(f"[{name}]")
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--topic", help="what the episode is about")
    ap.add_argument("--notes", help="file with source notes or articles to start from")
    ap.add_argument("--script", help="skip writing: use this finished Maya:/Tom: script")
    ap.add_argument("--slug", help="episode folder name (default: date + topic)")
    ap.add_argument("--only", help=f"comma list of stages to run (default: all). Stages: {','.join(STAGES)}")
    ap.add_argument("--engine", help="TTS engine from config.toml (overrides [tts].engine)")
    ap.add_argument("--force", action="store_true", help="redo stages even if their output exists")
    args = ap.parse_args()

    cfg = load_config()
    if not args.topic and not args.script:
        ap.error("give --topic or --script")

    today = dt.date.today().isoformat()
    title = args.topic or Path(args.script).stem.replace("-", " ").title()
    slug = args.slug or f"{today}-{slugify(title)}"
    ep = ROOT / "episodes" / slug
    ep.mkdir(parents=True, exist_ok=True)
    wanted = set(args.only.split(",")) if args.only else set(STAGES)
    if args.script:
        shutil.copy(args.script, ep / "script.txt")
        wanted -= {"research", "outline", "draft", "critic", "revise"}

    minutes = cfg["episode"].get("minutes", 25)
    words = minutes * 150
    meta_path = ep / "meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {"title": title, "date": today}
    meta_path.write_text(json.dumps(meta, indent=2))
    hosts = personas()

    if stage("research", ep / "brief.md", wanted, args.force):
        notes = Path(args.notes).read_text(encoding="utf-8") if args.notes else "(none)"
        prompt = fill((ROOT / "prompts/research.md").read_text(encoding="utf-8"), topic=title, notes=notes, today=today)
        (ep / "brief.md").write_text(claude(prompt, cfg, web=True), encoding="utf-8")

    def read(name: str) -> str:
        return (ep / name).read_text(encoding="utf-8")

    if stage("outline", ep / "outline.md", wanted, args.force):
        prompt = fill((ROOT / "prompts/outline.md").read_text(encoding="utf-8"),
                      personas=hosts, brief=read("brief.md"), minutes=minutes)
        (ep / "outline.md").write_text(claude(prompt, cfg), encoding="utf-8")

    if stage("draft", ep / "draft.txt", wanted, args.force):
        prompt = fill((ROOT / "prompts/draft.md").read_text(encoding="utf-8"), personas=hosts,
                      brief=read("brief.md"), outline=read("outline.md"), minutes=minutes, words=words)
        (ep / "draft.txt").write_text(clean_script(claude(prompt, cfg)), encoding="utf-8")

    if stage("critic", ep / "critique.md", wanted, args.force):
        prompt = fill((ROOT / "prompts/critic.md").read_text(encoding="utf-8"),
                      personas=hosts, brief=read("brief.md"), script=read("draft.txt"))
        (ep / "critique.md").write_text(claude(prompt, cfg), encoding="utf-8")

    if stage("revise", ep / "script.txt", wanted, args.force):
        prompt = fill((ROOT / "prompts/revise.md").read_text(encoding="utf-8"), personas=hosts,
                      critique=read("critique.md"), script=read("draft.txt"), words=words)
        (ep / "script.txt").write_text(clean_script(claude(prompt, cfg)), encoding="utf-8")

    engine = args.engine or cfg["tts"]["engine"]
    voice_dir = ep / f"voice-{engine}"
    if stage("voice", voice_dir / "done", wanted, args.force):
        render_script(read("script.txt"), cfg["tts"][engine], voice_dir, root=ROOT)
        (voice_dir / "done").write_text("ok")

    mp3 = ep / f"{slug}-{engine}.mp3"
    if stage("assemble", mp3, wanted, args.force):
        from assemble import assemble
        assemble(sorted(voice_dir.glob("chunk-*.wav")), mp3, cfg.get("audio", {}), root=ROOT)
        meta["audio"] = mp3.name
        meta_path.write_text(json.dumps(meta, indent=2))
        print(f"  -> {mp3}")

    if "publish" in wanted:
        print("[publish]")
        from publish import publish
        publish(ep, mp3, meta, cfg["publish"], read("brief.md") if (ep / "brief.md").exists() else "")

    print("done.")


if __name__ == "__main__":
    main()
