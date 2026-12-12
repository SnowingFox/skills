#!/usr/bin/env python3
"""
Continuous ElevenLabs v4 Narration + Verbatim Character-Exact Timeline Builder.

Takes a structured JSON script (chapters -> beats -> utterances), synthesizes continuous
chapter-level audio blocks via ElevenLabs `eleven_v4` `with-timestamps` with `--previous-text`
cross-chapter tone stitching, MD5 disk caching, and automatic 429/5xx retry backoff.

Supports BOTH:
  - Local authenticated `elevenlabs` CLI (macOS Keychain / Linux keyring)
  - Direct HTTPS REST API via `ELEVENLABS_API_KEY` (`xi-api-key`) or `ELEVENLABS_OAUTH_TOKEN`
    (`Authorization: Bearer ...`) — zero CLI installation required on headless Linux Cloud VMs!

Subtitle sync modes:
  - Default (`--verbatim-subtitles`): splits the ACTUAL spoken `alignment["characters"]`
    along natural Chinese/English punctuation into crisp single-line captions (10-20 CJK width)
    locked to exact millisecond ElevenLabs timestamps — 100% word-for-word lip-sync!
  - Optional (`--use-script-chunks`): aligns custom `utterances[].chunks` strictly within each
    utterance's exact character slice via `difflib.SequenceMatcher`.

Audio mastering:
  - Default: vocal EQ + 2-pass linear `loudnorm` (-14.1 LUFS) + matched sidechain-ducked BGM
  - `--no-bgm`: masters pure voiceover directly to -14.0 LUFS / -1.4 dBTP (no BGM generated)

Requirements: Python 3.10+ (stdlib only), `ffmpeg` and `ffprobe` on PATH.
"""

from __future__ import annotations

import argparse
import base64
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HARD_BREAK = set("。？！；\n")
SOFT_BREAK = set("，：、")
GOOD_AFTER = set(" ，、：时后里中上下的了着过")
GOOD_BEFORE = set("把被给让却就才还而并会能在从用向和与又都全再")


def run(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print("CMD FAILED:", " ".join(cmd[:8]), file=sys.stderr)
        print(res.stderr[-1200:], file=sys.stderr)
        raise RuntimeError(f"Command failed: {cmd[0]}")
    return res.stdout


def probe_duration(path: Path) -> float:
    out = run([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path),
    ])
    return float(out.strip())


def clean_match(s: str) -> str:
    """Keep CJK characters, ASCII letters, and digits for alignment matching."""
    return "".join(re.findall(r"[a-zA-Z0-9\u4e00-\u9fff]", s)).lower()


def prep_tts_text(s: str) -> str:
    """Normalize punctuation for natural prosody in ElevenLabs."""
    return s.replace("——", "，").replace("「", "").replace("」", "").strip()


def visual_len(s: str) -> float:
    """Estimate single-line display width in CJK-equivalent characters."""
    w = 0.0
    for ch in s:
        if "\u4e00" <= ch <= "\u9fff" or ch in "，。？！；：、（）《》“”":
            w += 1.0
        elif ch == " ":
            w += 0.35
        else:
            w += 0.56
    return w


def clean_caption_display(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s.rstrip("，。；：、").strip()


def concat_file_line(path: Path) -> str:
    """Render one ffmpeg concat-demuxer `file` line with the path safely single-quoted.

    ffmpeg ends a quoted run at the first `'`, so a literal apostrophe in a path (e.g. a
    project under `/home/o'brien/`) must close the quote, emit an escaped quote, and reopen
    it. Backslashes are copied verbatim inside quotes, so they are left alone.
    """
    return "file '" + str(path).replace("'", "'\\''") + "'"


def make_silence(path: Path, dur_sec: float) -> None:
    run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
        "-t", f"{dur_sec:.4f}",
        "-c:a", "pcm_s16le", str(path),
    ])


