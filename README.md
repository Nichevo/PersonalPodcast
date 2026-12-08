# PersonalPodcast

A private, deeply researched two-host podcast ("Deep Walks", hosted by Maya and Tom), made on your own hardware for $0 extra:

| Stage | How | Cost |
| --- | --- | --- |
| Research | Claude Code headless with web search (`claude -p`) | Claude subscription |
| Script | 4 passes: outline, draft, critic, revise | Claude subscription |
| Voices | Local TTS on the RTX 5090: MOSS-TTSD v1.0 or VibeVoice 7B | free |
| Assembly | ffmpeg: stitch, loudness to -16 LUFS, MP3 | free |
| Feed | Cloudflare Worker + R2 private RSS for Pocket Casts | free tier |

## Quick start (Windows, the 5090 PC)

1. Models are installed under `D:\PersonalPodcast` (see `SETUP.md` there).
2. `copy config.example.toml config.toml`, then put the two TTS commands from `SETUP.md` into `[tts.moss]` and `[tts.vibevoice]`.
3. **Voice taste test:** double-click `run_taste_test.bat`. It voices `samples/dog-noses-excerpt.txt` (5 minutes) with both models into `episodes/taste-test/`.
4. **A full episode:** `make_episode.bat "How dogs smell disease"`. Each stage saves a file in `episodes/<date-topic>/`; rerun the same command to resume after a failure, or add `--force` to redo.

Useful flags: `--notes article.md` (start from a newsletter article), `--engine vibevoice`, `--only voice,assemble`, `--script my-script.txt` (skip writing).

## The hosts

`personas/maya.md` (curious generalist) and `personas/tom.md` (sceptical specialist). Edit these to change the show's feel. The prompts in `prompts/` require at least two genuine disagreements per episode.

For consistent voices across episodes, save a 10-20 second clip of each voice you like to `voices/maya.wav` and `voices/tom.wav` and set `voice_maya` / `voice_tom` in `config.toml`.

## Private feed (once, about 10 minutes)

```
cd worker
npx wrangler login
npx wrangler r2 bucket create personal-podcast
npx wrangler secret put FEED_TOKEN      # paste a long random string; keep it out of this public repo
npx wrangler deploy
```

Then add a custom domain such as `podcast.<your-domain>` to the Worker in the Cloudflare dashboard, set `[publish].enabled = true` in `config.toml`, and in Pocket Casts search for `https://podcast.<your-domain>/<FEED_TOKEN>/feed.xml`. New episodes upload automatically at the end of each run.

## Not yet built

- Reading topics from the newsletter app (needs its data source or repo).
- Nightly schedule (Windows Task Scheduler running `make_episode.bat`).
- Episode memory, so the hosts can refer back to earlier episodes.
