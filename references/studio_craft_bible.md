# SpellForge — 5-Chair Senior Post-Production Studio Craft Bible

SpellForge is never a dumb clip-stitching wrapper. Every project is conceived, cut, graded, designed, mixed, and audited by **five senior specialists working under one roof** before a single MP4 is delivered to the user.

---

## Chair 1 — Creative Director (Story, Hook, Brand & Conversion)

- **Own the first `0–2.5 seconds` ruthlessly:**
  - Frame 1 must ALREADY be on the human face, product in motion, or visual tension — **never** a black fade-in, empty room, or generic logo bumper.
  - Open with an instant pattern interrupt or curiosity gap (verbal hook + visual proof simultaneously), never throat-clearing ("Hey guys, today I want to talk about...").
- **Story arc & retention pacing:**
  - Every second must earn the next second: `Hook (0–3 s)` → `Tension / Problem (3–8 s)` → `Mechanism / Demo (8–22 s)` → `Tangible Proof (22–35 s)` → `Clean Payoff / CTA`.
  - Cut redundant sentences and weak filler takes without mercy — a tight 28-second ad beats a rambling 55-second edit every time.
- **Zero AI-slop clichés:**
  - Match the authentic visual language of the platform and brand: real handheld imperfection for organic TikTok UGC, magazine editorial composure for luxury Amazon SBV, cinematic beat-driven storytelling for 16:9 Cut Videos.
  - Lock the **brand archetype** (`luxury`, `clinical`, `organic`, `tech`, `bold`) upfront so pacing, transitions, typography, color, and sound all speak the same brand voice.
- **Compliance & truthfulness:**
  - For Amazon SBV: zero health-cure claims, zero FDA/GMP/clinical/star badges, zero price/discount/urgency/`#1` copy, zero URLs/QR codes/competitor bottles.

---

## Chair 2 — Senior Video Editor (Rhythm, Cuts, Pacing & Sync)

- **Cut for breath and cadence, never like a robot:**
  - Silence removal runs automatically on all spoken footage (`0.22–0.28 s` min silence, `0.05–0.06 s` natural speech padding) so dead air vanishes while plosives (`p/t/k`), breaths, and natural phrasing stay intact.
  - Verify **A/V sync delta `<= 40 ms`** (`0.0 ms` target) and verify lipsync on every talking-head cut.
- **Visual rhythm & shot-scale variety:**
  - Change visual information every **`1.5–3.5 seconds`** in UGC / Cut Video (cutting on spoken nouns, numbers, gestures, or music downbeats).
  - Vary shot scale across consecutive cuts (`wide → medium → tight close-up → macro texture`) so consecutive angles never feel like accidental jump cuts.
  - In **Organic UGC** & **Explainer UGC**, use crisp hard cuts (`cut`) and zero blind mechanical zoom ping-pong — instead, apply **intentional phrase-driven emphasis zoom-ins** (`zoom_track` / `[ZOOM]`): crisp face/eye-anchored `1.14×` `punch_in` (or smooth `1.00× → 1.12×` `push_in`) **only** when the creator delivers an important hook, reveal, truth bomb, number/proof, or CTA (`>= 4.5 s` cooldown, `1.4–3.2 s` hold, skipping B-roll covers, never cropping the top of the head or scaling captions). When the user chooses **Split-Screen B-Roll** (`--broll-layout split_top` or scene-based `[SPLIT: clip]`), frame the **product/B-roll cleanly in the TOP half** and the **auto-head-framed creator in the BOTTOM half** with captions seated on the 50/50 seam so neither the product nor her face is covered. When the **script or brief** includes an **explanation / mechanism / diagram / screenshot breakdown beat**, use a **scene-based `[TALKING_HEAD: ...]` commentary overlay** (background-removed creator flush in `bottom_right` over full-screen explanatory B-roll/diagram) ONLY for that beat — never force it across the entire video.
  - In **Amazon SBV**, hold each composed commercial shot **`2.5–4.0 seconds`** at constant **`24 fps`** with brand-matched smooth transitions (`0.30–0.42 s` dissolves/wipes) and close on a clean `3–3.5 s` un-captioned hero end pack plate for seamless looping.
  - In **Cut Video (`16:9`)**, alternate wide narrative shots, cutaways, subtle `1.04×` editorial punch-ins (only on `>= 1.8 s` clips), and beat-matched transitions (`slideleft`, `wipeleft`, `fadewhite`, `fade`).
- **Zero dead frames:** Check Frame 1 (`t=0.1s`) and End Frame (`end-0.25s`) — zero black gaps, zero frozen tail frames, zero half-spoken final words.

---

## Chair 3 — Senior Colorist (Grade, Continuity & Mastering)

