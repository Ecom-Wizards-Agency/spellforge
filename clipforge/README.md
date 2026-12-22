# ClipForge AI — UGC & SBV E-Com Video Editor

An AI-powered local-first video editor built for e-commerce **UGC** (User-Generated Content) and **SBV** (Script-Based / Storyboard Video) ads.

## Features

- **Smart Silence Cutting**: Voice-band bandpass filtering + FFmpeg `silencedetect` removes dead air and awkward pauses while keeping natural speech padding.
- **Word-Level AI Subtitles**: Local `faster-whisper` transcription (with script-aligned fallback) + 4 viral e-com presets (*Hormozi Bold Pop*, *TikTok Clean Pill*, *UGC Neon Hook*, *Minimal Brand Serif*) and `.SRT` / `.SBV` / `.ASS` export.
- **Script-Driven B-Roll & Transitions**: Parses `[HOOK]`, `[PROBLEM]`, `[DEMO]`, `[PROOF]`, `[CTA]` storyboard beats, matches clips from your local B-roll folders or uploads, and applies slide/wipe/dissolve/zoom transitions.
- **Auto SFX & Ducked Background Music**: Built-in synthesized e-com SFX (`whoosh`, `swoosh`, `pop`, `ding`, `riser`, `bass_thump`, `shutter`, `cash_chime`), starter BGM, local folder indexing (`Epidemic Sound`, `SoundsCrate`), and FFmpeg `sidechaincompress` audio ducking under speech.
- **Live NLE Web Studio + MP4 Export**: Multi-track timeline (`V2 B-Roll`, `V1 A-Roll Cuts`, `T1 Subtitles`, `A2 SFX`, `A3 BGM`), live synchronized preview (`9:16`, `4:5`, `1:1`, `16:9`), and one-click MP4 rendering.

## Quick Start

```powershell
cd "$HOME\.claude\skills\spellforge\clipforge"
.\start_studio.ps1
```

Or run backend directly (serves built frontend on `http://127.0.0.1:8910`):

```powershell
cd "$HOME\.claude\skills\spellforge\clipforge\backend"
python server.py
```
