# Visual System, Script Craft & Audio Guide

## 1. Editorial Color Palette (60-30-10 Rule)

Warm paper aesthetic designed for long-form technical reading without eye strain (WCAG AA >= 4.5:1):

| Role | Share | Hex | Usage |
|---|---|---|---|
| **Dominant Paper** | 60% | `#F5F2EB` / `#FAF8F4` | Left theater canvas (`#F5F2EB`), right article reader (`#FAF8F4`) |
| **Warm Ground & Surfaces** | 30% | `#DDD8CC`, `#ECE7DC`, `#ABA69B`, `#4D4A44` | Horizon hill ground, card fills, top progress track & elapsed bar |
| **Terracotta Accent** | 10% | `#B8422C` / `#C24D36` | Active paragraph left bar, figure labels, playhead divider, red stamps, mascot body |
| **Ink & Secondary Text** | — | `#1B1917`, `#4A463F`, `#7C766B` | Primary ink, figure captions, muted metadata |
| **Subtitle Pill** | — | `rgba(68, 65, 60, 0.84)` + `#FAF8F4` | Lower-band translucent charcoal pill with crisp off-white text |

## 2. Typography Hierarchy

Load via `@remotion/google-fonts` with clean CJK fallbacks:

- **Original Article Body & Headings (`EN_SERIF`)**: `Newsreader` (400 / 600 / 700), `Georgia, serif`.
  - Masthead title: `28px` bold; Section heading: `23px` bold; Paragraph: `20px`, `lineHeight: 1.56`.
- **UI Chrome, Chapter Bar & Subtitles (`ZH_SANS`)**: `Inter` + `"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif`.
  - Chapter bar tabs: `17px` semibold/bold; Subtitles: `30px` semibold, `whiteSpace: "nowrap"`.
- **Hand-Drawn Props & Signs (`HAND_FONT`)**: `Patrick Hand` + `"Songti SC", "PingFang SC", cursive`.
  - Short labels on whiteboards, folders, and red rubber stamps (`2–5` characters).

## 3. Screen Architecture & Safe Areas (1920×1080)

