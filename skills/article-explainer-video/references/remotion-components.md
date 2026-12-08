# Remotion Component Blueprints

Production-tested architecture for the dual-pane editorial explainer video. Adapt names and visual
scenes to the target article while preserving the synchronization contracts (`BEATS`, `CHAPTERS`,
`SUBTITLES`, `COLD_OPEN_END_FRAME`, and `ARTICLE_BLOCKS`).

## 1. `articleData.ts` — Source Article Model & Cumulative Offsets

```ts
export type ArticleBlock =
  | { readonly id: string; readonly kind: "heading"; readonly text: string; readonly estHeight: number }
  | { readonly id: string; readonly kind: "paragraph"; readonly lead?: string; readonly text: string; readonly estHeight: number }
  | { readonly id: string; readonly kind: "figure"; readonly figNum: string; readonly src: string; readonly caption: string; readonly estHeight: number };

export const ARTICLE_BLOCKS: readonly ArticleBlock[] = [
  { id: "intro-quote", kind: "paragraph", text: "...", estHeight: 112 },
  { id: "fig-01", kind: "figure", figNum: "Figure 1", src: "article-figs/fig-01.png", caption: "...", estHeight: 330 },
  // ...ordered blocks matching the original article
];

// Precompute cumulative vertical Y offsets (including masthead & margins) for deterministic scrolling
export const ARTICLE_BLOCK_OFFSETS: Record<string, { y: number; height: number }> = (() => {
  const map: Record<string, { y: number; height: number }> = {};
  let cursor = 132; // masthead height + margin
  for (const b of ARTICLE_BLOCKS) {
    map[b.id] = { y: cursor, height: b.estHeight };
    const gap = b.kind === "figure" ? 24 : b.kind === "heading" ? 18 : 20;
    cursor += b.estHeight + gap;
  }
  return map;
})();
```

## 2. `ArticleReaderPanel.tsx` — Spotlight Auto-Scrolling Reader

Key behaviors:
- Resolves the current and previous beat from `BEATS`.
- Smoothly eases scroll position over `28` frames (`Easing.bezier(0.16, 1, 0.3, 1)`) so the active
  block centers near `VIEWPORT_ANCHOR_Y = 250`.
- Renders active block at `opacity: 1` with a `3px solid #B8422C` left accent bar; dims inactive
  paragraphs/figures to `0.21` and inactive headings to `0.34`.
- Adds top (`44px`) and bottom (`82px`) paper gradient masks so scrolled edges dissolve cleanly.

