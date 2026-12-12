"""Tests for build_elevenlabs_narration.py pure helpers (no API, no ffmpeg: subprocess is faked).

Run: python3 test_build_narration.py
"""
import base64
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_elevenlabs_narration as m  # noqa: E402


class P:
    def __init__(self, stdout="", stderr="", code=0):
        self.stdout, self.stderr, self.returncode = stdout, stderr, code


# --- small pure text helpers ------------------------------------------------

def test_clean_match_keeps_alnum_and_cjk_only():
    assert m.clean_match("Hello，世界 123!") == "hello世界123"
    assert m.clean_match("——「」") == ""


def test_prep_tts_text_normalizes_punctuation():
    assert m.prep_tts_text("「你好」——世界  ") == "你好，世界"
    assert m.prep_tts_text("  plain  ") == "plain"


def test_visual_len_weights_cjk_space_and_ascii():
    assert abs(m.visual_len("中") - 1.0) < 1e-9
    assert abs(m.visual_len(" ") - 0.35) < 1e-9
    assert abs(m.visual_len("a") - 0.56) < 1e-9
    assert abs(m.visual_len("中 a") - 1.91) < 1e-9


def test_clean_caption_display_trims_spaces_and_trailing_punctuation():
    assert m.clean_caption_display("  你好，。  ") == "你好"
    assert m.clean_caption_display(" word  two ") == "word two"


# --- utterance slice mapping ------------------------------------------------

def test_map_utterance_slices_identity_when_alignment_matches():
    full = "你好世界"
    offsets = [({}, {}, 0, 2), ({}, {}, 2, 4)]
    assert m.map_utterance_slices(full, offsets, list(full)) == [(0, 2), (2, 4)]


def test_map_utterance_slices_realigns_around_spoken_insertions():
    # ElevenLabs spoke an extra "啊" that is not in the script text.
    full = "你好世界"
    offsets = [({}, {}, 0, 2), ({}, {}, 2, 4)]
    assert m.map_utterance_slices(full, offsets, list("你好啊世界")) == [(0, 2), (2, 5)]


# --- verbatim subtitle derivation -------------------------------------------

def test_split_utterance_verbatim_merges_clauses_into_one_caption():
    chars = list("你好，世界。")
    starts = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5]
    ends = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0]
    cues = m.split_utterance_verbatim(chars, starts, ends, 0, 6, wav_dur=3.0)
    assert cues == [("你好，世界", 0.0, 2.5)]


def test_split_utterance_verbatim_clamps_timestamps_to_wav_duration():
    chars = list("你好。")
    starts = [0.0, 0.5, 1.0]
    ends = [5.0, 5.0, 5.0]
    cues = m.split_utterance_verbatim(chars, starts, ends, 0, 3, wav_dur=2.0)
    assert cues == [("你好", 0.0, 2.0)]


# --- script-chunk alignment fallback ----------------------------------------

def test_align_utterance_chunks_splits_on_matching_text():
    chunks = ["你好", "世界"]
    spans = m.align_utterance_chunks(
        chunks, list("你好世界"), [0.0, 0.5, 1.0, 1.5], [0.5, 1.0, 1.5, 2.0], wav_dur=2.0
    )
    assert spans == [(0.0, 1.0), (1.0, 2.0)]


def test_align_utterance_chunks_single_chunk_uses_utterance_span():
    assert m.align_utterance_chunks(
        ["你好"], list("你好"), [0.2, 0.6], [0.6, 1.0], wav_dur=1.0
    ) == [(0.2, 1.0)]


def test_align_utterance_chunks_falls_back_when_no_matchable_chars():
    spans = m.align_utterance_chunks(["a", "b"], ["，", " "], [0.2, 0.3], [0.5, 0.6], wav_dur=1.0)
    assert spans == [(0.2, 0.6), (0.2, 0.6)]


# --- block hashing / cache --------------------------------------------------

def _sig(text, voice="test-voice", model="eleven_v4", lang="zh",
         speed=1.05, stability=0.45, similarity=0.78):
    return f"{model}|{voice}|{lang}|{speed}|{stability}|{similarity}|{text}"


def _hash(text, **kw):
    return hashlib.md5(_sig(text, **kw).encode()).hexdigest()[:12]


