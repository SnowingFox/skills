# V3 Visual System, Cartoon Acting Playbook & Audio Guide

## 1. Restrained 4-Tone Editorial Palette (60-30-10 Rule)

Warm hand-drawn paper aesthetic optimized for long-form technical viewing without eye strain
(WCAG AA >= 4.5:1). Avoid neon greens, loud SaaS gradients, or heavy UI drop shadows on the left stage:

| Role | Share | Hex | Usage |
|---|---|---|---|
| **Dominant Paper** | 60% | `#F4F1E8` / `#FAF8F4` / `#FFFDF9` | Left theater sky (`#F4F1E8`), right reader (`#FAF8F4`), elevated Pop-Out card (`#FFFDF9`) |
| **Warm Mat & Ground** | 30% | `#EBE6DA`, `#D6D0C4`, `#ABA69B`, `#4D4A44` | Outer editorial mat (`#EBE6DA`), rolling hill (`#D6D0C4`), top bar track & elapsed fill |
| **Terracotta Accent** | 10% | `#BE442C` / `#C24D36` | Mascot body, Pop-Out left bar, measuring-pole flags, red stamps, active flying arcs |
| **Organic Ink** | — | `#262421`, `#433F38`, `#6B655A` | Thick hand-drawn outlines (`2.8–3.6px`), primary text, muted captions |
| **Subtitle Pill** | — | `rgba(44, 42, 38, 0.88)` + `#FAF8F4` | Lower-band translucent charcoal pill clear of browser scrub bars |

## 2. Typography Hierarchy

Load via `@remotion/google-fonts` with clean CJK fallbacks:

- **Original Article Body & Headings (`EN_SERIF`)**: `Newsreader` (400 / 600 / 700), `Georgia, serif`.
  - Masthead title: `27px` bold; Section heading: `22px` bold; Paragraph: `20.5px`, `lineHeight: 1.56`.
- **Code & Technical Specs**: `"SF Mono", Menlo, Monaco, Consolas, monospace`, `14.2–14.5px`, `lineHeight: 1.52`.
- **UI Chrome, Chapter Bar & Subtitles (`ZH_SANS`)**: `Inter` + `"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif`.
  - Chapter bar tabs: `16–17px` bold; Subtitles: `31px` semibold, `whiteSpace: "nowrap"`.
- **Hand-Drawn Props & Stamps (`HAND_FONT`)**: `Patrick Hand` + `"Songti SC", "PingFang SC", cursive`.

## 3. Screen Architecture & Safe Areas (`1920×1080` Canvas Rendered at `2880×1620`)

1. **Cold Open (`0` to `COLD_OPEN_END_FRAME`, ~35–55s)**:
   - Fullscreen `1920×1080` warm paper stage (**always draw a full-width `1920px` hill path** —
     never drop a `1094px` split-pane ground into the Cold Open!).
   - 3-beat hook formula:
     1. **Visual problem comedy**: character trapped in a real failure mode (e.g. 24/7 treadmill, hot-potato subagent relay).
     2. **Anchor quote / paradox**: clean editorial quote card with slow dolly-in (`scale: 1.0 -> 1.05`).
     3. **Concrete live reveal**: pencil or `TornPaper` ripping old assumptions to introduce Chapter 1.
   - Transition to split-screen over `26` frames (`Easing.bezier(0.16, 1, 0.3, 1)`).
2. **Framed Editorial Split-Screen**:
   - **Top Bar (`48px`)**: elapsed dark-olive fill (`#4D4A44`) + dedicated **`6px` bottom track rail**
     holding the mini walking mascot (`scale: 0.76`) so it NEVER overlaps Chinese/English chapter text.
   - **Outer Mat**: `backgroundColor: "#EBE6DA"`, `padding: "12px 14px"`, `gap: 12px`, framing two
     rounded cards (`borderRadius: 10px`, `border: "1px solid #DFD9CC"`).
   - **Left Theater (`flex: 1.32`, ~57%)**: rolling taupe ground (`horizonY = 745`), **≥75–80% negative space**.
   - **Right Reader (`flex: 1`, ~43%)**: active excerpt/code/figure **lifts off the page** via a
     spring Pop-Out & Zoom card (`scale: 1.0 -> 1.044`, `#FFFDF9`, warm ambient shadow, `4px`
     terracotta left bar + subtle lead marker highlight), while surrounding context dims to `0.22`.
3. **Safe Area Margins**:
   - Action Safe Area (90%): keep primary actors and props `>= 96px` horizontal / `>= 54px` vertical.
   - Subtitles sit at `bottom: 36px` (`left/right: 96px`) so browser video scrub bars don't darken them.

## 4. Disney / Editorial Cartoon-Acting Playbook (Anti-PPT Rules)

Distilled from frame-by-frame study of high-retention editorial explainers:

- **Protagonist Presence**: Keep the mascot large and central (`scale: 1.16–1.30`), physically
  pointing at boards, holding tools, sweating when anxious, sleeping (`Zzz...`), or springing upward
  on `SketchSpring` — never hide a tiny character in a corner next to static text boxes.
- **Progressive Story-Built Architecture Diagrams**:
  - **Forbidden**: dumping a finished 4-node flowchart or 4 static rounded cards on frame 0 and
    letting one tiny dot spin for 30 seconds.
  - **Required**: start minimal (e.g., sleeping character + alarm clock), then let **each spoken
    clause trigger one physical event** — clock rings → `FlyingLetter` arcs into wooden `MailboxPost`
    → flag pops upright → mascot wakes and walks over → `SketchBookshelf` rises → letter flies to
    `SketchHuman` user → user tosses reply in a sweeping top arc back into the inbox, drawing the
    loop trail live!
