"""Stitch WAV chunks into one podcast MP3 with ffmpeg: optional intro/outro, gaps, loudness."""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path


def assemble(chunks: list[Path], out: Path, audio: dict, root: Path) -> None:
    if not chunks:
        sys.exit("no chunk-*.wav files to assemble")
    parts = []
    if audio.get("intro"):
        parts.append((root / audio["intro"]).resolve())
    parts += [c.resolve() for c in chunks]
    if audio.get("outro"):
        parts.append((root / audio["outro"]).resolve())

    with tempfile.TemporaryDirectory() as tmp:
        listing = Path(tmp) / "list.txt"
        listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
        lufs = audio.get("loudness_lufs", -16)
        cmd = [audio.get("ffmpeg", "ffmpeg"), "-y", "-hide_banner", "-loglevel", "error",
               "-f", "concat", "-safe", "0", "-i", str(listing),
               "-af", f"aresample=44100,loudnorm=I={lufs}:TP=-1.5:LRA=11",
               "-ac", "1" if audio.get("mono", True) else "2",
               "-c:a", "libmp3lame", "-b:a", audio.get("bitrate", "96k"), str(out)]
        if subprocess.run(cmd).returncode != 0:
            sys.exit("ffmpeg failed")