def test_synth_block_cache_key_is_content_hash():
    text = "你好。"
    alignment = {
        "characters": list(text),
        "character_start_times_seconds": [0.0, 0.5, 1.0],
        "character_end_times_seconds": [0.5, 1.0, 1.2],
    }
    with tempfile.TemporaryDirectory() as d:
        cache = Path(d)
        h = _hash(text)
        json_path = cache / f"ch1_{h}.json"
        wav_path = cache / f"ch1_{h}.wav"
        json_path.write_text(json.dumps({"alignment": alignment, "text": text}), encoding="utf-8")
        wav_path.write_bytes(b"RIFF")

        saved = m._call_elevenlabs_api

        def boom(**kw):
            raise AssertionError("cache hit must not call the ElevenLabs API")

        m._call_elevenlabs_api = boom
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                got_wav, meta = m.synth_block(
                    cache_dir=cache, block_id="ch1", text=text, prev_text=None,
                    voice_id="test-voice", model_id="eleven_v4", language_code="zh",
                    output_format="mp3_44100_128", speed=1.05, stability=0.45, similarity=0.78,
                )
        finally:
            m._call_elevenlabs_api = saved

        assert got_wav == wav_path
        assert meta["text"] == text
        assert json_path.name == f"ch1_{h}.json"


def test_synth_block_cache_key_changes_with_voice_settings():
    text = "你好。"
    api_calls = []

    def fake_api(**kw):
        api_calls.append(kw)
        return {"audio_base64": base64.b64encode(b"mp3-bytes").decode(), "alignment": {}}

    saved_api, saved_run = m._call_elevenlabs_api, m.run
    m._call_elevenlabs_api = fake_api
    m.run = lambda cmd: None  # pretend ffmpeg converted the mp3 to wav
    try:
        with tempfile.TemporaryDirectory() as d:
            cache = Path(d)
            common = dict(
                cache_dir=cache, block_id="ch1", text=text, prev_text=None,
                voice_id="test-voice", model_id="eleven_v4", language_code="zh",
                output_format="mp3_44100_128", stability=0.45, similarity=0.78,
            )
            with contextlib.redirect_stdout(io.StringIO()):
                wav1, _ = m.synth_block(speed=1.05, **common)
                wav2, _ = m.synth_block(speed=1.10, **common)

            h1, h2 = _hash(text, speed=1.05), _hash(text, speed=1.10)
            assert h1 != h2
            assert wav1.name == f"ch1_{h1}.wav"
            assert wav2.name == f"ch1_{h2}.wav"
            assert len(api_calls) == 2
            assert (cache / f"ch1_{h1}.json").exists()
            assert (cache / f"ch1_{h2}.json").exists()
    finally:
        m._call_elevenlabs_api, m.run = saved_api, saved_run


def test_synth_block_cache_key_includes_previous_text():
    """A block's audio is conditioned on the previous block's text, so changing it must miss."""
    text = "第二章。"
    api_calls = []

    def fake_api(**kw):
        api_calls.append(kw)
        return {"audio_base64": base64.b64encode(b"mp3-bytes").decode(), "alignment": {}}

    saved_api, saved_run = m._call_elevenlabs_api, m.run
    m._call_elevenlabs_api = fake_api
    m.run = lambda cmd: None  # pretend ffmpeg converted the mp3 to wav
    try:
        with tempfile.TemporaryDirectory() as d:
            common = dict(
                cache_dir=Path(d), block_id="ch2", text=text,
                voice_id="test-voice", model_id="eleven_v4", language_code="zh",
                output_format="mp3_44100_128", speed=1.05, stability=0.45, similarity=0.78,
            )
            with contextlib.redirect_stdout(io.StringIO()):
                w_old, _ = m.synth_block(prev_text="第一章的旧文本", **common)
                w_new, _ = m.synth_block(prev_text="第一章的新文本", **common)
                w_same, _ = m.synth_block(prev_text="第一章的新文本", **common)
            assert w_old != w_new, "changed previous_text must invalidate the cache"
            assert w_same == w_new, "unchanged previous_text must still hit the cache"
            assert len(api_calls) == 2
            assert [c["prev_text"] for c in api_calls] == ["第一章的旧文本", "第一章的新文本"]
    finally:
        m._call_elevenlabs_api, m.run = saved_api, saved_run


# --- ffmpeg concat list -----------------------------------------------------

def test_concat_file_line_escapes_apostrophes():
    assert m.concat_file_line(Path("/tmp/o'brien cache/ch1.wav")) == "file '/tmp/o'\\''brien cache/ch1.wav'"