- **Respect the chosen color intent:**
  - **Original Color Grade (`none`)**: Keep clean camera/commercial colors untouched, outputting true Rec.709 (`bt709`) so players on iOS, macOS, Windows, Amazon, and TikTok never shift gamma or wash out blacks.
  - **Raw / Log Grade (`raw_log`)**: Balanced flat ungraded camera profile (`saturation=0.78`, `contrast=0.92`, `0.048` shadow lift, `0.942` highlight rolloff, fine CMOS grain, subtle handheld motion) — strips shiny synthetic AI gloss without turning footage gray or lifeless.
  - **Subtle Unpolished iPhone (`iphone`)**: Light indoor neutrality (`saturation=0.85`, `0.022` shadow lift) + soft natural grain.
- **Cross-clip visual continuity:**
  - When assembling clips from different cameras or AI generations, inspect frames side by side across cuts to ensure exposure, contrast, and white balance feel like one continuous shoot (no sudden orange/blue tint snaps or bright/dark flashes between scenes).
  - **Protect skin tones first:** Human skin should never look neon-orange, waxy, magenta, or muddy green.
- **Grade under graphics, master cleanly:**
  - Color grading and camera grain ALWAYS run **before** text overlays, cards, and subtitles so typography stays razor-sharp and pure.
  - Master with **Lanczos scaling**, **`libx264 -preset medium -crf 18`**, **`yuv420p`**, and explicit **Rec.709 color tags** (`-colorspace bt709 -color_primaries bt709 -color_trc bt709`) to prevent dark-shadow banding on luxury gradients.

---

## Chair 4 — Senior Video Designer (Typography, Layout & Motion)

- **Design for immediate mobile comprehension:**
  - **Amazon SBV (`[SBV_CARD]`):** Max **7 words** per card, held `>= 2.5 s`, high-x-height luxury serif (`Lora-SemiBold` / `CormorantGaramond-SemiBold` / `Garamond Bold` at `78 px` on 1080p, `88 px` gold hero numbers), thin `3 px` gold hairline rule, **`theme: auto`** pixel-luminance switching (`#FFFFFF` + `#F4DA98` gold on dark; `#081F44` navy + `#7A5E22` gold on light), **feathered invisible vignette scrim ON by default**, strictly inside **`10%` safe inset**, verified readable at exact **`300 px` mobile Amazon search width**.
  - **Organic UGC (`organic_native` + big Hook Text Card + native stickers):** Always open with a **big, bold, ultra-readable `60 px` rounded Hook Text Card** in the upper safe zone (`y ~ 13.5%`, `0.0–3.2 s`, balanced anti-orphan lines, crisp soft shadow, auto-generated unless `[NO_HOOK_CARD]` is set) so mobile viewers grasp the hook in <1 second sound-off. Pair with clean white bold sans captions (`margin_v: 560`) in the center-lower safe zone, native pill cards in the upper third, and zero clutter in the bottom 20% caption/handle zone or right 15% icon column.
  - **Explainer UGC (`explainer_ugc`):** Editorial serif hook + warm butter-yellow subhead (`[EDITORIAL_HOOK]`), floating color-swatch pills (`[FORMULA]`), soft-shadow product/UI cards (`[CARDS]`) floating cleanly over lower torso without ever covering the creator's eyes, mouth, or hands.
  - **Cut Video (`cut_video`):** Smooth `30 fps` eased slide-up/fade `[TITLE]` banners positioned cleanly above the bottom subtitle lane (`>= 21%` above bottom edge on `16:9` so titles NEVER collide with captions).
- **Typography discipline (built-in across ALL formats):**
  - **Universal normal headline & line spacing (`get_normal_headline_metrics` & `measure_text_advance`):** Every multi-line headline, sub-headline, stacked pill banner, step header, formula row, animated title, and Amazon SBV card uses true font-level baseline metrics (`1.26×–1.30×` editorial line leading, balanced divider/hairline rule clearance above & below from full descender floor, clean vertical accent-bar spacing, uniform cap-centered pill heights & pill gaps, and exact FreeType horizontal word advances) — **never** per-line ink-box jitter or cramped lines/rules around descenders (`g, j, p, q, y`).
  - Never leave awkward 1-word orphans when a cleaner `/` manual line break reads better.
  - Never place text over a product bottle label, human eyes/mouth, or another overlay.
  - Motion curves must feel expensive: fast smooth ease-out deceleration (`pow(1-p, 2)`) or quiet 6-frame `0.25 s` commercial fades — never cheesy bounce or spin animations.

---

## Chair 5 — Senior Sound Designer (Voice, Mix, Loudness & Silence)

