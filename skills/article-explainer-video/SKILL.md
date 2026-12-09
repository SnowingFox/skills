---
name: article-explainer-video
description: >-
  Turn technical articles, research blog posts, papers, or documentation into dual-pane editorial
  explainer videos in Remotion with Disney-inspired progressive hand-drawn cartoon acting on the
  left, a Pop-Out & Zoom spotlight reader of the original article and figures on the right, a top
  chapter progress bar, and continuous ElevenLabs v4 narration with 100% verbatim synced captions
  mastered to -14 LUFS and rendered at 2.5K Retina clarity. Use when the user asks to turn an
  article, paper, or blog post into a learning/explainer video, wants a split-screen "left
  animation + right original text" video (左动画右原文 / 原文对照讲解视频), or asks for a
  Remotion article walkthrough with voiceover and synced captions.
---

# Article Explainer Video (Left Cartoon Acting + Right Pop-Out Original Article)

Produce high-retention technical learning videos in Remotion modeled on editorial split-screen
cartoon walkthroughs: a **fullscreen cinematic Cold Open** that transitions into a **warm framed
editorial mat** with a **48px top chapter bar** over a **57% / 43% split stage** — progressive
hand-drawn physical cartoon acting on the left, a **Pop-Out & Zoom** spotlight reader of the
original article & real figures on the right, verbatim millisecond-synced single-line subtitles
below, and continuous neural narration mastered to `-14 LUFS` at **2.5K Retina (`2880×1620`)**.

## Requirements

- Node.js + a Remotion 4 project (`remotion`, `@remotion/media`, `@remotion/transitions`,
  `@remotion/google-fonts`)
- `ffmpeg` and `ffprobe` on `PATH`
- Python 3.10+ (stdlib only for the bundled scripts)
- `elevenlabs` CLI authenticated (`elevenlabs auth status`) or `ELEVENLABS_API_KEY` /
  `ELEVENLABS_OAUTH_TOKEN` set for headless Linux/Cloud VMs (or fallback TTS if unavailable)

## Production Workflow

Track progress through these 7 stages:

```text
- [ ] 1. Ingest source article(s) & download real figures (pick completed frames for animated GIFs)
- [ ] 2. Author script.json (Cold Open + chapters + beats + natural spoken narration + articleBlockIds)
- [ ] 3. Dry-run credit check, then synthesize continuous narration & verbatim timelineData.ts
- [ ] 4. Build V3 Remotion components (Cold Open -> 48px Rail Bar + Mat + Cartoon Acting + Pop-Out Reader)
- [ ] 5. Audit timeline, block IDs, lint (0 errors), and visually inspect 4 PNG stills for zero overflow
- [ ] 6. Render final 2.5K Retina MP4 (2880×1620, PNG intermediate frames, CRF 14)
- [ ] 7. Verify MP4 loudness (-14 LUFS / <= -1 dBTP) and visually QA 4 frames extracted from the MP4
```

### Stage 1: Ingest Source Material & Real Figures (Web, arXiv/PDF, or Markdown)

1. **Extract full source content**:
   - **Web blog / docs URL**: fetch full HTML/Markdown (via `WebFetch`, `orca-search`, or `urllib`)
     and download all original figures (`<img>` / SVG -> PNG) into `public/<topic>-figs/`.
   - **Animated GIF figures**: never blindly grab frame 0 or a mid-loop reset frame! Render a `3×2`
     contact sheet (`ffmpeg -vf "select=...,tile=3x2" -fps_mode vfr`) and extract the sharpest
     **fully populated** animation frame as PNG.
   - **Research paper (arXiv / PDF)**: prefer arXiv HTML (`https://arxiv.org/html/<id>`) for clean
     PNG/SVG figures; for PDF-only papers, render at 250 DPI (`pdftoppm -png -r 250`) and crop real
     figures/tables. Never fabricate empirical charts.
2. **Choose a narrative arc matching the source type**:
   - **Research paper**: Problem & core insight (Cold Open) -> Why prior methods fail -> Toy intuition
     -> Method & architecture (real figures) -> Empirical results & ablations -> Honest limits ->
     Actionable checklist.
   - **Engineering blog / multi-article synthesis**: Paradox/incident hook (Cold Open) -> Chronological
     evolution or core mental model -> Concrete failure modes & real cases -> Actionable rules.
3. **Build `articleData.ts`**: convert original headings, verbatim excerpts, code/spec blocks
   (`kind: "code"`), multi-article dividers (`kind: "articleHeader"`), and downloaded figures into
   ordered `ARTICLE_BLOCKS` with stable IDs and realistic `estHeight` values. See
   [references/remotion-components.md](references/remotion-components.md).

### Stage 2: Design Chapters, Beats & Conversational Script

Write a `script.json` file with:
- **8–12 concise chapters** (top-bar labels: 2–5 Chinese chars or 1–3 short English words).
- **Cold Open (first 2–3 beats of Chapter 1, ~30–50s)** marked `"coldOpen": true`: fullscreen visual
  hook -> anchor quote push-in -> live pencil/metaphor transition into the split reader.