```tsx
import { Easing, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { ARTICLE_BLOCK_OFFSETS, ARTICLE_BLOCKS } from "../articleData";
import { EN_SERIF, ZH_SANS } from "../fonts";
import { BEATS } from "../timelineData";

export const ArticleReaderPanel = ({
  mastheadMeta,
  mastheadTitle,
}: {
  mastheadMeta: string;
  mastheadTitle: string;
}) => {
  const frame = useCurrentFrame();
  let beatIdx = BEATS.findIndex(
    (b, i) => frame >= b.startFrame && (frame < b.endFrame || i === BEATS.length - 1),
  );
  if (beatIdx < 0) beatIdx = 0;

  const currentBeat = BEATS[beatIdx];
  const prevBeat = beatIdx > 0 ? BEATS[beatIdx - 1] : currentBeat;

  const targetOffset = ARTICLE_BLOCK_OFFSETS[currentBeat.articleBlockId] ?? { y: 0, height: 150 };
  const prevOffset = ARTICLE_BLOCK_OFFSETS[prevBeat.articleBlockId] ?? targetOffset;

  const VIEWPORT_ANCHOR_Y = 250;
  const toScrollY = Math.max(0, targetOffset.y + targetOffset.height * 0.44 - VIEWPORT_ANCHOR_Y);
  const fromScrollY = Math.max(0, prevOffset.y + prevOffset.height * 0.44 - VIEWPORT_ANCHOR_Y);

  const elapsed = Math.max(0, frame - currentBeat.startFrame);
  const scrollT = interpolate(elapsed, [0, 28], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const scrollY = fromScrollY + (toScrollY - fromScrollY) * scrollT;

  return (
    <div style={{ position: "relative", width: "100%", height: "100%", backgroundColor: "#FAF8F4", borderLeft: "1px solid #DFD9CC", overflow: "hidden" }}>
      <div style={{ position: "relative", padding: "34px 38px 460px", translate: `0px ${-scrollY}px` }}>
        <div style={{ marginBottom: 24, paddingBottom: 16, borderBottom: "1px solid #E7E2D6", opacity: beatIdx <= 3 ? 0.92 : 0.2 }}>
          <div style={{ fontFamily: ZH_SANS, fontSize: 12, fontWeight: 700, letterSpacing: "0.09em", color: "#7C766B", marginBottom: 6 }}>
            {mastheadMeta}
          </div>
          <div style={{ fontFamily: EN_SERIF, fontSize: 28, fontWeight: 700, color: "#1B1A18", lineHeight: 1.2 }}>
            {mastheadTitle}
          </div>
        </div>

        {ARTICLE_BLOCKS.map((block) => {
          const isActive = block.id === currentBeat.articleBlockId;
          const opacity = isActive ? 1 : block.kind === "heading" ? 0.34 : 0.21;

          if (block.kind === "heading") {
            return (
              <div key={block.id} style={{ minHeight: block.estHeight, marginBottom: 14, paddingTop: 10, paddingLeft: 14, fontFamily: EN_SERIF, fontSize: 23, fontWeight: 700, color: "#1D1B18", lineHeight: 1.25, opacity }}>
                {block.text}
              </div>
            );
          }

          if (block.kind === "figure") {
            return (
              <div key={block.id} style={{ minHeight: block.estHeight, marginBottom: 20, paddingLeft: 14, padding: "6px 0 8px 14px", borderLeft: isActive ? "3px solid #B8422C" : "3px solid transparent", opacity }}>
                <div style={{ backgroundColor: "#FFFFFF", border: isActive ? "1px solid #D8D1C3" : "1px solid #ECE7DC", borderRadius: 6, padding: 8, overflow: "hidden", boxShadow: isActive ? "0 4px 16px rgba(43,41,38,0.08)" : "none" }}>
                  <Img src={staticFile(block.src)} style={{ width: "100%", height: "auto", maxHeight: 268, objectFit: "contain", display: "block" }} />
                </div>
                <div style={{ marginTop: 8, fontFamily: ZH_SANS, fontSize: 13.5, lineHeight: 1.45, color: "#4A463F" }}>
                  <strong style={{ color: "#B8422C" }}>{block.figNum}: </strong>
                  {block.caption}
                </div>
              </div>
            );
          }

          return (
            <div key={block.id} style={{ minHeight: block.estHeight, marginBottom: 16, padding: "4px 0 4px 14px", borderLeft: isActive ? "3px solid #B8422C" : "3px solid transparent", fontFamily: EN_SERIF, fontSize: 20, lineHeight: 1.56, color: "#1B1917", opacity }}>
              {block.lead && <strong style={{ color: "#151412", fontWeight: 700 }}>{block.lead} </strong>}
              {block.text}
            </div>
          );
        })}
      </div>

      <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 44, background: "linear-gradient(180deg, #FAF8F4 15%, rgba(250,248,244,0) 100%)", pointerEvents: "none", zIndex: 3 }} />
      <div style={{ position: "absolute", bottom: 0, left: 0, right: 0, height: 82, background: "linear-gradient(0deg, #FAF8F4 25%, rgba(250,248,244,0) 100%)", pointerEvents: "none", zIndex: 3 }} />
    </div>
  );
};
```

## 3. `TopChapterBar.tsx` — Progress Ribbon & Mascot Walker

```tsx
import { useCurrentFrame } from "remotion";
import { ZH_SANS } from "../fonts";
import { CHAPTERS } from "../timelineData";

export const TopChapterBar = ({ renderWalker }: { renderWalker?: (phase: number) => React.ReactNode }) => {
  const frame = useCurrentFrame();
  const activeIdx = Math.max(
    0,
    CHAPTERS.findIndex((c, i) => frame >= c.startFrame && (frame < c.endFrame || i === CHAPTERS.length - 1)),
  );
  const activeCh = CHAPTERS[activeIdx] ?? CHAPTERS[0];
  const withinCh = Math.max(0, Math.min(1, (frame - activeCh.startFrame) / Math.max(1, activeCh.endFrame - activeCh.startFrame)));
  const visualPct = ((activeIdx + withinCh) / CHAPTERS.length) * 100;

  return (
    <div style={{ position: "relative", width: "100%", height: 44, backgroundColor: "#ABA69B", display: "flex", alignItems: "stretch", borderBottom: "1px solid #8E897E" }}>
      <div style={{ position: "absolute", top: 0, left: 0, bottom: 0, width: `${visualPct}%`, backgroundColor: "#4D4A44", borderRight: "2px solid #C24D36" }} />
      {CHAPTERS.map((ch, idx) => (
        <div
          key={ch.id}
          style={{
            position: "relative",
            flex: 1,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            borderRight: idx < CHAPTERS.length - 1 ? "1px solid rgba(250,248,243,0.25)" : "none",
            fontFamily: ZH_SANS,
            fontSize: 17,
            fontWeight: idx === activeIdx ? 700 : 600,
            color: "#FAF8F3",
            opacity: idx === activeIdx ? 1 : idx < activeIdx ? 0.92 : 0.76,
            textShadow: "0 1px 2px rgba(0,0,0,0.25)",
            zIndex: 2,
            whiteSpace: "nowrap",
          }}
        >
          {ch.title}
        </div>
      ))}
      {renderWalker && (
        <div style={{ position: "absolute", top: 13, left: `${Math.max(1, Math.min(98.8, visualPct))}%`, transform: "translateX(-50%)", zIndex: 5 }}>
          {renderWalker(frame * 0.32)}
        </div>
      )}
    </div>
  );
};
```

