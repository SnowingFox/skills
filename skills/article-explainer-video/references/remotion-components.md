# V3 Remotion Component & CartoonProps Blueprints

Production-tested V3 architecture for dual-pane editorial explainer videos featuring the warm
editorial mat, **Pop-Out & Zoom** spotlight reader, bottom-rail `TopChapterBar`, auto-measuring
zero-overflow `SketchSign`, and progressive `CartoonProps` physical acting primitives.

## 1. `articleData.ts` — Multi-Block & Multi-Article Source Schema

```ts
export type ArticleBlock =
  | { readonly id: string; readonly kind: "articleHeader"; readonly badge: string; readonly date: string; readonly title: string; readonly url: string; readonly estHeight: number }
  | { readonly id: string; readonly kind: "heading"; readonly text: string; readonly estHeight: number }
  | { readonly id: string; readonly kind: "paragraph"; readonly lead?: string; readonly text: string; readonly estHeight: number }
  | { readonly id: string; readonly kind: "code"; readonly label: string; readonly code: string; readonly estHeight: number }
  | { readonly id: string; readonly kind: "figure"; readonly figNum: string; readonly src: string; readonly caption: string; readonly estHeight: number };

export const ARTICLE_BLOCK_OFFSETS: Record<string, { y: number; height: number }> = (() => {
  const map: Record<string, { y: number; height: number }> = {};
  let cursor = 132;
  for (const b of ARTICLE_BLOCKS) {
    map[b.id] = { y: cursor, height: b.estHeight };
    const gap = b.kind === "figure" ? 24 : b.kind === "code" || b.kind === "articleHeader" ? 22 : b.kind === "heading" ? 18 : 20;
    cursor += b.estHeight + gap;
  }
  return map;
})();
```

## 2. `ArticleReaderPanel.tsx` — V3 Pop-Out & Zoom Spotlight Reader

Key V3 upgrade: when narration enters a beat, the active paragraph, code block, or figure **lifts off
the page** via a spring elevation callout card (`scale: 1.0 -> 1.044`, `#FFFDF9`, warm drop shadow,
`4px solid #BE442C` left bar, subtle terracotta lead highlight), while surrounding context fades to `0.22`:

```tsx
const elapsed = Math.max(0, frame - currentBeat.startFrame);
const scrollT = interpolate(elapsed, [0, 26], [0, 1], {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
  easing: Easing.bezier(0.16, 1, 0.3, 1),
});
const popLift = interpolate(elapsed, [4, 24], [0, 1], {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
  easing: Easing.spring({ damping: 16, stiffness: 170 }),
});

// Apply to active paragraph, code block, or figure:
const cardStyle: React.CSSProperties = isActive
  ? {
      position: "relative",
      zIndex: 5,
      backgroundColor: "#FFFDF9",
      border: "1.5px solid rgba(190, 68, 44, 0.34)",
      borderLeft: "4px solid #BE442C",
      borderRadius: 10,
      padding: "14px 18px",
      marginLeft: -16,
      marginRight: -16,
      boxShadow: `0 ${Math.round(8 + popLift * 14)}px ${Math.round(20 + popLift * 24)}px rgba(38, 36, 33, ${0.06 + popLift * 0.08})`,
      transform: `translateY(${-popLift * 3}px) scale(${1 + popLift * 0.044})`,
      transformOrigin: "center center",
      opacity: 1,
    }
  : {
      position: "relative",
      zIndex: 1,
      paddingLeft: 14,
      borderLeft: "3px solid transparent",
      opacity: block.kind === "heading" ? 0.34 : 0.22,
    };
```

## 3. `TopChapterBar.tsx` — `48px` Bar with Dedicated `6px` Bottom Mascot Rail

Keeping the walking mascot on a dedicated `6px` bottom rail guarantees it NEVER overlaps chapter labels:

```tsx
<div style={{ position: "relative", width: "100%", height: 48, backgroundColor: "#ABA69B", display: "flex", alignItems: "stretch", paddingBottom: 6, borderBottom: "1px solid #8E897E" }}>
  <div style={{ position: "absolute", top: 0, left: 0, bottom: 6, width: `${visualPct}%`, backgroundColor: "#4D4A44", borderRight: "2px solid #BE442C" }} />
  <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 6, backgroundColor: "#8E897E" }}>
    <div style={{ height: "100%", width: `${visualPct}%`, backgroundColor: "#BE442C" }} />
  </div>
  {/* ...evenly spaced chapter tabs (flex: 1, fontSize: 16-17)... */}
  <div style={{ position: "absolute", bottom: -4, left: `${Math.max(1, Math.min(98.8, visualPct))}%`, transform: "translateX(-50%) scale(0.76)", zIndex: 5 }}>
    <MiniClaudeWalker walkPhase={frame * 0.32} />
  </div>
</div>
```

