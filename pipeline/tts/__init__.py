"""Turn a 'Maya: ... / Tom: ...' script into WAV chunks with a local TTS engine.

Each engine in config.toml says how to write the model's input file (`format`)
and which command to run (`command`). The command is a template:
  {input}  the input file written for this chunk
  {output} the WAV file the command must create
  {voice1} {voice2}  reference voice clips for Maya and Tom (may be empty)
So a new model only needs a config entry, not new code.
"""
from __future__ import annotations

import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

SPEAKERS = {"Maya": 1, "Tom": 2}


def parse(script: str) -> list[tuple[int, str]]:
    turns = []
    for line in script.splitlines():
        m = re.match(r"^(Maya|Tom):\s*(.+)$", line.strip())
        if m:
            turns.append((SPEAKERS[m.group(1)], m.group(2).strip()))
    if not turns:
        sys.exit("script has no 'Maya:' or 'Tom:' lines")
    return turns


def write_input(turns: list[tuple[int, str]], fmt: str, path: Path, offset: int) -> None:
    if fmt == "tags":            # MOSS-TTSD style: [S1]text[S2]text on one line
        text = "".join(f"[S{s + offset - 1}]{t}" for s, t in turns)
    elif fmt == "speaker_lines":  # VibeVoice style: "Speaker 1: text" per line
        text = "\n".join(f"Speaker {s + offset - 1}: {t}" for s, t in turns)
    elif fmt == "json":           # for a custom wrapper script
        text = json.dumps([{"speaker": s, "text": t} for s, t in turns], indent=1)
    else:
        sys.exit(f"unknown tts format '{fmt}'")
    path.write_text(text + "\n", encoding="utf-8")


def chunks(turns: list, size: int) -> list[list]:
    if size <= 0:
        return [turns]
    return [turns[i:i + size] for i in range(0, len(turns), size)]


def render_script(script: str, engine: dict, out_dir: Path, root: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    turns = parse(script)
    parts = chunks(turns, int(engine.get("chunk_turns", 0)))
    voices = {k: str((root / v).resolve()) if v else "" for k, v in
              {"voice1": engine.get("voice_maya", ""), "voice2": engine.get("voice_tom", "")}.items()}
    for i, part in enumerate(parts, 1):
        inp = out_dir / f"chunk-{i:03d}.{'json' if engine['format'] == 'json' else 'txt'}"
        wav = out_dir / f"chunk-{i:03d}.wav"
        if wav.exists():
            print(f"  chunk {i}/{len(parts)} exists")
            continue
        write_input(part, engine["format"], inp, int(engine.get("speaker_offset", 1)))
        cmd = engine["command"].format(input=str(inp.resolve()), output=str(wav.resolve()), **voices)
        print(f"  chunk {i}/{len(parts)}: {len(part)} turns", flush=True)
        res = subprocess.run(cmd if sys.platform == "win32" else shlex.split(cmd),
                             cwd=engine.get("cwd") or None, shell=False)
        if res.returncode != 0 or not wav.exists():
            sys.exit(f"TTS command failed for chunk {i}:\n  {cmd}")
