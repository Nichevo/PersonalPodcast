@echo off
rem Voice taste test: renders the 5-minute sample with both local models.
rem Run it when the GPU has ~20 GB free (e.g. local LLMs unloaded).
cd /d "%~dp0"
nvidia-smi --query-gpu=memory.used,memory.total --format=csv
uv run --python 3.12 pipeline\make_episode.py --script samples\dog-noses-excerpt.txt --slug taste-test --engine moss --only voice,assemble
uv run --python 3.12 pipeline\make_episode.py --script samples\dog-noses-excerpt.txt --slug taste-test --engine vibevoice --only voice,assemble
echo.
echo Done. Listen to episodes\taste-test\taste-test-moss.mp3 and taste-test-vibevoice.mp3
pause