def make_page_turn_sfx(path: Path) -> None:
    """Synthesize a crisp, subtle editorial paper page-turn whoosh (~0.42s, 48kHz stereo)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.45:d=0.42:r=48000",
        "-af", (
            "bandpass=f=1850:width_type=q:w=1.1,"
            "highpass=f=450,lowpass=f=5200,"
            "afade=t=in:st=0:d=0.07:curve=qsin,"
            "afade=t=out:st=0.14:d=0.28:curve=exp,"
            "volume=-7dB,pan=stereo|c0=c0|c1=c0"
        ),
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(path),
    ])


def _call_elevenlabs_api(
    *,
    voice_id: str,
    model_id: str,
    language_code: str,
    output_format: str,
    speed: float,
    stability: float,
    similarity: float,
    text: str,
    prev_text: str | None,
) -> dict:
    """Call ElevenLabs TTS with timestamps via direct REST (when env token present) or local CLI, with 429 backoff."""
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    bearer = os.environ.get("ELEVENLABS_OAUTH_TOKEN", "").strip()

    for attempt in range(7):
        try:
            if api_key or bearer:
                qs = urllib.parse.urlencode({"output_format": output_format})
                url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps?{qs}"
                payload: dict = {
                    "text": text,
                    "model_id": model_id,
                    "language_code": language_code,
                    "voice_settings": {
                        "stability": stability,
                        "similarity_boost": similarity,
                        "speed": speed,
                    },
                }
                if prev_text:
                    payload["previous_text"] = prev_text[-220:]
                headers = {"Content-Type": "application/json"}
                if api_key:
                    headers["xi-api-key"] = api_key
                else:
                    headers["Authorization"] = f"Bearer {bearer}"
                req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=180) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            else:
                cmd = [
                    "elevenlabs", "text-to-speech", "convert_with_timestamps",
                    "--voice-id", voice_id,
                    "--model-id", model_id,
                    "--language-code", language_code,
                    "--output-format", output_format,
                    "--voice-settings.speed", str(speed),
                    "--voice-settings.stability", str(stability),
                    "--voice-settings.similarity-boost", str(similarity),
                    "--text", text,
                ]
                if prev_text:
                    cmd += ["--previous-text", prev_text[-220:]]
                res = subprocess.run(cmd, capture_output=True, text=True)
                if res.returncode == 0:
                    return json.loads(res.stdout)
                err_txt = (res.stdout + "\n" + res.stderr).lower()
                if "429" in err_txt or "concurrent" in err_txt or "502" in err_txt or "503" in err_txt:
                    raise urllib.error.HTTPError("", 429, res.stderr[-400:], {}, None)
                raise RuntimeError(f"elevenlabs CLI error: {res.stdout[-500:]} {res.stderr[-500:]}")
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 6:
                wait = min(30, 3 * (2 ** attempt))
                print(f"    [RETRY] HTTP {e.code}, waiting {wait}s (attempt {attempt + 1}/6)...", file=sys.stderr)
                time.sleep(wait)
                continue
            body = ""
            try:
                body = e.read().decode("utf-8", errors="ignore")[:500]
            except Exception:
                pass
            raise RuntimeError(f"ElevenLabs HTTP {e.code}: {body}") from e
    raise RuntimeError("Exceeded retry attempts calling ElevenLabs API")


def _part_path(path: Path) -> Path:
    """Scratch sibling for `path` that keeps the real suffix (ffmpeg infers the container from it)."""
    return path.with_name(f"{path.stem}.part{path.suffix}")


def _write_atomic(path: Path, data: bytes) -> None:
    """Write `data` to a `.part` sibling, then rename it over `path`.

    A killed process can then only ever leave a `.part` file behind, never a half-written
    artifact at the real name that a later run would mistake for a complete cache entry.
    """
    part = _part_path(path)
    try:
        with open(part, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(part, path)
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def _nonempty(path: Path) -> bool:
    try:
        return path.stat().st_size > 0
    except OSError:
        return False


def _load_cache_entry(json_path: Path, mp3_path: Path, wav_path: Path) -> dict | None:
    """Return cached metadata when the whole entry is intact, else None (a cache miss).

    An interrupted run can leave a zero-length artifact behind (e.g. ffmpeg killed midway
    through the wav encode). Trusting such an entry silently shifts every later subtitle
    cue, so a miss is cheaper than a truncated timeline.
    """
    if not (_nonempty(json_path) and _nonempty(mp3_path) and _nonempty(wav_path)):
        return None
    try:
        meta = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(meta, dict) or "alignment" not in meta:
        return None
    return meta


def synth_block(
    *,
    cache_dir: Path,
    block_id: str,
    text: str,
    prev_text: str | None,
    voice_id: str,
    model_id: str,
    language_code: str,
    output_format: str,
    speed: float,
    stability: float,
    similarity: float,
) -> tuple[Path, dict]:
    """Synthesize a continuous chapter block with content-hashed caching.

    Every cache artifact (json, mp3, wav) is written to a `.part` sibling and renamed into
    place only once complete, so a crash mid-write can never poison the next run's cache.
    """
    sig = f"{model_id}|{voice_id}|{language_code}|{speed}|{stability}|{similarity}|{text}"
    # `previous_text` conditions this block's prosody, so a different stitching context
    # must miss the cache; key it on the same 220-char tail that is actually sent.
    if prev_text:
        sig += f"|prev:{prev_text[-220:]}"
    h = hashlib.md5(sig.encode()).hexdigest()[:12]
    json_path = cache_dir / f"{block_id}_{h}.json"
    mp3_path = cache_dir / f"{block_id}_{h}.mp3"
    wav_path = cache_dir / f"{block_id}_{h}.wav"

    meta = _load_cache_entry(json_path, mp3_path, wav_path)
    if meta is None:
        print(f"  [API]   Generating {block_id} ({len(text)} chars)...")
        data = _call_elevenlabs_api(
            voice_id=voice_id,
            model_id=model_id,
            language_code=language_code,
            output_format=output_format,
            speed=speed,
            stability=stability,
            similarity=similarity,
            text=text,
            prev_text=prev_text,
        )
        if "audio_base64" not in data:
            raise RuntimeError(f"Unexpected ElevenLabs response for {block_id}: {list(data.keys())}")
        meta = {
            "alignment": data.get("alignment") or data.get("normalized_alignment") or {},
            "normalized_alignment": data.get("normalized_alignment") or {},
            "text": text,
        }
        # The json is the entry's completion marker, so it is renamed into place last.
        _write_atomic(mp3_path, base64.b64decode(data["audio_base64"]))
        _write_atomic(json_path, json.dumps(meta, ensure_ascii=False).encode("utf-8"))
    else:
        print(f"  [CACHE] Reusing {block_id} ({len(text)} chars)")

    if not _nonempty(wav_path):
        wav_part = _part_path(wav_path)
        try:
            run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(mp3_path),
                "-af", "areverse,silenceremove=start_periods=1:start_silence=0.06:start_threshold=-50dB,areverse",
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                str(wav_part),
            ])
            os.replace(wav_part, wav_path)
        except BaseException:
            wav_part.unlink(missing_ok=True)
            raise

    return wav_path, meta


def map_utterance_slices(
    full_text: str,
    utt_offsets: list[tuple[dict, dict, int, int]],
    al_chars: list[str],
) -> list[tuple[int, int]]:
    """Map each utterance's [c0, c1) in full_text onto [a0, a1) in ElevenLabs alignment."""
    al_str = "".join(al_chars)
    if al_str == full_text:
        return [(c0, c1) for _, _, c0, c1 in utt_offsets]

    sm = difflib.SequenceMatcher(None, full_text, al_str, autojunk=False)
    blocks = sm.get_matching_blocks()[:-1]

    def map_idx(pos: int) -> int:
        if pos <= 0:
            return 0
        if pos >= len(full_text):
            return len(al_str)
        for a, b, size in blocks:
            if a <= pos <= a + size:
                return b + (pos - a)
        pa, pb, na, nb = 0, 0, len(full_text), len(al_str)
        for a, b, size in blocks:
            if a + size <= pos:
                pa, pb = a + size, b + size
            elif a >= pos:
                na, nb = a, b
                break
        frac = (pos - pa) / max(1, na - pa)
        return int(round(pb + frac * (nb - pb)))

    mapped = []
    for _, _, c0, c1 in utt_offsets:
        a0 = max(0, min(len(al_str) - 1, map_idx(c0)))
        a1 = max(a0 + 1, min(len(al_str), map_idx(c1)))
        mapped.append((a0, a1))
    return mapped