def test_concat_file_line_leaves_spaces_unicode_and_backslashes_alone():
    assert m.concat_file_line(Path("/tmp/中文 空格.wav")) == "file '/tmp/中文 空格.wav'"
    # Backslashes are literal inside ffmpeg's quoted runs; escaping them would corrupt the path.
    assert m.concat_file_line(Path("/tmp/a\\b.wav")) == "file '/tmp/a\\b.wav'"


def test_main_writes_escaped_concat_paths_for_awkward_cache_dirs():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        _run_main(tmp, _loudnorm_json(), cache_dirname="o'brien cache")
        concat = (tmp / "o'brien cache" / "concat.txt").read_text(encoding="utf-8")
    assert "o'\\''brien cache" in concat
    assert "file '/" in concat
    assert all(line.startswith("file '") and line.endswith("'") for line in concat.splitlines())


# --- main(): loudnorm JSON parsing -----------------------------------------

def _loudnorm_json(i="-14.1", tp="-1.6", lra="7.0"):
    return json.dumps({
        "input_i": i, "input_tp": tp, "input_lra": lra,
        "input_thresh": "-24.1", "target_offset": "0.0",
    })


def _seed_cache(cache: Path, text: str) -> None:
    h = _hash(text)
    alignment = {
        "characters": list(text),
        "character_start_times_seconds": [0.0, 0.5, 1.0],
        "character_end_times_seconds": [0.5, 1.0, 1.2],
    }
    (cache / f"ch1_{h}.json").write_text(
        json.dumps({"alignment": alignment, "text": text}), encoding="utf-8"
    )
    (cache / f"ch1_{h}.wav").write_bytes(b"RIFF")


def _run_main(tmp: Path, loud_stderr: str, loud_code: int = 0, cache_dirname: str = "cache"):
    text = "你好。"
    cache = tmp / cache_dirname
    cache.mkdir()
    _seed_cache(cache, text)

    script = tmp / "script.json"
    script.write_text(json.dumps({
        "fps": 30,
        "chapters": [{
            "id": "ch1", "title": "Chapter",
            "beats": [{"id": "b1", "articleBlockId": "a1", "utterances": [{"text": text}]}],
        }],
    }), encoding="utf-8")
    audio_dir = tmp / "audio"
    out_ts = tmp / "timelineData.ts"

    calls = []

    def fake_run(cmd, **kw):
        calls.append(list(cmd))
        joined = " ".join(cmd)
        if cmd[0] == "ffprobe":
            tail = os.path.basename(cmd[-1])
            if tail.startswith("sil_"):
                duration = float(Path(tail).stem.split("_")[1])
            elif "voice_raw" in tail:
                duration = 3.0
            else:
                duration = 2.0
            return P(stdout=f"{duration}\n")
        if cmd[0] == "ffmpeg":
            if "print_format=json" in joined and cmd[-1] == "-":
                return P(stderr=loud_stderr, code=loud_code)
            return P()
        raise AssertionError(f"unexpected command: {joined}")

    argv = [
        "build_elevenlabs_narration.py",
        "--script", str(script),
        "--out-audio-dir", str(audio_dir),
        "--out-ts", str(out_ts),
        "--cache-dir", str(cache),
        "--no-bgm",
        "--voice-id", "test-voice",
        "--model-id", "eleven_v4",
        "--language-code", "zh",
        "--speed", "1.05",
        "--stability", "0.45",
        "--similarity", "0.78",
    ]
    saved_argv, saved_run = sys.argv, m.subprocess.run
    sys.argv = argv
    m.subprocess.run = fake_run
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            m.main()
    finally:
        sys.argv, m.subprocess.run = saved_argv, saved_run
    return out_ts.read_text(encoding="utf-8"), calls


def test_main_parses_loudnorm_json_and_feeds_measured_values():
    with tempfile.TemporaryDirectory() as d:
        ts_text, calls = _run_main(Path(d), _loudnorm_json(i="-14.2", tp="-1.8"))
    assert "export const SUBTITLES" in ts_text
    assert '"text": "你好"' in ts_text
    assert ts_text.count('"id": "sub-') == 1
    joined_calls = [" ".join(c) for c in calls]
    assert any("measured_I=-14.2" in c and "measured_TP=-1.8" in c for c in joined_calls), joined_calls


def test_main_raises_when_loudnorm_json_is_missing():
    with tempfile.TemporaryDirectory() as d:
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                _run_main(Path(d), "ffmpeg produced no stats\n")
        except RuntimeError as e:
            assert "loudnorm measurement pass failed" in str(e)
        else:
            raise AssertionError("missing loudnorm JSON should abort the build")


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for f in fns:
        f()
    print(f"all tests passed ({len(fns)})")