## 4. `SubtitleOverlay.tsx` — Single-Line Lower-Band Pill

```tsx
import { Easing, interpolate, useCurrentFrame } from "remotion";
import { ZH_SANS } from "../fonts";
import { SUBTITLES } from "../timelineData";

export const SubtitleOverlay = () => {
  const frame = useCurrentFrame();
  const cue = SUBTITLES.find((s) => frame >= s.startFrame && frame <= s.endFrame + 2);
  if (!cue) return null;

  const localF = frame - cue.startFrame;
  const opacity = interpolate(localF, [0, 4], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.16, 1, 0.3, 1) });
  const slideY = interpolate(localF, [0, 6], [6, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.16, 1, 0.3, 1) });

  return (
    <div style={{ position: "absolute", left: 96, right: 96, bottom: 24, display: "flex", justifyContent: "center", pointerEvents: "none", zIndex: 25 }}>
      <div style={{ backgroundColor: "rgba(68,65,60,0.84)", color: "#FAF8F4", fontFamily: ZH_SANS, fontSize: 30, fontWeight: 600, lineHeight: 1.3, letterSpacing: "0.025em", padding: "7px 24px 8px", borderRadius: 9, boxShadow: "0 3px 12px rgba(25,22,18,0.16)", whiteSpace: "nowrap", opacity, translate: `0px ${slideY}px` }}>
        {cue.text}
      </div>
    </div>
  );
};
```

## 5. Root Composition Pattern (`ExplainerVideo.tsx`)

Wire Cold Open -> Split-Screen Reveal -> `TransitionSeries` (180° motion blur) -> 3 audio `<Track>`s:

- **Transition duration compensation**: Inside `TransitionSeries`, each non-final chapter's
  `durationInFrames` MUST be `(ch.endFrame - ch.startFrame) + TRANSITION_FRAMES` so the overlap
  of `TransitionSeries.Transition` keeps every chapter locked 1-to-1 with `CHAPTERS[idx].startFrame`!
- **J-cut SFX**: Trigger `sfx-page-turn.wav` at `COLD_OPEN_END_FRAME - 6` and `ch.startFrame - 4`
  (`volume={0.28}`, `durationInFrames={18}`) so the subtle paper rustle anticipates each slide.
- **Audio gain staging**: Keep Narration `<Audio>` at `volume={1.0}` and Ducked BGM `<Audio>` at
  `volume={0.80}` so the pre-calibrated `-14.1 LUFS` voice + sidechain-ducked bed render cleanly
  at `-14.0 LUFS` / `<= -1.2 dBTP`.

## 6. `fonts.ts`

```ts
import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { loadFont as loadNewsreader } from "@remotion/google-fonts/Newsreader";
import { loadFont as loadPatrickHand } from "@remotion/google-fonts/PatrickHand";

const serif = loadNewsreader("normal", { weights: ["400", "500", "600", "700"], subsets: ["latin"] });
const sans = loadInter("normal", { weights: ["400", "500", "600", "700"], subsets: ["latin"] });
const hand = loadPatrickHand("normal", { weights: ["400"], subsets: ["latin"] });

export const ZH_SANS = `${sans.fontFamily}, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif`;
export const ZH_SERIF = `${serif.fontFamily}, "Songti SC", "STSong", "Noto Serif SC", Georgia, serif`;
export const EN_SERIF = `${serif.fontFamily}, Georgia, serif`;
export const HAND_FONT = `${hand.fontFamily}, "Songti SC", "PingFang SC", cursive, sans-serif`;
```