def split_utterance_verbatim(
    chars: list[str],
    starts: list[float],
    ends: list[float],
    c0: int,
    c1: int,
    wav_dur: float,
    max_width: float = 19.5,
    min_width: float = 6.5,
) -> list[tuple[str, float, float]]:
    """
    Split an exact ElevenLabs utterance slice [c0, c1) into verbatim single-line captions
    locked to millisecond character timestamps. Zero dropped words, zero flash cues, zero drift!
    """
    clauses: list[tuple[int, int, str]] = []
    seg_start = c0
    for i in range(c0, c1):
        ch = chars[i]
        if ch in HARD_BREAK or ch in SOFT_BREAK:
            if i >= seg_start:
                clauses.append((seg_start, i + 1, "hard" if ch in HARD_BREAK else "soft"))
            seg_start = i + 1
    if seg_start < c1:
        clauses.append((seg_start, c1, "hard"))

    clauses = [(a, b, k) for a, b, k in clauses if clean_caption_display("".join(chars[a:b]))]
    if not clauses:
        return []

    # Merge tiny leading connectors ("第一，", "第二，", "首先，") forward so they never flash for 0.3s
    fwd_merged: list[tuple[int, int, str]] = []
    i = 0
    while i < len(clauses):
        a, b, k = clauses[i]
        txt = clean_caption_display("".join(chars[a:b]))
        if k != "hard" and visual_len(txt) <= 4.5 and i + 1 < len(clauses):
            _, nb, nk = clauses[i + 1]
            fwd_merged.append((a, nb, nk))
            i += 2
            continue
        fwd_merged.append((a, b, k))
        i += 1

    # Merge short adjacent clauses when combined width stays single-line
    merged: list[tuple[int, int, str]] = []
    for a, b, k in fwd_merged:
        txt = clean_caption_display("".join(chars[a:b]))
        if merged:
            pa, pb, pk = merged[-1]
            prev_txt = clean_caption_display("".join(chars[pa:pb]))
            comb_txt = clean_caption_display("".join(chars[pa:b]))
            if pk != "hard" and (visual_len(prev_txt) < min_width or visual_len(txt) < min_width) and visual_len(comb_txt) <= max_width:
                merged[-1] = (pa, b, k)
                continue
        merged.append((a, b, k))

    # Sub-split clauses longer than max_width on natural CJK/ASCII word boundaries
    final_slices: list[tuple[int, int]] = []
    for a, b, _ in merged:
        txt = clean_caption_display("".join(chars[a:b]))
        if visual_len(txt) <= max_width + 1.5:
            final_slices.append((a, b))
            continue

        sub_a = a
        while sub_a < b:
            rem = clean_caption_display("".join(chars[sub_a:b]))
            if visual_len(rem) <= max_width + 1.5:
                final_slices.append((sub_a, b))
                break
            target_w = min(max_width - 1.5, visual_len(rem) / 2.0 + 0.5)
            acc = 0.0
            best_score = -1e9
            best_cut = None
            for idx_c in range(sub_a, b - 1):
                ch = chars[idx_c]
                nxt = chars[idx_c + 1]
                acc += visual_len(ch)
                if ch.isascii() and ch.isalnum() and nxt.isascii() and nxt.isalnum():
                    continue
                if max(5.0, target_w - 5.0) <= acc <= max_width + 0.5:
                    score = -abs(acc - target_w)
                    if ch in GOOD_AFTER:
                        score += 3.5
                    if nxt in GOOD_BEFORE:
                        score += 3.0
                    if score > best_score:
                        best_score = score
                        best_cut = idx_c + 1
            if best_cut is None or best_cut <= sub_a:
                acc = 0.0
                best_cut = b
                for idx_c in range(sub_a, b - 1):
                    acc += visual_len(chars[idx_c])
                    if acc >= target_w:
                        best_cut = idx_c + 1
                        break
            final_slices.append((sub_a, best_cut))
            sub_a = best_cut

    out: list[tuple[str, float, float]] = []
    for a, b in final_slices:
        disp = clean_caption_display("".join(chars[a:b]))
        if not disp:
            continue
        sp_idxs = [i for i in range(a, b) if chars[i].strip() and chars[i] not in "，。？！；：、（）《》“”「」—-"]
        if not sp_idxs:
            sp_idxs = [i for i in range(a, b) if chars[i].strip()]
        if not sp_idxs:
            continue
        ts = min(float(starts[sp_idxs[0]]), wav_dur)
        te = min(float(ends[sp_idxs[-1]]), wav_dur)
        te = max(te, min(ts + 0.35, wav_dur))
        out.append((disp, ts, te))

    return out