- **2–4 beats per chapter**, each linked via `"articleBlockId"` to an exact ID in `articleData.ts`.
- **Natural spoken narration** (`utterances[].text`) — leave `"chunks": []` because Stage 3 slices
  100% **verbatim** millisecond-exact subtitles directly from ElevenLabs character timestamps!
- Target **~4.8–5.3 Chinese chars/sec** (at `eleven_v4` speed `1.05`, ~15 min ≈ 4,000–4,600 chars;
  ~8 min ≈ 2,200–2,600 chars). See [references/visual-and-script-guide.md](references/visual-and-script-guide.md).

```json
{
  "fps": 30,
  "chapters": [
    {
      "id": "ch1",
      "title": "开场",
      "enTitle": "Cold Open",
      "beats": [
        {
          "id": "ch1-1",
          "articleBlockId": "intro-quote",
          "coldOpen": true,
          "utterances": [
            { "text": "咱们今天聊个特别扎心、但几乎每家公司都踩过的大坑。", "chunks": [] }
          ]
        }
      ]
    }
  ]
}
```

### Stage 3: Continuous Narration & Verbatim Character-Exact Timeline

Check quota first (`elevenlabs user get`), dry-run (`--dry-run`) to inspect character cost, then run
full synthesis (set `ELEVENLABS_API_KEY` or `ELEVENLABS_OAUTH_TOKEN` on headless Linux/Cloud VMs so
no CLI install is needed; pass `--no-bgm` for crisp pure-voiceover learning videos):

```bash
python3 scripts/build_elevenlabs_narration.py \
  --script script.json \
  --out-audio-dir public/narration \
  --out-ts src/explainer/timelineData.ts \
  --cache-dir .cache/elevenlabs_narration \
  --out-sfx public/sfx-page-turn.wav \
  --voice-id bss6xwA9ygVKRihgIbhZ \
  --model-id eleven_v4 \
  --language-code zh \
  --output-format mp3_44100_192 \
  --speed 1.05 \
  --no-bgm
```

What this script guarantees:
- **Chapter-level continuous synthesis**: merges beats per block (`ch1_cold`, `ch1_split`,
  `ch2`..`chN`), passes `--previous-text` across blocks, and auto-retries HTTP 429/5xx with backoff.
- **100% verbatim millisecond subtitle sync (default)**: slices ElevenLabs' actual spoken
  `alignment["characters"]` at natural punctuation (`，。？！；：、`), merges short leading
  connectors (`第一，`/`第二，`) forward, and splits long clauses on natural CJK/ASCII word
  boundaries — zero lag, zero dropped words, zero `atempo` distortion!
- **Content-hashed disk cache**: unchanged blocks never re-bill; pass `--timeline-only` to rebuild
  `timelineData.ts` in <1s without touching audio.
- **Broadcast audio mastering**: gentle vocal EQ + 2-pass linear `loudnorm` (`-14.0 LUFS / -1.4 dBTP`
  with `--no-bgm`, or `-14.1 LUFS` + FFmpeg `sidechaincompress` Voice Ducking when BGM is enabled).

### Stage 4: Build the V3 Dual-Pane Remotion Composition

Assemble the composition using [references/remotion-components.md](references/remotion-components.md):

- **Cold Open (fullscreen `1920×1080`)**: use a full-width `1920px` hand-drawn horizon ground (never
  reuse a `1094px` split-pane ground!), smoothly transitioning into the framed split stage over `26`
  frames (`Easing.bezier(0.16, 1, 0.3, 1)`).
- **Warm Editorial Mat & `48px` Top Chapter Bar**: frame left (`#F4F1E8`) and right (`#FAF8F4`) panes
  inside a warm `#EBE6DA` mat (`padding: 12px 14px`, `gap: 12px`, `borderRadius: 10px`). Place the
  mini walking mascot on a dedicated **`6px` bottom track rail** in `TopChapterBar` so it NEVER
  overlaps chapter labels.
- **Left 57% Hand-Drawn Theater (Disney / Cartoon Physical Acting)**: `TransitionSeries` with
  `slide({ direction: "from-right" })`, `springTiming`, and `motionBlur={{ shutterAngle: 180, samples: 8 }}`.
  - **Protagonist scale**: keep the mascot large and expressive (`scale: 1.16–1.30`) physically acting
    on the warm paper hill with **≥75–80% negative space**.
  - **Progressive Story-Built Architecture Diagrams**: NEVER dump a complete flowchart or 4 static
    rounded PPT boxes on frame 0! Build diagrams **step-by-step in lockstep with narration** using
    physical cartoon props (`RingingClock`, `MailboxPost` with popping red flag, `FlyingLetter` along
    curved Bézier arcs, `WoodenPoleGauge` with sliding terracotta flags, `BalanceScale`, `TornPaper`
    ripping old assumptions in half, rustic `PinnedBoard` with red thumbtack & live checkmarks).
  - **Auto-sizing zero-overflow containers**: every signboard, stamp, and nameplate MUST auto-compute
    width from exact CJK/ASCII pixel metrics (`+48px` padding) so text NEVER overflows borders.
  - **Restraint & 4-Tone Harmony**: stay calm and refined (`#F4F1E8` paper, `#D6D0C4` taupe hill,
    `#262421` charcoal ink, `#BE442C` terracotta accent) — never garish or visually chaotic.
