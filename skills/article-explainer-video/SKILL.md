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

Then run full synthesis + audio mastering + `timelineData.ts` generation (pick `--language-code zh` or `en`, pass `--no-bgm` for pure voiceover + Foley SFX videos, and set `ELEVENLABS_API_KEY` or `ELEVENLABS_OAUTH_TOKEN` on headless Linux/Cloud VMs so no CLI login is required):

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
  --speed 1.05 \
  --no-bgm
```

What this script guarantees:
- **Chapter-level continuous synthesis**: merges beats per block (`ch1_cold`, `ch1_split`,
  `ch2`..`chN`), passes `--previous-text` across blocks, and auto-retries HTTP 429/5xx with backoff.
- **100% verbatim millisecond subtitle sync (default)**: splits ElevenLabs' actual spoken
  `alignment["characters"]` at natural punctuation (`，。？！；：、`), merges short leading
  connectors (`第一，`/`第二，`) forward, and breaks long clauses on natural CJK/word boundaries so
  captions NEVER lag or summarize away half the narration!
- **Disk caching**: every block's MP3, WAV, and alignment JSON are cached by content hash;
  pass `--timeline-only` to regenerate `timelineData.ts` in <1s without touching audio.
- **Broadcast audio mastering**: applies gentle vocal EQ + 2-pass linear `loudnorm` (`-14.0 LUFS`
  / `-1.4 dBTP` in `--no-bgm` mode, or `-14.1 LUFS` + true FFmpeg `sidechaincompress` Voice Ducking
  when BGM is enabled).

### Stage 4: Build the Dual-Pane Remotion Composition

Assemble the composition using the layout and component blueprints in
[references/remotion-components.md](references/remotion-components.md):

- **Cold Open (fullscreen 1920×1080)** smoothly cross-fades & reveals the top bar (`44px`) and
  **57% / 43% split stage** (`flex: 1.32` left theater / `flex: 1` right article reader) at
  `COLD_OPEN_END_FRAME`.
- **Top Chapter Progress Bar (`TopChapterBar`)**: dark elapsed fill + dedicated `6px` bottom
  progress rail holding the mini walking mascot so it NEVER overlaps chapter labels.
- **Left 57% Hand-Drawn Theater (Disney / Cartoon Physical Acting)**: `TransitionSeries` with
  `slide({ direction: "from-right" })`, `springTiming`, and `motionBlur={{ shutterAngle: 180, samples: 8 }}`,
  framed inside a rounded editorial mat (`borderRadius: 10px`, `border: 1px solid #DFD9CC`).
  - **Protagonist scale**: keep the mascot large and expressive (`scale: 1.16–1.30`) so it physically
    acts out every concept on the warm paper hill (`#F4F1E8`) with **≥75–80% negative space**.
  - **Progressive Story-Built Architecture Diagrams**: NEVER dump a complete flowchart or 4 static
    rounded PPT cards all at once on frame 0! Build diagrams **step-by-step in lockstep with
    narration** through tangible physical props (`RingingClock`, `MailboxPost` with popping red flag,
    `FlyingLetter` along curved Bézier motion arcs, `WoodenPoleGauge` with sliding terracotta flags,
    `BalanceScale`, `TornPaper` physically ripping old assumptions in half, rustic `PinnedBoard` with
    red thumbtack & live checkmarks).
  - **Auto-sizing zero-overflow containers**: every signboard, stamp, and nameplate MUST auto-compute
    width from exact CJK/ASCII text metrics (`+48px` padding) so text NEVER overflows borders.
  - **Restraint & 4-Tone Harmony**: keep palette calm (`#F4F1E8` paper, `#D6D0C4` taupe hill, `#262421`
    charcoal ink, `#BE442C` terracotta accent) — clean, uncrowded, never garish or hyperactive.