def align_utterance_chunks(
    chunks: list[str],
    u_chars: list[str],
    u_starts: list[float],
    u_ends: list[float],
    wav_dur: float,
) -> list[tuple[float, float]]:
    """Fallback alignment when --use-script-chunks is explicitly passed."""
    clean_tl: list[tuple[str, float, float]] = []
    for ch, s, e in zip(u_chars, u_starts, u_ends):
        c = clean_match(ch)
        if c:
            clean_tl.append((c, min(float(s), wav_dur), min(float(e), wav_dur)))

    if not clean_tl:
        s0 = min(float(u_starts[0]), wav_dur) if u_starts else 0.0
        e0 = min(float(u_ends[-1]), wav_dur) if u_ends else s0 + 0.5
        return [(s0, max(s0 + 0.25, e0)) for _ in chunks]

    u_start = clean_tl[0][1]
    u_end = max(u_start + 0.25, clean_tl[-1][2])
    if len(chunks) == 1:
        return [(u_start, u_end)]

    n = len(clean_tl)
    utt_clean = "".join(c for c, _, _ in clean_tl)
    chunk_cleans = [clean_match(c) for c in chunks]
    joined_chunks = "".join(chunk_cleans)
    sm = difflib.SequenceMatcher(None, joined_chunks, utt_clean, autojunk=False)
    blocks = sm.get_matching_blocks()[:-1]

    def map_pos(j_pos: int) -> float:
        if j_pos <= 0:
            return 0.0
        if j_pos >= len(joined_chunks):
            return float(n)
        for a, b, size in blocks:
            if a <= j_pos <= a + size:
                return float(b + (j_pos - a))
        pa, pb, na, nb = 0, 0, len(joined_chunks), n
        for a, b, size in blocks:
            if a + size <= j_pos:
                pa, pb = a + size, b + size
            elif a >= j_pos:
                na, nb = a, b
                break
        frac = (j_pos - pa) / max(1, na - pa)
        return pb + frac * (nb - pb)

    boundaries = [0]
    acc = 0
    for ci, cc in enumerate(chunk_cleans[:-1]):
        acc += len(cc)
        mapped = int(round(map_pos(acc)))
        remaining = len(chunk_cleans) - 1 - ci
        mapped = max(boundaries[-1] + 1, min(n - remaining, mapped))
        boundaries.append(mapped)
    boundaries.append(n)

    spans: list[tuple[float, float]] = []
    for ci in range(len(chunks)):
        i0 = boundaries[ci]
        i1 = max(i0, boundaries[ci + 1] - 1)
        cs = clean_tl[i0][1]
        ce = clean_tl[i1][2]
        if spans and cs < spans[-1][1]:
            cs = spans[-1][1]
        if ce < cs + 0.25:
            ce = min(u_end, cs + 0.25)
        spans.append((cs, ce))
    if spans:
        spans[-1] = (spans[-1][0], max(spans[-1][1], u_end))
    return spans


