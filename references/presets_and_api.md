# SpellForge Presets, Organic UGC Stickers & Web Studio API

## Editing Modes (`--mode`)

| Mode | Default Aspect & Subtitle Preset | Cuts & Transitions | Audio, SFX & BGM | Best For |
|---|---|---|---|---|
| `organic_ugc` | `9:16` · `organic_native` | Hard jump cuts (`cut`), silence removal (`0.28s`), zero zoom ping-pong, instant B-roll cutaways | Natural voice/room-tone first; NO auto cartoon SFX; BGM off by default (or `0.10` ducked if `[BGM:]` given) | Realistic organic TikTok/Reels UGC, POV tests, authentic creator demos |
| `explainer_ugc` | `9:16` · `explainer_clean` (burned captions off by default) | Always-on talking head with tight jump cuts (`0.22s`), zero zoom ping-pong, floating photo/UI cards & live PiP cards | Crisp voice + subtle chill stereo BGM (`0.12` ducked); NO auto cartoon SFX | Educational talking-head explainers, styling formulas (e.g. 60:30:10), product/swatch walkthroughs |
| `sbv` | `16:9` (`24 fps`) · `[SBV_CARD]` luxury serif (bottom subs off by default) | **Smooth cinema pacing** (`0.35s` dissolves, Frame 1 product in motion, 6-frame `0.25s` text fade-in, clean hero end plate) | **NO music, NO SFX** (`mute_audio: True` silent `48 kHz / 192 kbps` AAC; optional calm VO at `-16 LUFS` via `--keep-audio`) | Luxury Amazon Sponsored Brand Video (SBV) `16:9` commercials (Blissta Corbel standard) |
| `cut_video` | `16:9` · `hormozi_pop` + animated `[TITLE]` callouts | Creative beat-driven editing (`zoomin`, `slideleft`, `wipeleft`, `fadewhite`), punch-zooms, brand-matched transitions | Full voiceover (A-roll or `--voiceover`), beat-matched **SFX** (risers/whooshes/pops/chimes), auto-ducked **BGM** (`0.22`) | Creative `16:9` YouTube videos, voiceover cutdowns, product commercials & explainers |
| `ugc` | `9:16` · `hormozi_pop` | Dynamic jump cuts + subtle 1.05× punch zoom + smooth B-roll transitions | Hook thump, B-roll whooshes, CTA chime, ducked BGM (`0.24`) | High-energy vertical talking-head creator ads |

## Aspect Ratios (`--aspect`) & Color Profiles (`--color-profile`)

| Key | Resolution | Best For |
|---|---|---|
| `9:16` | `1080x1920` | TikTok, Instagram Reels, YouTube Shorts |
| `4:5` | `1080x1350` | Meta / Instagram Feed Ads |
| `1:1` | `1080x1080` | Square Social Feeds |
| `16:9` | `1920x1080` | YouTube, Amazon Sponsored Brand Video (SBV) |

Color Profiles (`--color-profile`, works across all 4 modes):
- `none`: **Original Color Grade** — keeps source footage colors completely untouched.
- `raw_log`: **Raw / Log Footage Color Grade** — soft flat ungraded camera profile (`saturation=0.78`, `contrast=0.92`, `0.048` shadow lift, `0.942` highlight rolloff, subtle neutral daylight balance, fine CMOS grain, gentle handheld sway) applied *before* crisp overlays/captions.
- `iphone`: **Subtle Unpolished iPhone Grade** — lighter neutral indoor balance (`saturation=0.85`, `0.022` black lift) + subtle grain.

## Subtitle Presets (`--preset`)

- `organic_native`: Clean sentence-case bold sans-serif (`54px`), pure white (`#FFFFFF`) with crisp black outline (`4px`), NO yellow active-word bounce, positioned in the center-lower safe zone (`margin_v: 560`) — native TikTok/Reels creator look.
- `explainer_clean`: Clean editorial sans-serif (`46px`), pure white with soft outline (`3px`) and `#F4DF95` accent, low bottom placement (`margin_v: 150`) — off by default in `explainer_ugc`, opt-in via `--burn-subs`.
- `hormozi_pop`: Bold uppercase Arial Black (`74px`), `#FFE600` active word pop, thick black outline (`margin_v: 280`).
- `tiktok_pill`: Clean bold white text on dark translucent pill (`#0F172A`), `#00F5D4` active highlight.
- `ugc_neon`: Impact uppercase (`72px`), `#FF3B8B` active highlight, center-lower placement.
- `minimal_brand`: Georgia serif (`54px`), subtle translucent bar, `#FCD34D` highlight for luxury/skincare brands.

