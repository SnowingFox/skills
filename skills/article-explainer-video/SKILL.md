---
name: article-explainer-video
description: >-
  Turn technical articles, research blog posts, papers, or documentation into dual-pane editorial
  explainer videos in Remotion with a hand-drawn animated theater on the left, a synchronized
  spotlight reader of the original article and figures on the right, a top chapter progress bar,
  and continuous ElevenLabs v4 narration mastered to -14 LUFS. Use when the user asks to turn an
  article, paper, or blog post into a learning/explainer video, wants a split-screen "left
  animation + right original text" video (左动画右原文 / 原文对照讲解视频), or asks for a
  Remotion article walkthrough with voiceover and synced captions.
---

# Article Explainer Video (Left Animation + Right Original Article)

Produce high-retention technical learning videos in Remotion modeled on editorial split-screen
walkthroughs: a **fullscreen cinematic Cold Open** that transitions into a **top chapter progress
bar** over a **57% / 43% split stage** — hand-drawn metaphorical animation on the left, live
spotlight-scrolled original article & real figures on the right, single-line short subtitles below,
and continuous neural narration synced to exact character timestamps.

## Requirements

- Node.js + a Remotion 4 project (`remotion`, `@remotion/media`, `@remotion/transitions`,
  `@remotion/google-fonts`)
- `ffmpeg` and `ffprobe` on `PATH`
- Python 3.10+ (stdlib only for the bundled scripts)
- `elevenlabs` CLI authenticated (`elevenlabs auth status`) for studio continuous TTS (or fall
  back to `edge-tts` / another TTS if ElevenLabs is unavailable)

## Production Workflow

Track progress through these 7 stages:

```text
- [ ] 1. Ingest source article text & download original figures
- [ ] 2. Author script.json (Cold Open + chapters + beats + 7-14 char subtitle chunks + articleBlockIds)
- [ ] 3. Dry-run credit check, then synthesize continuous narration & timelineData.ts
- [ ] 4. Build/wire Remotion components (Cold Open -> Top Bar + 57/43 Split + SFX + Audio)
- [ ] 5. Audit timeline, block IDs, and TypeScript/ESLint (0 errors)
- [ ] 6. Render final 1080p MP4
- [ ] 7. Verify MP4 loudness (-14 LUFS / <= -1 dBTP) and visually QA 4 extracted frames
```

### Stage 1: Ingest Source Material & Real Figures (Web, arXiv/PDF, or Markdown)

1. **Extract full source content**:
   - **Web blog / docs URL**: fetch full HTML/Markdown (via `WebFetch`, `orca-search`, or `curl`) and download the original figures (`<img>` / SVG -> PNG) into `public/article-figs/`.
   - **Research paper (arXiv / PDF)**: download the PDF (or arXiv HTML `https://arxiv.org/html/<id>` when available for crisp vector/PNG figures). For PDF-only papers, extract text and crop/render real figures & key tables into `public/article-figs/` using `pdftoppm` / `pymupdf` (`fitz`). Never fabricate empirical charts or tables.
   - **Local Markdown / notes**: copy referenced images into `public/article-figs/`.
2. **Choose a narrative arc matching the source type**:
   - **Research paper**: Problem & core insight (Cold Open) -> Why existing methods fail -> Core idea with a toy example -> Architecture / algorithm walkthrough (real Figures 1–2) -> Key experiments & ablations (real benchmark plots/tables) -> Limitations -> Practical takeaways.
   - **Engineering / technical blog**: Hook paradox or real incident (Cold Open) -> Mental model -> Deep-dive case studies -> Trade-offs & anti-patterns -> Actionable checklist.
   - **Long-form essay / docs**: Anchor quote or question (Cold Open) -> Core framework -> Concrete stories/examples -> Key principles to apply today.
3. **Build `articleData.ts`**: convert the key original headings, verbatim excerpts/quotes, equations, and downloaded figures into ordered `ARTICLE_BLOCKS` (`heading`, `paragraph`, `figure`) with stable IDs and realistic `estHeight` values. Keep the source language verbatim on the right so learners can cross-read original phrasing alongside the narration (e.g. English paper on the right + Chinese or English narration & subtitles). See [references/remotion-components.md](references/remotion-components.md).

### Stage 2: Design Chapters, Beats & Conversational Script

Write a `script.json` file with:
- **8–12 concise chapters** (chapter bar labels: 2–5 Chinese chars or 1–3 short English words).
- **Cold Open (first 2–3 beats of Chapter 1, ~25–40s)** marked `"coldOpen": true`: hooks the
  viewer fullscreen before revealing the split-screen reader.
