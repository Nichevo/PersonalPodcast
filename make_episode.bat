@echo off
rem Usage: make_episode.bat "Topic of the episode"
cd /d "%~dp0"
uv run --python 3.12 pipeline\make_episode.py --topic %1
pause
