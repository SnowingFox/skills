#!/usr/bin/env python3
"""
Timeline, Article-Block Mapping & MP4 Broadcast Loudness Auditor.

Checks:
  1. `timelineData.ts`: chapter/beat/subtitle monotonicity, zero overlaps, sensible durations,
     and speaking pace.
  2. `articleData.ts` (optional): every `beat.articleBlockId` exists in `ARTICLE_BLOCKS`.
  3. Final MP4 (optional): verifies stream specs via `ffprobe` and measures integrated loudness
     (-14.0 +/- 1.0 LUFS) and True Peak (<= -1.0 dBTP) via `ffmpeg loudnorm`.

Exit code 0 if all checks pass, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


def extract_ts_array(ts_text: str, export_name: str) -> list[dict]:
    # Locate the start of the array, then let the JSON decoder find its true end.
    # A regex up to the first `];` truncates valid JSON when a string literal
    # (e.g. a subtitle or beat title) itself contains `];`.
    m = re.search(rf"export const {export_name}\s*:[^=]+=\s*", ts_text)
    if not m:
        raise ValueError(f"Could not locate `export const {export_name}` array in timeline file")
    value, _ = json.JSONDecoder().raw_decode(ts_text, m.end())
    return value


def extract_article_ids(article_text: str) -> set[str]:
    return set(re.findall(r'\bid\s*:\s*["\']([^"\']+)["\']', article_text))


def audit_timeline(timeline_path: Path, article_path: Path | None) -> list[str]:
    errors: list[str] = []
    ts_text = timeline_path.read_text(encoding="utf-8")
    chapters = extract_ts_array(ts_text, "CHAPTERS")
    beats = extract_ts_array(ts_text, "BEATS")
    subs = extract_ts_array(ts_text, "SUBTITLES")

    total_sec = chapters[-1]["endSec"] if chapters else 0.0
    total_sub_chars = sum(len(s["text"]) for s in subs)
    print(f"[TIMELINE] {len(chapters)} chapters, {len(beats)} beats, {len(subs)} subtitles, {total_sec:.1f}s ({total_sec / 60:.2f} min)")
    print(f"[PACING]   ~{total_sub_chars / max(1.0, total_sec):.2f} subtitle chars/sec")

    # Chapter checks
    for i, c in enumerate(chapters):
        if c["endFrame"] <= c["startFrame"]:
            errors.append(f"Chapter {c['id']} has non-positive duration")
        if i > 0 and c["startFrame"] < chapters[i - 1]["endFrame"] - 1:
            errors.append(f"Chapter overlap: {chapters[i - 1]['id']} -> {c['id']}")

    # Beat checks
    for i, b in enumerate(beats):
        dur = b["endSec"] - b["startSec"]
        if dur < 1.5:
            errors.append(f"Suspiciously short beat {b['id']}: {dur:.2f}s (possible alignment drift)")
        if i > 0 and b["startFrame"] < beats[i - 1]["endFrame"] - 1:
            errors.append(f"Beat overlap: {beats[i - 1]['id']} ({beats[i - 1]['endFrame']}) -> {b['id']} ({b['startFrame']})")
        if i > 0 and b["startFrame"] > beats[i - 1]["endFrame"] + 2:
            errors.append(f"Beat gap: {beats[i - 1]['id']} ({beats[i - 1]['endFrame']}) -> {b['id']} ({b['startFrame']})")

    # Subtitle checks
    for i, s in enumerate(subs):
        dur = s["endSec"] - s["startSec"]
        if dur < 0.35:
            errors.append(f"Flash subtitle {s['id']} ({dur:.2f}s): {s['text']!r}")
        if i > 0 and s["startFrame"] < subs[i - 1]["endFrame"]:
            errors.append(f"Subtitle overlap: {subs[i - 1]['id']} ({subs[i - 1]['endFrame']}) -> {s['id']} ({s['startFrame']})")

    # Cross-check articleBlockId
    if article_path:
        valid_ids = extract_article_ids(article_path.read_text(encoding="utf-8"))
        missing = sorted({b["articleBlockId"] for b in beats if b["articleBlockId"] not in valid_ids})
        if missing:
            errors.append(f"Beats reference missing articleBlockIds: {missing}")
        else:
            print(f"[ARTICLE]  All {len(beats)} beat articleBlockIds verified against {len(valid_ids)} blocks")

    return errors


def audit_mp4(mp4_path: Path, target_lufs: float, max_tp: float) -> list[str]:
    errors: list[str] = []
    if not mp4_path.exists():
        return [f"MP4 file not found: {mp4_path}"]

    probe = subprocess.run([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(mp4_path),
    ], capture_output=True, text=True, check=True)
    info = json.loads(probe.stdout)
    v_streams = [s for s in info["streams"] if s["codec_type"] == "video"]
    a_streams = [s for s in info["streams"] if s["codec_type"] == "audio"]
    if not v_streams or not a_streams:
        errors.append(f"Missing video or audio stream (video={len(v_streams)}, audio={len(a_streams)})")
    else:
        v, a = v_streams[0], a_streams[0]
        dur = float(info["format"]["duration"])
        mb = int(info["format"]["size"]) / (1024 * 1024)
        print(f"[MP4]      {v['width']}x{v['height']} {v['r_frame_rate']}fps ({v['codec_name']}) + {a['codec_name']} {a['sample_rate']}Hz {a['channels']}ch | {dur:.1f}s | {mb:.1f} MB")

    ln = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", str(mp4_path),
        "-af", f"loudnorm=I={target_lufs}:TP={max_tp}:LRA=11:print_format=json",
        "-f", "null", "-",
    ], capture_output=True, text=True)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", ln.stderr, re.S)
    if not m:
        errors.append("Failed to parse ffmpeg loudnorm JSON output")
        return errors

    stats = json.loads(m.group(0))
    lufs = float(stats["input_i"])
    tp = float(stats["input_tp"])
    lra = float(stats["input_lra"])
    print(f"[AUDIO]    Integrated={lufs:.2f} LUFS (target {target_lufs:.1f} +/- 1.0) | TruePeak={tp:.2f} dBTP (limit <= {max_tp:.1f}) | LRA={lra:.2f} LU")

    if abs(lufs - target_lufs) > 1.0:
        errors.append(f"Integrated loudness {lufs:.2f} LUFS outside [{target_lufs - 1.0:.1f}, {target_lufs + 1.0:.1f}] LUFS")
    if tp > max_tp:
        errors.append(f"True Peak {tp:.2f} dBTP exceeds ceiling {max_tp:.1f} dBTP")

    return errors


def main() -> None:
    p = argparse.ArgumentParser(description="Audit explainer video timeline, articleBlockIds, and final MP4 loudness")
    p.add_argument("--timeline", required=True, type=Path, help="Path to timelineData.ts")
    p.add_argument("--article", type=Path, default=None, help="Path to articleData.ts")
    p.add_argument("--mp4", type=Path, default=None, help="Optional rendered MP4 to verify streams & loudness")
    p.add_argument("--target-lufs", type=float, default=-14.0)
    p.add_argument("--max-tp", type=float, default=-1.0)
    args = p.parse_args()

    errors = audit_timeline(args.timeline, args.article)
    if args.mp4:
        errors.extend(audit_mp4(args.mp4, args.target_lufs, args.max_tp))

    if errors:
        print("\nAUDIT FAILED:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(1)

    print("\nOK: all checks passed.")


if __name__ == "__main__":
    main()