- **Physical Metaphor Toolkit (`CartoonProps`)**:
  - Quantitative drops/benchmarks → **`WoodenPoleGauge`** planted in the hill with sliding terracotta flags (e.g., `-80%`, `-78%`, `p50 -60% / p95 -90%`, `5/10 -> 10/10`).
  - Trade-offs & biases → **`BalanceScale`** physically tipping under uneven weight.
  - Deleting obsolete scaffolds / clearing bloat → **`TornPaper`** ripping cleanly into two jagged halves.
  - Checklists & step rituals → ONE rustic **`PinnedBoard`** pinned with a red thumbtack to a wooden post while the mascot points line-by-line as red checkmarks appear.
  - Behavioral comparisons → restrained side-by-side live demo (e.g. pencil crossing out `.md` vs locked `.json` flipping `passes: false → true`; purple AI-slop mockup morphing into editorial museum typography with live weighted bars).
- **Auto-Measuring Zero-Overflow Guardrail**:
  - Every `SketchSign`, `SketchRedStamp`, and mascot `tag` MUST auto-compute width from exact
    character metrics (`CJK ≈ 1.06 × fs`, uppercase `0.72 × fs`, lowercase/digit `0.58 × fs`, plus
    `48px` horizontal padding) so text can NEVER poke outside borders.

## 5. Conversational Script & Verbatim Subtitle Rules

- **Voice**: Speak like a sharp, witty practitioner explaining an architecture over coffee.
- **Analogies first, terms second**: Show the concrete physical problem before naming the pattern.
- **Pacing**: `~4.8–5.3 Chinese chars/sec` (at `eleven_v4` speed `1.05`):
  - `6–9 min` single deep post ≈ `1,900–2,700` chars
  - `12–15 min` full walkthrough ≈ `3,800–4,600` chars
  - `24–32 min` multi-article series ≈ `7,500–10,500` chars
- **100% Verbatim Subtitles**: NEVER write abbreviated summary `chunks` (if subtitles cover only 40%
  of spoken words, captions hang frozen for 10 seconds and feel completely out of sync!). Always let
  `build_elevenlabs_narration.py` slice the actual spoken `alignment["characters"]` at natural
  punctuation (`，。？！；：、`), merging short connectors (`第一，`/`第二，`) forward.

## 6. ElevenLabs Voice, Quota & Cloud Auth Strategy

- **Recommended model**: `eleven_v4` (flagship neural prosody, 1x credit rate, supports
  `convert_with_timestamps`, `--language-code`, `--previous-text`, mixed EN/ZH tech terms).
- **Verified Chinese female storytelling voices**:
  - **`bss6xwA9ygVKRihgIbhZ`** — **Shuishui - Young Female Narrator** (natural Beijing Mandarin accent, warm & clear storytelling, `rate=1.0`, `free=True`)
  - **`hkfHEbBvdQFNX4uWHqRF`** — **Stacy - Young, Sweet and Cute** (sweet Taiwanese Mandarin storytelling, `rate=1.0`, `free=True`)
  - **`9lHjugDhwqoxA5MhX0az`** — **Anna Su - Casual, Friendly and Bright**
  - **`ByhETIclHirOlWnWKhHc`** — **Shan Shan - Young Energetic Female**
- **Recommended settings**: `speed=1.05`, `stability=0.45`, `similarity-boost=0.78`,
  `output-format=mp3_44100_192` (Creator+) or `mp3_44100_128` (Free).
- **Headless / Cloud VM auth**: set `ELEVENLABS_API_KEY` or `ELEVENLABS_OAUTH_TOKEN` in the shell
  environment (never commit tokens to git!) — `build_elevenlabs_narration.py` calls the official
  HTTPS REST endpoint directly with automatic HTTP 429/5xx exponential backoff.

## 7. Why 2.5K Retina (`2880×1620`, PNG + CRF 14) Matters

H.264 `yuv420p` (required for universal browser/YouTube/QuickTime playback) subsamples chroma to
half width × half height:
- At `1920×1080` + default JPEG-80 frames, terracotta red text and thin strokes only get `960×540`
  color resolution (plus double JPEG/H.264 chroma smearing), looking blurry like 720p on Retina screens.
- At **`2880×1620` (`--scale=1.5`) + lossless `--image-format=png` + `--crf=14`**, color resolution
  jumps `2.25×` to `1440×810` with zero JPEG artifacts while keeping file size compact (~100–230 MB
  for 15–30 min of clean vector animation).

## 8. Audio Mastering & Optional ElevenLabs Music / Foley SFX

- **Default learning-video mix (`--no-bgm`)**: pure studio voiceover (`-14.0 LUFS / -1.4 dBTP`) +
  authentic paper page-turn Foley (`sfx-page-turn.wav`) J-cut 4–6 frames ahead of chapter switches.
- **Optional ElevenLabs Music (`music_v2_5`)**: pass `--json '{"model_id":"music_v2_5","force_instrumental":true,"music_length_ms":180000,"prompt":"..."}'` to `elevenlabs music compose --output-format mp3_48000_192`, carve `-3 dB` around `2.2 kHz` for vocal clarity, and drive FFmpeg `sidechaincompress` Voice Ducking.
- **Optional ElevenLabs Foley SFX (`eleven_text_to_sound_v3`)**: generate real studio paper page turns
  or micro-chimes via `elevenlabs text-to-sound-effects convert --model-id eleven_text_to_sound_v3`.