## 4. `SubtitleOverlay.tsx` — Raised Verbatim Single-Line Pill

Positioned at `bottom: 36px` (clear of browser player scrub bars) with `fontSize: 31px`:

```tsx
<div style={{ position: "absolute", left: 96, right: 96, bottom: 36, display: "flex", justifyContent: "center", pointerEvents: "none", zIndex: 25 }}>
  <div style={{ backgroundColor: "rgba(44, 42, 38, 0.88)", color: "#FAF8F4", fontFamily: ZH_SANS, fontSize: 31, fontWeight: 600, lineHeight: 1.32, padding: "8px 26px 9px", borderRadius: 10, boxShadow: "0 4px 16px rgba(25, 22, 18, 0.22)", whiteSpace: "nowrap", opacity, translate: `0px ${slideY}px` }}>
    {cue.text}
  </div>
</div>
```

## 5. Warm Editorial Mat Frame (`ExplainerVideo.tsx`)

Wrap the 57%/43% split stage inside a warm `#EBE6DA` mat so both panes feel like tactile paper cards:

```tsx
<div style={{ flex: 1, display: "flex", minHeight: 0, padding: "12px 14px", gap: 12, backgroundColor: "#EBE6DA" }}>
  <div style={{ flex: 1.32, position: "relative", overflow: "hidden", backgroundColor: "#F4F1E8", borderRadius: 10, border: "1px solid #DFD9CC" }}>
    <TransitionSeries>{/* chapters + 14-frame slide with motionBlur={{ shutterAngle: 180, samples: 8 }} */}</TransitionSeries>
  </div>
  <div style={{ flex: 1, position: "relative", minHeight: 0, translate: `${(1 - splitReveal) * 140}px 0px` }}>
    <ArticleReaderPanel />
  </div>
</div>
```

- **Transition duration compensation**: non-final chapters in `TransitionSeries` MUST use
  `(ch.endFrame - ch.startFrame) + TRANSITION_FRAMES` so chapters stay locked 1-to-1 with `CHAPTERS`.
- **J-cut Foley SFX**: trigger `sfx-page-turn.wav` at `COLD_OPEN_END_FRAME - 6` and `ch.startFrame - 4`.

## 6. Auto-Width Zero-Overflow Guardrail (`SketchSign` / `SketchRedStamp` / `tag`)

NEVER render hand-drawn text boxes with fixed `w` alone. Always auto-expand width using exact
CJK/ASCII pixel width estimation so no character can ever poke past a border:

```ts
const measureTextPx = (s: string, fs: number) => {
  let units = 0;
  for (const ch of s) {
    if (ch === " ") units += 0.36;
    else if (ch.charCodeAt(0) > 255) units += 1.06;
    else if (ch >= "A" && ch <= "Z") units += 0.72;
    else units += 0.58;
  }
  return units * fs;
};

const autoW = Math.max(
  w,
  Math.ceil(measureTextPx(text, fontSize) + 50),
  subtext ? Math.ceil(measureTextPx(subtext, subFontSize) + 46) : 0,
);
```

## 7. Physical Cartoon Acting Primitives (`CartoonProps.tsx`)

Build progressive, story-driven diagrams out of 7 cohesive warm-paper primitives instead of static boxes:

| Component | Best Used For | Key Motion Behavior |
|---|---|---|
| `FlyingLetter` | Events, tool calls, handoffs, replies | Moves envelope along quadratic Bézier `(x0,y0 -> cx,cy -> x1,y1)` while drawing its dashed arc live |
| `MailboxPost` | Event Inbox, Outbox, queues | Wooden postbox planted in hill; terracotta flag snaps upright when an item arrives |
| `WoodenPoleGauge` | Cost drops (`-78%`), latency (`-60%`), prompt cuts (`-80%`), thresholds | Vertical wooden pole (`0–100`) with sliding triangular terracotta flags |
| `PinnedBoard` | Checklists, shift rituals, 4–6 principles | Single rustic whiteboard pinned with a red thumbtack to a wooden post; lines reveal with hand-drawn checkmarks |
| `BalanceScale` | Trade-offs, self-eval bias, 1× vs 15× token tax | Beam physically tilts via spring easing when weight shifts |
| `TornPaper` | Removing stale scaffolds, clearing bloat, rejecting myths | Document rips down a jagged center line into two drifting halves |
| `RingingClock` | Timers, schedules, latency waits | Alarm clock physically shakes with terracotta sound arcs when active |