def _int_at_least(lo: int):
    """An argparse type: an int >= lo (a zero/negative --fps would divide the timeline into nonsense)."""
    def parse(text: str) -> int:
        v = int(text)
        if v < lo:
            raise argparse.ArgumentTypeError(f"must be {lo} or more")
        return v
    return parse


def _float_in_range(lo: float, hi: float):
    """An argparse type: a float within [lo, hi] inclusive (rejects NaN/inf because they fail the comparison)."""
    def parse(text: str) -> float:
        v = float(text)
        if not (lo <= v <= hi):
            raise argparse.ArgumentTypeError(f"must be between {lo} and {hi}")
        return v
    return parse


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Build ElevenLabs v4 continuous narration & verbatim Remotion timelineData.ts")
    p.add_argument("--script", required=True, type=Path, help="Path to script.json")
    p.add_argument("--out-audio-dir", required=True, type=Path, help="Output folder for voice (and optional BGM) WAVs")
    p.add_argument("--out-ts", required=True, type=Path, help="Output path for timelineData.ts")
    p.add_argument("--cache-dir", default=Path(".cache/elevenlabs_narration"), type=Path)
    p.add_argument("--out-sfx", type=Path, default=None, help="Optional path to generate sfx-page-turn.wav if missing")
    p.add_argument("--voice-id", default="hkfHEbBvdQFNX4uWHqRF", help="ElevenLabs voice ID (default: Stacy)")
    p.add_argument("--model-id", default="eleven_v4", help="ElevenLabs model ID (default: eleven_v4)")
    p.add_argument("--language-code", default="zh", help="ISO language code (zh, en, ja, ...)")
    p.add_argument("--output-format", default="mp3_44100_128", help="ElevenLabs output format (e.g. mp3_44100_128 or mp3_44100_192)")
    p.add_argument("--speed", type=_float_in_range(0.5, 2.0), default=1.05, help="ElevenLabs speed (0.5-2.0, default 1.05)")
    p.add_argument("--stability", type=_float_in_range(0.0, 1.0), default=0.45, help="ElevenLabs stability (0.0-1.0, default 0.45)")
    p.add_argument("--similarity", type=_float_in_range(0.0, 1.0), default=0.78, help="ElevenLabs similarity boost (0.0-1.0, default 0.78)")
    p.add_argument("--fps", type=_int_at_least(1), default=None, help="Override FPS from script.json (integer >= 1, default 30)")
    p.add_argument("--voice-filename", default="explainer-voice.wav")
    p.add_argument("--bgm-filename", default="explainer-bgm-ducked.wav")
    p.add_argument("--no-bgm", action="store_true", help="Master pure voiceover to -14.0 LUFS / -1.4 dBTP without BGM")
    p.add_argument("--use-script-chunks", action="store_true", help="Align script.json chunks instead of verbatim spoken alignment")
    p.add_argument("--timeline-only", action="store_true", help="Skip audio DSP; rebuild timelineData.ts from cache")
    p.add_argument("--dry-run", action="store_true", help="Print character count & block plan without calling API")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    spec = json.loads(args.script.read_text(encoding="utf-8"))
    chapters_spec = spec["chapters"]
    fps = args.fps or int(spec.get("fps", 30))

    blocks = []
    for idx, ch in enumerate(chapters_spec):
        cold_beats = [b for b in ch["beats"] if b.get("coldOpen")]
        main_beats = [b for b in ch["beats"] if not b.get("coldOpen")]
        is_last = idx == len(chapters_spec) - 1
        if cold_beats and main_beats:
            blocks.append({"blockId": f"{ch['id']}_cold", "chapter": ch, "beats": cold_beats, "pauseAfter": 0.72})
            blocks.append({"blockId": f"{ch['id']}_split", "chapter": ch, "beats": main_beats, "pauseAfter": 1.35 if is_last else 0.90})
        else:
            blocks.append({"blockId": ch["id"], "chapter": ch, "beats": ch["beats"], "pauseAfter": 1.35 if is_last else 0.90})

    total_chars = 0
    for blk in blocks:
        parts: list[str] = []
        utt_offsets: list[tuple[dict, dict, int, int]] = []
        pos = 0
        for bi, b in enumerate(blk["beats"]):
            if bi > 0:
                parts.append("\n\n")
                pos += 2
            for ui, u in enumerate(b["utterances"]):
                if ui > 0:
                    parts.append(" ")
                    pos += 1
                u_str = prep_tts_text(u["text"])
                parts.append(u_str)
                utt_offsets.append((b, u, pos, pos + len(u_str)))
                pos += len(u_str)
        blk["fullText"] = "".join(parts)
        blk["uttOffsets"] = utt_offsets
        total_chars += len(blk["fullText"])

    mode = "custom-chunks" if args.use_script_chunks else "verbatim-exact"
    print(f"Narration Plan: {len(blocks)} continuous blocks, {total_chars} chars | subtitles={mode} | bgm={'off' if args.no_bgm else 'ducked'}")
    print(f"Model: {args.model_id} | Voice: {args.voice_id} | Lang: {args.language_code} | Speed: {args.speed}")
    for blk in blocks:
        print(f"  - {blk['blockId']:12s}: {len(blk['fullText']):4d} chars ({len(blk['beats'])} beats)")

    if args.dry_run:
        print("\n[DRY RUN] No API calls executed.")
        return

    args.cache_dir.mkdir(parents=True, exist_ok=True)
    args.out_audio_dir.mkdir(parents=True, exist_ok=True)
    args.out_ts.parent.mkdir(parents=True, exist_ok=True)

    if args.out_sfx and not args.out_sfx.exists():
        make_page_turn_sfx(args.out_sfx)
        print(f"  [SFX]   Generated {args.out_sfx}")

    prev_text: str | None = None
    for blk in blocks:
        wav_path, meta = synth_block(
            cache_dir=args.cache_dir,
            block_id=blk["blockId"],
            text=blk["fullText"],
            prev_text=prev_text,
            voice_id=args.voice_id,
            model_id=args.model_id,
            language_code=args.language_code,
            output_format=args.output_format,
            speed=args.speed,
            stability=args.stability,
            similarity=args.similarity,
        )
        blk["wavPath"] = wav_path
        blk["meta"] = meta
        prev_text = blk["fullText"]

    concat_parts: list[Path] = []
    sil_cache: dict[str, Path] = {}
    cursor = 0.0

    def add_silence(sec: float) -> None:
        nonlocal cursor
        key = f"{sec:.3f}"
        if key not in sil_cache:
            p = args.cache_dir / f"sil_{key}.wav"
            if not p.exists():
                make_silence(p, sec)
            sil_cache[key] = p
        concat_parts.append(sil_cache[key])
        cursor += probe_duration(sil_cache[key])

    add_silence(0.45)

    beats_out = []
    subtitles_out = []
    chapter_spans: dict[str, list[float]] = {}
    cold_open_end_sec = 0.0
    sub_counter = 0

    for blk in blocks:
        ch = blk["chapter"]
        wav_path = blk["wavPath"]
        wav_dur = probe_duration(wav_path)
        blk_start = cursor

        if ch["id"] not in chapter_spans:
            chapter_spans[ch["id"]] = [blk_start, blk_start]

        al = blk["meta"]["alignment"]
        al_chars = al["characters"]
        al_starts = al["character_start_times_seconds"]
        al_ends = al["character_end_times_seconds"]
        slices = map_utterance_slices(blk["fullText"], blk["uttOffsets"], al_chars)

        flat_items: list[tuple[dict, str, float, float]] = []
        for (b, u, _, _), (a0, a1) in zip(blk["uttOffsets"], slices):
            if args.use_script_chunks and u.get("chunks"):
                chunks = u["chunks"]
                u_spans = align_utterance_chunks(chunks, al_chars[a0:a1], al_starts[a0:a1], al_ends[a0:a1], wav_dur)
                for c_txt, (cs, ce) in zip(chunks, u_spans):
                    flat_items.append((b, c_txt, cs, ce))
            else:
                cues = split_utterance_verbatim(al_chars, al_starts, al_ends, a0, a1, wav_dur)
                for disp, cs, ce in cues:
                    flat_items.append((b, disp, cs, ce))

        beat_chunks_map: dict[str, list[tuple[float, float]]] = {b["id"]: [] for b in blk["beats"]}
        for idx, (b, c_txt, cs, ce) in enumerate(flat_items):
            if idx + 1 < len(flat_items) and flat_items[idx + 1][0]["id"] == b["id"]:
                next_cs = flat_items[idx + 1][2]
                if 0 < next_cs - ce < 0.22:
                    ce = max(ce, next_cs - 0.02)

            s_abs = blk_start + cs
            e_abs = blk_start + ce
            if subtitles_out and round(s_abs * fps) < subtitles_out[-1]["endFrame"]:
                s_abs = subtitles_out[-1]["endFrame"] / fps
                e_abs = max(e_abs, s_abs + 0.30)

            beat_chunks_map[b["id"]].append((s_abs, e_abs))
            sub_counter += 1
            subtitles_out.append({
                "id": f"sub-{sub_counter:03d}",
                "chapterId": ch["id"],
                "beatId": b["id"],
                "text": c_txt,
                "startSec": round(s_abs, 4),
                "endSec": round(e_abs, 4),
                "startFrame": round(s_abs * fps),
                "endFrame": round(e_abs * fps),
            })

        concat_parts.append(wav_path)
        cursor += wav_dur
        add_silence(blk["pauseAfter"])
        blk_end = cursor

        for bi, b in enumerate(blk["beats"]):
            spans = beat_chunks_map[b["id"]]
            b_start = blk_start if bi == 0 else spans[0][0]
            if bi + 1 < len(blk["beats"]):
                next_spans = beat_chunks_map[blk["beats"][bi + 1]["id"]]
                b_end = next_spans[0][0]
            else:
                b_end = blk_end

            beats_out.append({
                "id": b["id"],
                "chapterId": ch["id"],
                "articleBlockId": b["articleBlockId"],
                "coldOpen": bool(b.get("coldOpen", False)),
                "startSec": round(b_start, 4),
                "endSec": round(b_end, 4),
                "startFrame": round(b_start * fps),
                "endFrame": round(b_end * fps),
            })
            if b.get("coldOpen", False):
                cold_open_end_sec = b_end

        chapter_spans[ch["id"]][1] = blk_end

    chapters_out = []
    for idx, ch in enumerate(chapters_spec):
        cs, ce = chapter_spans[ch["id"]]
        if idx == 0:
            cs = 0.0
        chapters_out.append({
            "id": ch["id"],
            "index": idx,
            "title": ch["title"],
            "enTitle": ch.get("enTitle", ch["title"]),
            "startSec": round(cs, 4),
            "endSec": round(ce, 4),
            "startFrame": round(cs * fps),
            "endFrame": round(ce * fps),
        })

    raw_voice = args.cache_dir / "voice_raw.wav"
    voice_out = args.out_audio_dir / args.voice_filename
    bgm_ducked = args.out_audio_dir / args.bgm_filename
    skip_dsp = args.timeline_only and raw_voice.exists() and voice_out.exists() and (args.no_bgm or bgm_ducked.exists())

    if not skip_dsp:
        concat_txt = args.cache_dir / "concat.txt"
        concat_txt.write_text("\n".join(concat_file_line(p.resolve()) for p in concat_parts), encoding="utf-8")
        run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-c:a", "pcm_s16le", str(raw_voice),
        ])

    total_dur = probe_duration(raw_voice)
    total_frames = int(round(total_dur * fps))
    chapters_out[-1]["endSec"] = round(total_dur, 4)
    chapters_out[-1]["endFrame"] = total_frames
    beats_out[-1]["endSec"] = round(total_dur, 4)
    beats_out[-1]["endFrame"] = total_frames

    mix_stats: dict = {}
    if not skip_dsp:
        target_i = -14.0 if args.no_bgm else -14.1
        target_tp = -1.4 if args.no_bgm else -1.6
        eq_chain = "highpass=f=80,equalizer=f=220:t=q:w=1.2:g=0.8,equalizer=f=4500:t=q:w=1.6:g=0.7"
        m1 = subprocess.run([
            "ffmpeg", "-hide_banner", "-i", str(raw_voice),
            "-af", f"{eq_chain},loudnorm=I={target_i}:TP={target_tp}:LRA=8:print_format=json",
            "-f", "null", "-",
        ], capture_output=True, text=True)
        m1_json = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", m1.stderr, re.S)
        if m1.returncode != 0 or not m1_json:
            print(m1.stderr[-1200:], file=sys.stderr)
            raise RuntimeError("ffmpeg loudnorm measurement pass failed")
        stats = json.loads(m1_json.group(0))
        run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(raw_voice),
            "-af", (
                f"{eq_chain},"
                f"loudnorm=I={target_i}:TP={target_tp}:LRA=8:linear=true"
                f":measured_I={stats['input_i']}:measured_LRA={stats['input_lra']}"
                f":measured_TP={stats['input_tp']}:measured_thresh={stats['input_thresh']}"
                f":offset={stats['target_offset']}"
            ),
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(voice_out),
        ])

        if not args.no_bgm:
            bgm_raw = args.cache_dir / "bgm_raw.wav"
            fade_out = max(0.0, total_dur - 4.0)
            run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi",
                "-i", (
                    f"aevalsrc="
                    f"0.16*sin(2*PI*130.81*t)*0.5*(1+0.12*sin(2*PI*0.09*t))"
                    f"+0.12*sin(2*PI*196.00*t)*0.5*(1+0.15*sin(2*PI*0.07*t+1))"
                    f"+0.10*sin(2*PI*246.94*t)*0.5*(1+0.18*sin(2*PI*0.05*t+2))"
                    f"+0.08*sin(2*PI*293.66*t)*0.5*(1+0.15*sin(2*PI*0.06*t+3))"
                    f"+0.06*sin(2*PI*329.63*t)*0.5*(1+0.20*sin(2*PI*0.04*t+4))"
                    f":s=48000:d={total_dur:.3f}"
                ),
                "-af", f"lowpass=f=680,highpass=f=90,volume=-21dB,afade=t=in:st=0:d=2.5,afade=t=out:st={fade_out:.2f}:d=3.8,pan=stereo|c0=c0|c1=c0",
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                str(bgm_raw),
            ])
            run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(bgm_raw), "-i", str(voice_out),
                "-filter_complex",
                "[0:a][1:a]sidechaincompress=threshold=0.018:ratio=5.5:attack=45:release=550:makeup=1[ducked]",
                "-map", "[ducked]",
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                str(bgm_ducked),
            ])
            mix_check = subprocess.run([
                "ffmpeg", "-hide_banner",
                "-i", str(voice_out), "-i", str(bgm_ducked),
                "-filter_complex", "[0:a]volume=1.0[v];[1:a]volume=0.80[b];[v][b]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-14:TP=-1:LRA=11:print_format=json",
                "-f", "null", "-",
            ], capture_output=True, text=True)
            m_mix = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", mix_check.stderr, re.S)
            mix_stats = json.loads(m_mix.group(0)) if m_mix else {}

    cold_open_end_frame = int(round(cold_open_end_sec * fps))
    ts_code = f"""// Auto-generated by build_elevenlabs_narration.py — ElevenLabs verbatim character-exact timeline
export type ChapterMeta = {{
  readonly id: string;
  readonly index: number;
  readonly title: string;
  readonly enTitle: string;
  readonly startSec: number;
  readonly endSec: number;
  readonly startFrame: number;
  readonly endFrame: number;
}};

export type BeatMeta = {{
  readonly id: string;
  readonly chapterId: string;
  readonly articleBlockId: string;
  readonly coldOpen: boolean;
  readonly startSec: number;
  readonly endSec: number;
  readonly startFrame: number;
  readonly endFrame: number;
}};

export type SubtitleCue = {{
  readonly id: string;
  readonly chapterId: string;
  readonly beatId: string;
  readonly text: string;
  readonly startSec: number;
  readonly endSec: number;
  readonly startFrame: number;
  readonly endFrame: number;
}};

export const TIMELINE_FPS = {fps};
export const TIMELINE_DURATION_SEC = {round(total_dur, 3)};
export const TIMELINE_TOTAL_FRAMES = {total_frames};
export const COLD_OPEN_END_FRAME = {cold_open_end_frame};

export const CHAPTERS: readonly ChapterMeta[] = {json.dumps(chapters_out, ensure_ascii=False, indent=2)};

export const BEATS: readonly BeatMeta[] = {json.dumps(beats_out, ensure_ascii=False, indent=2)};

export const SUBTITLES: readonly SubtitleCue[] = {json.dumps(subtitles_out, ensure_ascii=False, indent=2)};
"""
    args.out_ts.write_text(ts_code, encoding="utf-8")

    print("\n=== NARRATION & TIMELINE SUMMARY ===")
    print(f"Total duration : {total_dur:.2f}s ({total_dur / 60:.2f} min) | {total_frames} frames @ {fps}fps")
    print(f"Cold Open ends : {cold_open_end_sec:.2f}s (frame {cold_open_end_frame})")
    print(f"Speaking pace  : {total_chars / max(1.0, total_dur):.2f} chars/sec | {len(subtitles_out)} subtitle cues ({mode})")
    if mix_stats:
        print(f"Mixed Loudness : I={mix_stats.get('input_i')} LUFS, TP={mix_stats.get('input_tp')} dBTP")
    for c in chapters_out:
        print(f"  {c['index'] + 1:02d}. {c['title']:10s} {c['startSec']:6.1f}s - {c['endSec']:6.1f}s ({c['endSec'] - c['startSec']:5.1f}s)")


if __name__ == "__main__":
    main()