## Realistic Organic UGC Script Example (`--mode organic_ugc`)

```text
[HUD: glasses_rec]
[HOOK] [BROLL: shop_counter | full | cut] [HOOK_CARD: I already knew what was wrong with my car / I brought it to 3 mechanics anyway... / wearing Meta glasses | sub: Watch how this one reacts] So my check engine light came on.
[PROBLEM] [AROLL] I'd already scanned it so I knew exactly what was wrong, but I wanted to see what the shops would tell me.
[DEMO] [BROLL: shop1_mechanic | full | cut] [CARD: white:SHOP 1 | black:CATALYTIC CONVERTER | red-lg:$2,400 | progressive] First shop took one look and said catalytic converter, $2,400.
[DEMO] [BROLL: shop2_estimate | full | cut] [CARD: white:SHOP 2 | black:TRANSMISSION FLUSH | black:O2 SENSOR | black:BRAKES | red-lg:$1,800 | progressive] Second shop, transmission flush, O2 sensor and brakes, $1,800.
[DEMO] [BROLL: shop3_sensor | full | cut] [CARD: white:SHOP 3 | black:O2 SENSOR | red-lg:$480 | progressive] Third shop said it's an O2 sensor, $480. That one felt fair.
[PROOF] [BROLL: phone_app | full | cut] [CHECK: WHAT THE CODE MEANS | WHAT IT SHOULD COST | progressive] [HIGHLIGHT: 0.20, 0.56, 0.60, 0.06] Here's how I knew. It's an O2 sensor, code P0420, and it tells you what it should cost, $345 to $457.
[PROOF] [AROLL] [SCOREBOARD: SHOP 1 | $2,400 | x ; SHOP 2 | $1,800 | x ; SHOP 3 | $480 | check | progressive] So shop 1 wanted almost two grand more for a part I didn't need. Shop 3 was right.
[CTA] [BROLL: product_hand | full | cut] It's like 20 bucks. Works on any car, 1996 and newer. Link below.
```

## Floating-Card Visual Explainer UGC Example (`--mode explainer_ugc`)

```text
[BGM: chill]
[HOOK] [EDITORIAL_HOOK: If your bed doesn't look expensive, it's the color | sub: use this 60:30:10 rule] [CARDS: collage3 | blue_bed.jpg, brown_bed.jpg, pink_bed.jpg] This is the 60-30-10 rule to making your bed look expensive.
[PROBLEM] [CARDS: cluster | bed1.jpg, bed2.jpg, bed3.jpg | progressive] You've seen those beds all over your feed that just look intentional, rich, layered, kind of expensive.
[DEMO] [STEP: Golden Ratio / 60:30:10 | sparkle] Designers use a 60-30-10 rule so your eyes always have somewhere to land.
[DEMO] [STEP: Step 1: Pick one rich base] [CARDS: single | builder_base.png] Step one, pick one rich base color for your duvet. That's your 60 percent.
[DEMO] [FORMULA: cacao:Cacao] [CARDS: dual | cacao_builder.png, cacao_room.jpg] Cacao if you want something moodier.
[DEMO] [STEP: Step 2: Pair earthy with soft] Step two, your sheets are the 30 percent, and here's the trick: pair earthy with soft.
[DEMO] [FORMULA: pink_clay:Pink Clay = hazelnut:Hazelnut] [CARDS: dual | pink_hazelnut_ui.png, pink_hazelnut_room.jpg] Pink clay base, layer it back with hazelnut so it doesn't read too sweet.
[PROOF] [FORMULA: oatmeal:Oatmeal = sage:Sage + olive:Olive] [CARDS: dual | olive_builder.png, olive_room.jpg] Oatmeal bed, throw in sage and olive pillows. Trust me, olive, oatmeal, and sage are unreal together.
[CTA] [CARDS: single | color_builder_ui.png] Save this for your next refresh, and test every combo in their color builder before you buy.
```