- **Right 43% Pop-Out & Zoom Spotlight Reader (`ArticleReaderPanel`)**: authentic serif typography
  (`Newsreader`, `20.5px` body, `14.5px` monospace code blocks, sticky multi-article source pill)
  framed in a matching rounded card (`#FAF8F4`). When narration enters a beat, the active paragraph,
  code snippet, or real figure **physically lifts off the page** via a spring pop-out callout card
  (`scale: 1.0 -> 1.044`, `#FFFDF9` surface, warm drop shadow, `4px` terracotta left bar + subtle lead
  highlight) while surrounding context recedes to `0.22` opacity!
- **Single-Line Subtitle Pill (`SubtitleOverlay`)**: centered at `bottom: 36px` (`left/right: 96px`,
  `fontSize: 31px`) so browser video player scrub bars never darken or cover captions.
- **Audio Tracks**: Narration (`volume={1.0}`), optional Ducked BGM (omit when user prefers clean
  voice-only!), and subtle paper page-turn Foley SFX J-cut 4–6 frames ahead of the Cold Open reveal
  and every chapter switch.

### Stage 5: Audit & Visual Spot-Check Before Rendering

Run both the timeline/block validator and linter, AND render 2–4 crisp 2.5K Retina stills (`--scale=1.5 --image-format=png`) of your densest scenes to inspect visually for any box/text overlap BEFORE spending minutes on the full render:

```bash
python3 scripts/audit_timeline.py \
  --timeline src/explainer/timelineData.ts \
  --article src/explainer/articleData.ts
npm run lint
```

### Stage 6: Render Final MP4 at 2.5K Retina Clarity (`2880×1620`)

Never render text-heavy editorial videos with default JPEG-80 at 1080p (it softens thin serif text
and code blocks on Retina displays). Render lossless PNG frames at `1.5x` scale (`2880×1620`) with
`--crf=15`:

```bash
npx remotion render <CompositionId> out/<video-name>.mp4 \
  --scale=1.5 --image-format=png --codec=h264 --crf=15 --audio-bitrate=192k \
  --concurrency=12 --log=warn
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

1. **No static PPT bullet boxes on the left stage — show restrained interactive behavior.**
   The right pane carries the authoritative text. Use the left pane for physical acting and live
   cause-and-effect demos (e.g. a pencil crossing out `.md` vs locked `.json` flipping `passes`,
   live score bars reacting to a UI morph, packets crossing a Proxy/Vault or batching into an
   Inbox), while keeping animation **restrained** (clean whitespace, zero visual overload).
2. **Never abbreviate subtitles or distort voice with FFmpeg `atempo`.** Synthesize continuous
   chapter-level blocks at native model speed (`1.0x–1.05x`), and emit **100% verbatim captions**
   sliced directly from ElevenLabs character timestamps so spoken audio and captions match to the
   millisecond.
3. **Render crisp 2.5K Retina (`2880×1620`, `--scale=1.5 --image-format=png --crf=15`).**
   Never export small editorial text or code snippets through default low-quality 1080p JPEG.
4. **Always enforce Spotlight contrast & clean chrome.** Active right block `opacity: 1.0` + left
   terracotta bar; inactive blocks `opacity: 0.21`; TopChapterBar mascot on a dedicated bottom rail
   (never overlapping tab text); subtitles raised to `bottom: 36px`.
5. **Respect 16:9 safe areas and `-14 LUFS` loudness.** Keep action inside 90% (`>= 96px` H /
   `>= 54px` V) and True Peak strictly `<= -1.0 dBTP`. Visually inspect key stills before full render.

## Additional Resources

- Visual language, palette, typography, script-writing rules, and ElevenLabs voice options:
  [references/visual-and-script-guide.md](references/visual-and-script-guide.md)
- Remotion component blueprints (`ExplainerVideo`, `ArticleReaderPanel`, `TopChapterBar`,
  `SubtitleOverlay`, `articleData`, `fonts`):
  [references/remotion-components.md](references/remotion-components.md)
- Reusable narration builder CLI: [scripts/build_elevenlabs_narration.py](scripts/build_elevenlabs_narration.py)
- Timeline, block-ID & MP4 loudness auditor: [scripts/audit_timeline.py](scripts/audit_timeline.py)