- **Right 43% Pop-Out & Zoom Spotlight Reader (`ArticleReaderPanel`)**: authentic serif typography
  (`Newsreader`, `20.5px` body, `14.2px` monospace code blocks, optional sticky multi-article pill).
  When narration enters a beat, the active paragraph, code block, or figure **physically lifts off
  the page** as an elevated spring callout card (`scale: 1.0 -> 1.044`, `#FFFDF9`, warm drop shadow,
  `4px` terracotta left bar + subtle lead underline highlight) while surrounding context fades to `0.22`.
- **Single-Line Subtitle Pill (`SubtitleOverlay`)**: centered at `bottom: 36px` (`left/right: 96px`,
  `fontSize: 31px`, `rgba(44, 42, 38, 0.88)`) clear of browser player scrub bars.
- **Audio Tracks**: Narration (`volume={1.0}`), optional Ducked BGM (omit by default for crisp
  learning videos unless music is requested), and subtle paper page-turn Foley SFX J-cut 4–6 frames
  ahead of the Cold Open reveal and every chapter switch.

### Stage 5: Audit & Visual Spot-Check BEFORE Full Render

Run the validator and linter, AND render 4 crisp 2.5K Retina PNG stills (`--scale=1.5 --image-format=png`)
of your Cold Open and densest scenes — visually inspect every pixel for text clipping, border
touching, or prop collisions BEFORE starting the full render:

```bash
python3 scripts/audit_timeline.py \
  --timeline src/explainer/timelineData.ts \
  --article src/explainer/articleData.ts
npm run lint
```

### Stage 6: Render Final MP4 at 2.5K Retina Clarity (`2880×1620`)

Never render text-heavy editorial videos with default 1080p JPEG-80 (4:2:0 chroma subsampling cuts
1080p red/thin text color resolution down to `960×540`!). Render lossless PNG frames at `1.5×` scale
(`2880×1620`) with `--crf=14`:

```bash
npx remotion render <CompositionId> out/<video-name>.mp4 \
  --scale=1.5 --image-format=png --codec=h264 --crf=14 --audio-bitrate=192k \
  --concurrency=10 --log=warn
```

### Stage 7: Final Audio & Visual Verification

1. Verify rendered MP4 specs and EBU R128 loudness (`-14.0 ± 1.0 LUFS`, True Peak `<= -1.0 dBTP`):

   ```bash
   python3 scripts/audit_timeline.py \
     --timeline src/explainer/timelineData.ts \
     --article src/explainer/articleData.ts \
     --mp4 out/<video-name>.mp4
   ```

2. Extract 4 frames directly from the **rendered MP4** (Cold Open, early beat, mid figure/diagram
   beat, closing beat) and visually inspect them to verify final render fidelity.

## Non-Negotiable Quality Laws

1. **Progressive cartoon physical acting — ZERO static PPT slides.** Never dump 4 bordered text boxes
   or a complete flowchart on frame 0. Let a large expressive protagonist (`1.16–1.30x`) physically
   act out concrete examples step-by-step with restrained 4-tone props and ≥75% whitespace.
2. **Right-pane Pop-Out & Zoom elevation.** Active excerpt/code/figure MUST lift off the page
   (`scale 1.044`, `#FFFDF9`, warm drop shadow, `4px` terracotta left bar) while inactive text dims
   to `0.22` — making side-by-side reading effortless.
3. **100% verbatim millisecond captions & native-speed voice.** Never abbreviate captions or distort
   TTS with FFmpeg `atempo`. Slice captions directly from ElevenLabs character timestamps.
4. **Auto-width zero-overflow & 2.5K Retina clarity (`2880×1620`, PNG + CRF 14).** Auto-measure every
   sign/stamp/tag width, keep the TopChapterBar mascot on a dedicated `6px` bottom rail, raise
   subtitles to `bottom: 36px`, and visually QA stills before rendering.
5. **Respect 16:9 safe areas & `-14 LUFS` broadcast audio.** Keep action inside 90% (`>= 96px` H /
   `>= 54px` V), True Peak `<= -1.0 dBTP`, and J-cut page-turn SFX 4–6 frames ahead of chapter cuts.

## Additional Resources

- Visual language, Disney cartoon-acting playbook, voice guide & audio mastering:
  [references/visual-and-script-guide.md](references/visual-and-script-guide.md)
- V3 Remotion component & `CartoonProps` blueprints:
  [references/remotion-components.md](references/remotion-components.md)
- Reusable narration builder CLI (local CLI + Cloud HTTPS Bearer/API key + verbatim sync):
  [scripts/build_elevenlabs_narration.py](scripts/build_elevenlabs_narration.py)
- Timeline, block-ID & MP4 loudness auditor:
  [scripts/audit_timeline.py](scripts/audit_timeline.py)