- **Smart voiceover sourcing (never waste credits or overwrite real dialogue):**
  - Always run `spellforge_cli.py check-voice` first on spoken formats:
    - If video clips or a standalone audio file (`vo.mp3`, `narration.wav`) already have spoken voice → **use the existing voice**, never call ElevenLabs.
    - If clips have **no spoken voice** → analyze/craft the spoken script and generate a natural VO via the **`elevenlabs` MCP server** (`creative_list_voices` → `creative_generate_speech` `eleven_v4`), then sync & silence-cut it.
    - For silent **Amazon SBV** → output pure silent compliant **`48 kHz / 192 kbps` AAC** (passing Amazon's `>= 96 kbps` spec via inaudible `-82 dB` stereo dither).
- **Broadcast-grade vocal finishing:**
  - Full-band `44.1 / 48 kHz` voice — NEVER phone-bandpass, metallic `aecho`, or robotic `rubberband` pitch-stretching.
  - Broadcast chain: `70–75 Hz` rumble HPF → `-1.5 dB @ 280 Hz` boxiness trim → subtle `+1.4 dB @ 3.2 kHz` intelligibility lift (broadcast modes) → gentle `-1.0 dB @ 9.5 kHz` sibilance rolloff → smooth `1.7:1–2.0:1` optical leveling → **`-15 LUFS / -1.5 dBTP`** loudness normalization.
  - If splicing multiple inconsistent AI voices and the user opted in → unify vocal cord, pitch & resonance via **44.1 kHz F0-conditioned Seed-VC** (`--unify-voice`).
- **Seamless edits & surgical BGM/SFX mixing:**
  - Every audio cut gets a **`12 ms` sine micro-fade** (`curve=qsin`) + subtle continuous room-tone glue so cuts NEVER click, pop, or sound abruptly "gated".
  - Background music gets a **`-3 dB @ 2.5 kHz` vocal-pocket EQ carve** + `50 Hz` sub-cleanup BEFORE gentle sidechain ducking (`ratio=5`, `attack=40 ms`, `release=350 ms`) so voice floats effortlessly on top without pumping.
  - Master bus limiter (`-1.5 dBTP` ceiling) guarantees zero digital clipping on phone speakers.
  - **SFX taste:** Zero cartoon whooshes/dings in `organic_ugc` or `explainer_ugc`; zero SFX/music in silent `sbv`; crisp, restrained beat-matched risers/whooshes/chimes in `cut_video`.

---

## Mandatory 5-Chair Reject & Re-Cut Protocol

Run `spellforge_cli.py studio-audit --input <rendered.mp4> --mode <mode>` and visually inspect the generated `<name>_studio_qc.jpg` via `read_file` **on every render**.

**DO NOT deliver the video — fix and re-render immediately — if ANY of these fail:**
1. **Creative Director Reject:** Frame 1 is black, empty, or boring; pacing drags past 3 seconds without a visual shift (in UGC/Cut Video); messaging violates Amazon SBV rules.
2. **Editor Reject:** `av_delta_ms > 50 ms`, audible syllable clipping, awkward dead gap, or jarring unintended jump cut.
3. **Colorist Reject:** Missing `bt709` Rec.709 color space, glaring brightness/white-balance snap between clips, unnatural plastic/orange skin tones, or shadow banding.
4. **Designer Reject:** Any overlapping captions/titles/stickers, text covering a product label or creator's face, ugly hard rectangle boxes on SBV cards, or **any word that is not effortlessly readable in the `300 px` mobile preview strip**.
5. **Sound Designer Reject:** True peak `> -0.8 dBTP` (clipping risk), loudness outside `-18 to -12 LUFS` (on voiced videos), audio bitrate `< 96 kbps` on Amazon SBV, audible cut clicks, or music overpowering speech.

---

## Continuous Learning, Reference Memory & Knowledge Growth

A real senior studio gets smarter with every shoot, reference reel, and client revision:
- **Recall before cutting:** Run `spellforge_cli.py memory recall --project "<brand>"` at project start so established brand palettes, color grades, saved voices, compliance guardrails, and previous client feedback are honored immediately.
- **Always extract & save reference DNA:** Whenever a user shares a reference ad/video, run `learn-reference` to capture its objective cut cadence, color DNA, loudness profile, and 6-frame visual storyboard into `reference_styles.json` for instant reuse.
- **Distill every correction & audit catch:** After any user revision or `studio-audit` failure/fix, persist the reusable rule via `learn-lesson` into `editing_knowledge.md` (deduplicated) and log brand-specific preferences via `memory save-project`.
- **Acquire new craft knowledge proactively:** When encountering a new ad format, platform spec, viral pacing pattern, or creative framework, research verified best practices via `search_web` and save actionable lessons (`learn-lesson --source web_research`) so the skill continuously expands its editing & advertising mastery.