- **3–4 beats per chapter**, each linked via `"articleBlockId"` to an exact ID in `articleData.ts`.
- **Natural spoken narration** (`utterances[].text`) + **short single-line subtitle chunks**
  (`utterances[].chunks`, 7–14 Chinese chars / 4–8 English words each).
- Target **~4.7–5.0 Chinese chars/sec** (or ~155–165 English words/min) with everyday analogies and
  zero jargon walls. See [references/visual-and-script-guide.md](references/visual-and-script-guide.md).

Minimal `script.json` schema:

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
            {
              "text": "如果打开它的脑袋看一眼，它的长期记忆到底长什么样？",
              "chunks": ["如果打开它的脑袋看一眼", "它的长期记忆到底长什么样？"]
            }
          ]
        }
      ]
    }
  ]
}
```

### Stage 3: Continuous Narration & Character-Exact Timeline

Choose the narration backend:
- **Default (studio quality)**: **ElevenLabs CLI (`eleven_v4`)** — natural breathing, mixed-language technical terminology (e.g. Chinese explanation reading English paper terms cleanly), and exact character timestamps. Check quota first (`elevenlabs user get`), then dry-run to inspect character cost:

```bash
python3 scripts/build_elevenlabs_narration.py \
  --script script.json \
  --out-audio-dir public/narration \
  --out-ts src/explainer/timelineData.ts \
  --cache-dir .cache/elevenlabs_narration \
  --dry-run
```

Then run full synthesis + audio mastering + `timelineData.ts` generation (pick `--language-code zh` or `en` and a matching voice ID from [references/visual-and-script-guide.md](references/visual-and-script-guide.md)):

```bash
python3 scripts/build_elevenlabs_narration.py \
  --script script.json \
  --out-audio-dir public/narration \
  --out-ts src/explainer/timelineData.ts \
  --cache-dir .cache/elevenlabs_narration \
  --out-sfx public/sfx-page-turn.wav \
  --voice-id hkfHEbBvdQFNX4uWHqRF \
  --model-id eleven_v4 \
  --language-code zh \
  --speed 1.05
```

- **Fallback (no ElevenLabs quota / offline)**: use `edge-tts` (with `WordBoundary` subtitles) or another TTS engine that outputs the same `CHAPTERS` / `BEATS` / `SUBTITLES` contract in `timelineData.ts` plus `-14 LUFS` voice + sidechain-ducked BGM WAVs. Avoid aggressive `atempo` (>1.12x) and keep chapter-level grouping where supported.

What this script guarantees:
- **Chapter-level continuous synthesis**: merges beats per block (`ch1_cold`, `ch1_split`,
  `ch2`..`chN`) and passes `--previous-text` across blocks so tone flows naturally with zero
  per-sentence splice seams or `atempo` distortion.
- **Disk caching**: every block's MP3, WAV, and alignment JSON are cached by content hash;
  re-running after editing timing or 1 chapter never re-bills unchanged blocks. Pass
  `--timeline-only` to regenerate `timelineData.ts` in <1s without touching audio.
- **Zero-drift alignment**: maps every utterance to its exact character slice inside ElevenLabs
  `convert_with_timestamps` alignment, then partitions subtitle chunks strictly within each
  utterance via `difflib.SequenceMatcher`. Paraphrased subtitles can never escape their beat.
- **Broadcast audio mastering**: applies gentle vocal EQ + 2-pass linear `loudnorm` (`-14.1 LUFS`
  / `-1.6 dBTP`) and synthesizes a matched-duration warm ambient bed with real FFmpeg
  `sidechaincompress` Voice Ducking so the mixed MP4 lands right on `-14.0 LUFS` / `<= -1.1 dBTP`.

### Stage 4: Build the Dual-Pane Remotion Composition

Assemble the composition using the layout and component blueprints in
[references/remotion-components.md](references/remotion-components.md):

- **Cold Open (fullscreen 1920×1080)** smoothly cross-fades & reveals the top bar (`44px`) and
  **57% / 43% split stage** (`flex: 1.32` left theater / `flex: 1` right article reader) at
  `COLD_OPEN_END_FRAME`.
- **Top Chapter Progress Bar (`TopChapterBar`)**: dark elapsed fill + terracotta playhead +
  mini walking mascot synced to frame progress.
- **Left 57% Hand-Drawn Theater**: `TransitionSeries` with `slide({ direction: "from-right" })`,
  `springTiming`, and `motionBlur={{ shutterAngle: 180, samples: 8 }}`. Pick a simple topic-fit
  mascot or recurring visual actor (e.g., minimalist character, robot, node, or hand-sketched figure)
  and animate concrete physical metaphors (live SVG stroke drawing, toy numerical examples, tally
  marks, rubber stamps, sorting/moving objects) on warm paper (`#F5F2EB`) with **≥80% negative
  space** and **2–5 char props only**.