## Luxury Amazon SBV Script Example (`--mode sbv`, Blissta Corbel Standard)

```text
[HOOK] [SBV_CARD: Corvael is now Corbel. | pos: left] Corvael is now Corbel.
[PROBLEM] [SBV_CARD: Same product. / Same team. | pos: right] Same product. Same team.
[DEMO] [BROLL: ingredient_bowls | full | fade] [SBV_CARD: Five ingredients. / One formula. | pos: upper_left] Five ingredients. One formula.
[PROOF] [BROLL: capsules_fall | full | fade] [SBV_CARD: *20,000 FU* / per 2-capsule serving. | pos: upper_left] Twenty thousand units per two-capsule serving.
[DEMO] [BROLL: kitchen_counter | full | fade] [SBV_CARD: A *30-day* supply / in every bottle. | pos: upper_left] A thirty-day supply in every bottle.
[CTA] [BROLL: end_pack_plate | full | fade]
```
*(With `theme: auto` as default, SpellForge samples the pixel luminance behind each card's exact placement region and picks `dark` for dark plinth/slate shots and `light` for bright kitchen-counter shots automatically; add `| theme: dark` or `| theme: light` to override.)*

## SBV Script Beat Tags & Inline Edit Directives

Format scripts with beat tags and optional inline edit directions (if beat tags are omitted, SpellForge infers beats from line position and aligns each line to the spoken transcript):

```text
[BGM: upbeat]
[HOOK] [AROLL] [SFX: riser] Stop scrolling if your skin still feels dry by noon!
[PROBLEM] Most moisturizers feel greasy on top and vanish in two hours. [BROLL: dry skin | full | slideleft]
[DEMO] Watch how GlowDrop Serum absorbs in seconds with zero stickiness. [BROLL: serum | pip | wipeleft] [SFX: whoosh]
[PROOF] Over twelve thousand five-star reviews say their skin stays dewy all day. [BROLL: reviews | full | fade]
[CTA] Tap the link below today and grab thirty percent off your first bottle. [SFX: cash_chime] [TRANSITION: fadewhite]
```

Supported inline directives:
- `[BROLL: keywords_or_filename]` or `[BROLL: keywords | pip|full|split_top|talking_head | transition]`
- `[SPLIT: product_or_broll | cut]` *(or `--broll-layout split_top`)* — **UGC Split-Screen B-Roll**: `50/50` vertical split with **Product / B-Roll on TOP** (`1080×960`) and **auto-framed Creator Talking Head on BOTTOM** (`1080×960`, `0.0 ms` synced, subtle seam line, captions centered on the split seam).
- `[TALKING_HEAD: broll_or_diagram | pos: bottom_right|bottom_left|bottom_center | scale: 0.44 | creator: optional_clip | cut]` — **scene-based UGC commentary overlay** (used only on explanation/mechanism/breakdown beats per the script or brief, NOT the whole video): fills the frame with the explanatory B-roll or infographic/diagram while matting the creator with **no background** (`rvm_mobilenetv3_fp32.onnx`, `0.0 ms` synced to A-roll audio) flush in the bottom corner.
- `[AROLL]` / `[NO_BROLL]` (keep creator on camera)
- `[ZOOM]` / `[ZOOM: punch|push|off | 1.14]` *(also `[EMPHASIS]`, `[PUNCH_IN]`, `[PUSH_IN]`)* — face/eye-anchored emphasis zoom-in on important spoken phrases (`punch_in` crisp `1.14×` UGC jump-in or `push_in` smooth `1.00× → 1.12×` slow push; auto-detected on key UGC phrases with `>= 4.5 s` cooldown, skipping B-roll spans, never distorting captions/overlays).
- `[SFX: keywords_or_filename]`
- `[TRANSITION: cut|slideleft|slideright|wipeleft|fade|fadewhite|zoomin]`
- `[LAYOUT: full|pip]`
- `[BGM: upbeat|chill|none|track_keywords]`
- `[HUD: rec]` or `[HUD: glasses_rec]` — top-right POV recording capsule
- `[HOOK_CARD: Line 1 / *Accent* Line 2 | theme: white|dark|yellow | size: 60 | sub: Red punchline]` — big, bold, high-contrast rounded UGC hook text card (`60 px` bold, balanced anti-orphan lines, upper safe zone `y=13.5%`, visible right on Frame 1 `0.0–3.2 s`; auto-generated on UGC hooks if omitted, disable with `[NO_HOOK_CARD]` or `[HOOK_CARD: off]`)
- `[CARD: white:HEADER | black:ITEM 1 | black:ITEM 2 | red-lg:$2,400 | progressive]` — stacked native callout pills (colors: `white`, `black`, `red`, `green`, `yellow`; sizes: `-sm`, `-md`, `-lg`; add `| progressive` for step-in reveal)
- `[CHECK: FEATURE 1 | FEATURE 2 | progressive]` — white pills with crisp green checkmark badges
- `[SCOREBOARD: ROW 1 | $2,400 | x ; ROW 2 | $1,800 | x ; ROW 3 | $480 | check | progressive]` — aligned 3-column comparison scoreboard (`x` = red X, `check` = green check; optional 4th column value color `red|green|black`)
- `[STICKER: red:Watch how this one reacts | pos: lower]` — single native rounded pill (`pos: top|upper|middle|lower|bottom`)
- `[HIGHLIGHT: x, y, w, h]` — yellow rounded outline box (`0..1` normalized coordinates) to spotlight numbers/UI on screen
- `[EDITORIAL_HOOK: Headline / Line 2 | sub: warm yellow subtitle | color: #F4DF95]` — editorial serif floating hook header + butter-yellow subtitle (no box)
- `[STEP: Step 1: Pick one rich base | sparkle]` — clean floating white sans-serif section header above head (optional gold 4-point sparkles)
- `[FORMULA: pink_clay:Pink Clay = hazelnut:Hazelnut]` or `[FORMULA: #E2DCCE:Oatmeal = #A7B89C:Sage + #545E3E:Olive]` — color-matched swatch pills (named swatches or `#RRGGBB` hex, auto-contrast text) joined by white `=` / `+` / `→` badges
- `[CARDS: single|dual|collage3|cluster | img1, img2, img3 | label: optional | progressive]` — floating soft-shadow product photos & UI cards over lower torso or around head/shoulders
- `[BROLL: query | card_center|card_left|card_right|pip_bottom|pip|full | cut]` — supports floating live-video cards over creator's lower chest
- `[SBV_CARD: Line 1 / Line 2 | pos: left|upper_left|right|lower_left|center | theme: auto|dark|light | gold: 20,000 FU | no_scrim | no_rule]` — high-readability luxury editorial serif Amazon SBV card (`Lora-SemiBold` / `CormorantGaramond-SemiBold` / `Garamond Bold` at `78 px` on 1080p, `1.13×` for gold metrics, legible down to `300 px` mobile width). Defaults to `theme: auto` (samples exact background crop luminance: `>138` → `light` deep navy `#081F44` + dark gold `#7A5E22`; `<=138` → `dark` pure white `#FFFFFF` + bright gold `#E8CC88` with tight flare-proof halo), thin gold hairline rule (`3 px`), soft feathered cinema vignette scrim ON by default (`no_scrim` to disable, zero hard box), 6-frame `0.25 s` fade-in, `10%` safe inset.
- `[TITLE: Headline | sub: Tagline | pos: lower_left|center|upper | style: badge|clean | accent: #F59E0B | anim: slide_up|fade]` — smooth 30 fps eased slide-up + fade-in/out animated text banner for `cut_video`

## Brand-Driven Transition Profiles (`--brand-style` / `[BRAND: ...]`)

When `--brand-style auto` (default) is used, SpellForge infers the product brand archetype from the product name, brief, and script — or you can set it explicitly:

| Brand Style | Product Category | Primary / Secondary Transitions | Duration & `xfade` | Text Motion & Accent |
|---|---|---|---|---|
| `luxury` | Fine supplements, watches, fragrance, prestige skincare (e.g. Blissta Corbel) | `fade` / `fadeblack` (dip to deep navy) | `0.42 s` · `fade` | 6-frame `sbv_fade` · `#E0C280` gold |
| `clinical` | Clean skincare, dermatology, oral care, minimalist home | `wipeleft` / `fadewhite` (luminous flash) | `0.30 s` · `smoothleft` | `fade` · `#38BDF8` clinical blue |
| `organic` | Botanicals, herbal wellness, natural food, linen & home (e.g. Tonuvia, Bed Threads) | `fade` / `slideright` (gentle eased push) | `0.35 s` · `dissolve` | `sbv_fade` · `#C87E84` clay |
| `tech` | Electronics, gadgets, smart home, auto tools | `slideleft` / `wipeleft` (precision Easy-Ease) | `0.22 s` · `wiperight` | `slide_up` · `#3B82F6` cobalt |
| `bold` | Fitness, sports, energy, snacks, high-energy DTC | `slideleft` / `fadewhite` (kinetic whip/flash) | `0.18 s` · `slideleft` | `slide_up` · `#EF4444` crimson |

## Transition IDs

- `cut` (Hard Jump Cut — default for `organic_ugc` & `explainer_ugc`)
- `slideleft` (Easy-Ease Slide Left)
- `slideright` (Easy-Ease Slide Right)
- `wipeleft` (Directional Wipe)
- `fade` (Smooth Optical Dissolve)
- `fadeblack` (Luxury Dip to Deep Navy/Dark)
- `fadewhite` (Luminous Clean Flash Dissolve)
- `zoomin` (Punch Zoom)

## Smart Voiceover Detection & ElevenLabs MCP Fallback (`check-voice`)

Before rendering any spoken video (`organic_ugc`, `explainer_ugc`, `ugc`, `cut_video` — skipped for silent `sbv`), SpellForge runs `spellforge_cli.py check-voice` on the project folder/clips:
- **Existing voice found** (`has_voice: true` — spoken dialogue in video clip(s) OR a standalone voiceover audio file such as `vo.mp3`/`narration.wav` in the folder): uses the existing voice directly and **never** calls ElevenLabs. Standalone VO files in `--dir` are auto-detected and muxed automatically.
- **No voice found** (`has_voice: false` — only silent clips/B-roll/music): analyzes the script/brief (or writes a concise spoken script from the footage at `~2.4 words/sec`), selects a voice via `elevenlabs` MCP `creative_list_voices`, generates the voiceover via `creative_generate_speech` (`model_id: "eleven_v4"`), downloads the completed audio (`creative_get_flow_run_status` → `creative_get_generations`), and passes it to `auto-edit --voiceover`.

## Silence Detection Defaults

- `--threshold-db`: `-32` (raise to `-26` in noisy rooms, lower to `-38` for soft voices)
- `--min-silence`: `0.28` seconds in `organic_ugc`, `0.35` seconds in `ugc`/`sbv`
- `--padding`: `0.06` seconds in `organic_ugc`, `0.09` seconds in `ugc`/`sbv`
- `--no-voice-band`: disables the `110Hz–4500Hz` voice bandpass filter

## Web Studio REST API (Default `http://127.0.0.1:8910`)

- `GET /api/health` — Server status
- `GET /api/presets` — Aspect ratios, subtitle presets, transitions, SBV beat templates
- `GET /api/library` / `POST /api/library/rescan` — Indexed local B-roll, SFX, and music
- `POST /api/projects` / `POST /api/projects/demo` — Create blank or demo UGC/SBV project
- `POST /api/projects/{id}/upload?role=aroll|broll|sfx|music` — Upload media files
- `POST /api/projects/{id}/analyze-silence` — Re-cut silence
- `POST /api/projects/{id}/transcribe` — Re-run Whisper transcription
- `POST /api/projects/{id}/auto-edit` — Full AI timeline assembly
- `POST /api/projects/{id}/render` & `GET /api/projects/{id}/render-status` — Export MP4
- `GET /api/projects/{id}/export-subtitles?format=srt|sbv|ass` — Download captions
