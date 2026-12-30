"""Kokoro-82M: read a 'Speaker 1: ...' / 'Speaker 2: ...' script file, write one 24 kHz WAV.

python kokoro_dialogue.py --input script.txt --output out.wav [--voice1 af_heart] [--voice2 am_michael]
                          [--speed 0.95] [--model-dir models/Kokoro-82M]

Voices: any Kokoro voice name, e.g. af_heart, am_michael (American), bf_emma, bm_george (British).
Without --model-dir the weights come from Hugging Face (hexgrad/Kokoro-82M, no key needed).
Needs: pip install kokoro soundfile, plus spaCy's en_core_web_sm. espeak-ng comes with kokoro.
"""
import argparse
import random
import re
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from kokoro import KModel, KPipeline

REPO_ID = "hexgrad/Kokoro-82M"
RATE = 24000
EDGE_PAD = 0.02  # seconds of quiet kept around each turn after trimming


def parse(text: str) -> list[tuple[int, str]]:
    turns: list[tuple[int, str]] = []
    for line in text.splitlines():
        m = re.match(r"^\s*Speaker\s+(\d+)\s*:\s*(.*)$", line, re.IGNORECASE)
        if m:
            turns.append((int(m.group(1)), m.group(2).strip()))
        elif line.strip() and turns:  # continuation of the previous turn
            turns[-1] = (turns[-1][0], f"{turns[-1][1]} {line.strip()}")
    turns = [(s, t) for s, t in turns if t]
    if not turns:
        sys.exit("no 'Speaker N:' lines in input")
    if bad := {s for s, _ in turns} - {1, 2}:
        sys.exit(f"only Speaker 1 and Speaker 2 are supported, found {sorted(bad)}")
    return turns


def trim(audio: np.ndarray) -> np.ndarray:
    """Cut the silence Kokoro adds around a turn, so the gap length is the one we choose."""
    loud = np.flatnonzero(np.abs(audio) > 0.01 * np.abs(audio).max(initial=0))
    if not len(loud):
        return audio
    pad = int(EDGE_PAD * RATE)
    return audio[max(0, loud[0] - pad):loud[-1] + pad]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--voice1", default="af_heart", help="Speaker 1 / Maya")
    p.add_argument("--voice2", default="am_michael", help="Speaker 2 / Tom")
    p.add_argument("--speed", type=float, default=0.95, help="1.0 = Kokoro's normal pace, lower is slower")
    p.add_argument("--gap-min", type=float, default=250, help="shortest gap between turns, ms")
    p.add_argument("--gap-max", type=float, default=350, help="longest gap between turns, ms")
    p.add_argument("--seed", type=int, default=0, help="seed for the gap lengths")
    p.add_argument("--model-dir", default="", help="local copy of the Hugging Face repo")
    p.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    a = p.parse_args()

    t0 = time.perf_counter()
    turns = parse(Path(a.input).read_text(encoding="utf-8"))
    names = {1: a.voice1, 2: a.voice2}
    if a.model_dir:
        d = Path(a.model_dir)
        model = KModel(repo_id=REPO_ID, config=str(d / "config.json"), model=str(d / "kokoro-v1_0.pth"))
        voices = {s: str(d / "voices" / f"{n}.pt") for s, n in names.items()}
    else:
        model = KModel(repo_id=REPO_ID)
        voices = names
    model = model.to(a.device).eval()
    # The first letter of a voice name is its language: a = American English, b = British English.
    pipes = {lang: KPipeline(lang_code=lang, repo_id=REPO_ID, model=model) for lang in {n[0] for n in names.values()}}
    t_load = time.perf_counter() - t0

    t1 = time.perf_counter()
    rng = random.Random(a.seed)
    out: list[np.ndarray] = []
    for i, (speaker, text) in enumerate(turns):
        parts = [r.audio.cpu().numpy() for r in pipes[names[speaker][0]](text, voice=voices[speaker], speed=a.speed)
                 if r.audio is not None]
        if not parts:
            sys.exit(f"Kokoro produced no audio for turn {i + 1}: {text!r}")
        if i:
            out.append(np.zeros(int(rng.uniform(a.gap_min, a.gap_max) / 1000 * RATE), dtype=np.float32))
        out.append(trim(np.concatenate(parts)))
    audio = np.concatenate(out)
    gen = time.perf_counter() - t1

    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    sf.write(a.output, audio, RATE, subtype="PCM_16")
    dur = len(audio) / RATE
    words = sum(len(t.split()) for _, t in turns)
    vram = torch.cuda.max_memory_allocated() / 2**30 if a.device.startswith("cuda") else 0
    print(f"[stats] engine=kokoro voices={a.voice1}+{a.voice2} speed={a.speed} load={t_load:.1f}s generate={gen:.1f}s "
          f"audio={dur:.1f}s wpm={words / dur * 60:.0f} peak_vram={vram:.2f}GiB out={a.output}")


if __name__ == "__main__":
    main()