- **Right 43% Spotlight Reader (`ArticleReaderPanel`)**: authentic serif typography (`Newsreader`)
  on `#FAF8F4` showing the source paper/article verbatim (headings, paragraphs, equations, and
  original figures), auto-scrolling via `Easing.bezier(0.16, 1, 0.3, 1)` on every beat change.
  Active block renders at `opacity: 1` with a `3px` terracotta left border; inactive context
  recedes to `opacity: 0.21`.
- **Single-Line Subtitle Pill (`SubtitleOverlay`)**: centered in the lower safe band (`bottom: 24px`,
  `left/right: 96px`), never covering characters' feet or the horizon line.
- **Audio Tracks**: Narration (`volume={1.0}`), Ducked BGM (`volume={0.80}`), and subtle paper
  page-turn SFX J-cut 4–6 frames ahead of the Cold Open reveal and every chapter switch.

### Stage 5: Audit Before Rendering

Run both the timeline/block validator and linter — **do not render until both exit 0**:

```bash
python3 scripts/audit_timeline.py \
  --timeline src/explainer/timelineData.ts \
  --article src/explainer/articleData.ts
npm run lint
```

### Stage 6: Render Final MP4

```bash
npx remotion render <CompositionId> out/<video-name>.mp4 \
  --concurrency=8 --codec=h264 --crf=18 --audio-bitrate=192k
```

### Stage 7: Final Audio & Visual Verification

1. Verify rendered MP4 specs and integrated loudness (`-14.0 ± 1.0 LUFS`, True Peak `<= -1.0 dBTP`):

   ```bash
   python3 scripts/audit_timeline.py \
     --timeline src/explainer/timelineData.ts \
     --article src/explainer/articleData.ts \
     --mp4 out/<video-name>.mp4
   ```

   If integrated loudness drifts outside `[-15.0, -13.0]` LUFS or True Peak exceeds `-1.0 dBTP`,
   run a fast lossless-video (`-c:v copy`) 2-pass `loudnorm` remux on the audio stream.

2. Extract 4 representative frames from the **rendered MP4** (Cold Open, an early concept scene,
   a mid-video figure/metaphor scene, and the closing checklist) and inspect them visually to
   confirm subtitle placement, left/right alignment, and zero clipping:

   ```bash
   mkdir -p /tmp/explainer_qa
   ffmpeg -y -hide_banner -loglevel error -ss 18  -i out/<video-name>.mp4 -frames:v 1 /tmp/explainer_qa/01_cold.png
   ffmpeg -y -hide_banner -loglevel error -ss 180 -i out/<video-name>.mp4 -frames:v 1 /tmp/explainer_qa/02_early.png
   ffmpeg -y -hide_banner -loglevel error -ss 420 -i out/<video-name>.mp4 -frames:v 1 /tmp/explainer_qa/03_mid.png
   ffmpeg -y -hide_banner -loglevel error -ss 600 -i out/<video-name>.mp4 -frames:v 1 /tmp/explainer_qa/04_end.png
   ```

## Non-Negotiable Quality Laws

1. **No PPT bullet boxes on the left stage.** The right pane already carries the authoritative text.
   The left pane exists exclusively for visual storytelling: recurring character acting, objects,
   hand-drawn strokes, and short 2–5 character prop signs.
2. **Never splice TTS sentence-by-sentence or use FFmpeg `atempo`.** Synthesize continuous
   chapter-level blocks with `--previous-text` and native model speed so breathing and prosody
   sound human.
3. **Never align paraphrased subtitles with a greedy global cursor.** Always bind each utterance
   to its exact character slice in ElevenLabs `alignment`, then partition chunks inside that slice.
4. **Always enforce Spotlight contrast on the right reader.** Active block `opacity: 1.0` + left
   accent bar; inactive blocks `opacity: 0.21` (headings `0.34`). Full-opacity walls of text
   destroy focus.
5. **Respect 16:9 safe areas and `-14 LUFS` loudness.** Keep action inside 90% (`>= 96px` H /
   `>= 54px` V), critical titles inside 80%, and True Peak strictly `<= -1.0 dBTP`.

## Additional Resources

- Visual language, palette, typography, script-writing rules, and ElevenLabs voice options:
  [references/visual-and-script-guide.md](references/visual-and-script-guide.md)
- Remotion component blueprints (`ExplainerVideo`, `ArticleReaderPanel`, `TopChapterBar`,
  `SubtitleOverlay`, `articleData`, `fonts`):
  [references/remotion-components.md](references/remotion-components.md)
- Reusable narration builder CLI: [scripts/build_elevenlabs_narration.py](scripts/build_elevenlabs_narration.py)
- Timeline, block-ID & MP4 loudness auditor: [scripts/audit_timeline.py](scripts/audit_timeline.py)
