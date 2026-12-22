# spellforge

A Claude Code skill: a 5-chair post-production studio (creative director, editor, colorist, designer, sound designer) that renders finished MP4s. It covers 9:16 UGC ads, 16:9 Amazon SBV ads and 16:9 cut videos, with silence removal, captions, B-roll, SFX and ducked music, plus persistent brand memory and reference-style learning.

The skill drives **ClipForge AI**, the local Python + React editor bundled in `clipforge/`.

## Install

1. Clone into your Claude Code skills folder:
   ```powershell
   git clone https://github.com/Ecom-Wizards-Agency/spellforge.git "$HOME\.claude\skills\spellforge"
   ```
2. Install Python 3.11 or later and FFmpeg (`ffmpeg` and `ffprobe` on PATH).
3. Install the Python packages:
   ```powershell
   pip install -r "$HOME\.claude\skills\spellforge\clipforge\backend\requirements.txt"
   ```

The CLI (`scripts/spellforge_cli.py`) finds ClipForge in this order: the `CLIPFORGE_BACKEND` environment variable, then the bundled `clipforge/backend`, then `~\Documents\ecom-ai-editor\backend`.

To open the editor UI, run `clipforge\start_studio.ps1`.

## API keys

The first run creates `clipforge/backend/settings.json`. Put your own Gemini, OpenAI or Pexels keys in it, or set them in the studio's Settings. That file is gitignored; never commit it.

## Optional extras (not in this repo)

- **Talking-head background removal**: place the RobustVideoMatting model at `clipforge/backend/tools/matting/rvm_mobilenetv3_fp32.onnx`.
- **Voice unification (`--unify-voice`)**: install Seed-VC with its own `.venv` under `clipforge/backend/tools/seed-vc/`.

## Not included on purpose

`settings.json` (API keys), `library_index.json` (local paths), `memory/` (per-user brand memory and reference styles), `projects/` (client projects and renders) and `tools/` (third-party models, about 9 GB). ClipForge recreates the first four on each machine as it is used.

The frontend is prebuilt in `clipforge/frontend/dist`. Run `npm install` and `npm run build` in `clipforge/frontend` only if you change the UI.