1. **Cold Open (`0` to `COLD_OPEN_END_FRAME`, ~25–40s)**:
   - Fullscreen `1920×1080` warm paper stage.
   - 3-beat hook formula:
     1. **Visual intrigue**: live pencil/ink reveal (e.g., slicing open a mascot's head, unfolding a diagram).
     2. **Anchor quote / core paradox**: clean editorial quote card with slow dolly-in (`scale: 1.0 -> 1.05`).
     3. **Concrete cliffhanger**: live SVG stroke drawing a metaphor that sets up Chapter 1.
   - Transition to split-screen over `26` frames with `Easing.bezier(0.16, 1, 0.3, 1)`: top bar slides down (`-46px -> 0`), right reader slides in (`+140px -> 0`), Cold Open softly scales down (`1.0 -> 0.97`) and fades out.
2. **Split-Screen Main Body**:
   - **Top Bar**: `44px` tall across full `1920px` width, evenly divided into `N` chapters, with elapsed dark-olive fill (`#4D4A44`) and a mini walking mascot centered on the playhead.
   - **Left Theater (`flex: 1.32`, ~57% = `1093px`)**: curved warm horizon ground at the bottom ~22%, open paper sky above (**>=80% negative space**).
   - **Right Reader (`flex: 1`, ~43% = `827px`)**: `1px solid #DFD9CC` divider, top (`44px`) and bottom (`82px`) paper fade masks, active block anchored near `VIEWPORT_ANCHOR_Y = 250px`.
3. **Safe Area Margins**:
   - Action Safe Area (90%): keep primary characters and props `>= 96px` from horizontal edges and `>= 54px` from vertical edges.
   - Subtitle pill sits in the lower ground band (`bottom: 24px`, `left/right: 96px`) so it never overlaps character feet or horizon props.

## 4. Left-Theater Animation Principles (Anti-PPT Rules)

Apply Disney's animation principles and physical staging:

- **Motion**: Use `Easing.bezier(0.16, 1, 0.3, 1)` for ease-out reveals, `spring({ damping, stiffness })` for overshoot & settle, staggered delays for follow-through, subtle anticipation dips before jumps, and `motionBlur={{ shutterAngle: 180, samples: 8 }}` on chapter slide transitions.
- **Camera**: Gentle push-in (`scale 1.0 -> 1.06`) on hero moments, pull-out when shifting from micro detail to macro view (e.g. daytime struggle -> nighttime offline consolidation), and subtle multi-layer parallax (sun/moon/clouds moving slower than ground props).
- **Physical Acting Over Text Boxes**:
  - Good: paper avalanche burying a character, red rubber stamp slamming down (`经验`), live SVG pencil crossing out clutter, tally marks counting 3 repeated failures, bookshelf layers sliding details downward.
  - Forbidden: multi-line bullet cards, explanatory paragraphs inside boxes, dashboard UI mockups that duplicate the right pane.
- **Closing Chapter**: Always end with a crisp actionable takeaway checklist (`3–5` one-line items popping in one by one in sync with narration) so learners walk away with concrete habits.

## 5. Conversational Script & Subtitle Rules

- **Voice**: Speak like a sharp, warm friend explaining a paper over coffee — not a formal translation.
- **Analogies first, terms second**: Explain the physical intuition before introducing an English term or paper metric.
- **Pacing**:
  - Chinese narration: **~4.7–5.0 chars/sec** continuous natural speech (at `eleven_v4` speed `1.05`).
  - Short subtitle cues: **7–14 Chinese chars** (or **4–8 English words**), strictly single-line, breaking on natural spoken pauses.
- **Punctuation for ElevenLabs prosody**: Replace em-dashes `——` with commas `，` and strip corner brackets `「」` before sending to TTS so pauses sound natural.
- **1-to-1 Beat Anchoring**: Every beat must specify a valid `articleBlockId` from `articleData.ts`. When the narrator mentions an empirical result or figure, point `articleBlockId` directly to that `"figure"` block so the real chart glides into the spotlight automatically.

## 6. ElevenLabs Voice & Quota Strategy

- **Recommended model**: `eleven_v4` (flagship neural prosody, 1x credit rate, supports `convert_with_timestamps`, `--language-code`, `--previous-text`, and mixed-language paper terminology cleanly).
- **Discovering voices**: run `elevenlabs voices list` to filter by language, accent, and free-tier availability.
- **Tested free-tier storytelling voices**:
  - Chinese (Mandarin, mixed EN/ZH tech terms):
    - `hkfHEbBvdQFNX4uWHqRF` — **Stacy - Young, Sweet and Cute** (warm, sweet storytelling Mandarin)
    - `9lHjugDhwqoxA5MhX0az` — **Anna Su - Casual, Friendly and Bright**
    - `ByhETIclHirOlWnWKhHc` — **Shan Shan - Young Energetic Female**
  - English: any natural conversational/narration voice from `elevenlabs voices list` with `--language-code en`.
- **Recommended voice settings** (`eleven_v4`): `speed=1.05`, `stability=0.45`, `similarity-boost=0.78`, `output-format=mp3_44100_128`.
- **Quota hygiene**:
  - Always run `elevenlabs user get` and `--dry-run` before synthesizing.
  - A 10–14 minute Chinese explainer uses ~3,500–4,200 characters (fits comfortably inside a 10,000-char monthly free tier).
  - Never delete `.cache/` during iteration — content-hashed caching ensures editing one chapter only bills that chapter, and `--timeline-only` costs zero credits.

## 7. Paper & Equation Tips (arXiv / Academic PDFs)

- **Prefer arXiv HTML** (`https://arxiv.org/html/<arxiv_id>`) when present: figures are already clean PNG/SVG files and section text extracts cleanly without two-column PDF scrambling.
- **PDF figure cropping**: when only PDF is available, render pages at 250 DPI (`pdftoppm -png -r 250 paper.pdf page`) and crop exact figure/table boxes with Pillow/ImageMagick into `public/article-figs/fig-01.png` so labels remain sharp inside the 43% reader pane.
- **Equations & Theorems**: show the verbatim equation on the right-hand reader block (clean Unicode/HTML math or rendered PNG), and animate a **concrete 2-number or toy-graph intuition** on the left theater — never copy a wall of Greek symbols onto the left canvas.
- **Topic-fit Mascot**: design one lightweight reusable SVG mascot (60–120 lines) that fits the domain (e.g., tiny paper-robot for ML papers, packet/gear for systems, little reader for essays) and reuse a `20px` walking version of it on `TopChapterBar`'s playhead so the whole video feels cohesive.

## 8. Audio Mastering Targets

- **Integrated Loudness**: `-14.0 LUFS` (`± 1.0 LUFS`, YouTube standard)
- **True Peak Ceiling**: `<= -1.0 dBTP` (target `-1.2` to `-1.6 dBTP` for AAC encoding headroom)
- **Voice Ducking**: True FFmpeg `sidechaincompress` (`threshold=0.018:ratio=5.5:attack=45:release=550`) driven by the mastered narration track so the warm ambient pad breathes up cleanly during pauses and tucks under speech.
- **Transition SFX (J-cut)**: Subtle filtered paper page-turn triggered 4–6 frames *before* visual chapter slides.
