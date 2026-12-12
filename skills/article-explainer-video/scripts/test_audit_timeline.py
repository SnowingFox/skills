"""Tests for audit_timeline.py (stdlib only, no ffmpeg/ffprobe: subprocess is faked).

Run: python3 test_audit_timeline.py
"""
import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_timeline as m  # noqa: E402


class P:
    def __init__(self, stdout="", stderr="", code=0):
        self.stdout, self.stderr, self.returncode = stdout, stderr, code


def ts_file(name, type_name, items):
    """Render a `export const NAME: readonly Type[] = [...];` block the way the Remotion app does."""
    return f"export const {name}: readonly {type_name}[] = {json.dumps(items, ensure_ascii=False)};"


def timeline_text(chapters, beats, subs):
    return "\n\n".join([
        ts_file("CHAPTERS", "ChapterMeta", chapters),
        ts_file("BEATS", "BeatMeta", beats),
        ts_file("SUBTITLES", "SubtitleCue", subs),
    ]) + "\n"


def article_text(ids):
    blocks = ",\n".join(f'  {{ id: "{i}", title: "t" }}' for i in ids)
    return f"const ARTICLE_BLOCKS = [\n{blocks}\n];\n"


def write(directory, name, text):
    p = Path(directory) / name
    p.write_text(text, encoding="utf-8")
    return p


# --- extract_ts_array -------------------------------------------------------

def test_extract_ts_array_happy_path():
    src = timeline_text(
        [{"id": "ch1", "startFrame": 0, "endFrame": 30, "startSec": 0.0, "endSec": 1.0}],
        [{"id": "b1", "startFrame": 0, "endFrame": 30, "startSec": 0.0, "endSec": 1.0, "articleBlockId": "a1"}],
        [{"id": "s1", "text": "你好", "startFrame": 0, "endFrame": 30, "startSec": 0.0, "endSec": 1.0}],
    )
    assert m.extract_ts_array(src, "CHAPTERS") == [
        {"id": "ch1", "startFrame": 0, "endFrame": 30, "startSec": 0.0, "endSec": 1.0}
    ]
    assert len(m.extract_ts_array(src, "BEATS")) == 1
    assert m.extract_ts_array(src, "SUBTITLES")[0]["text"] == "你好"


def test_extract_ts_array_subtitle_text_containing_bracket_semicolon():
    text = "x = [1, 2];"
    src = timeline_text(
        [{"id": "ch1", "startFrame": 0, "endFrame": 30, "startSec": 0.0, "endSec": 1.0}],
        [{"id": "b1", "startFrame": 0, "endFrame": 30, "startSec": 0.0, "endSec": 1.0, "articleBlockId": "a1"}],
        [{"id": "s1", "text": text, "startFrame": 0, "endFrame": 30, "startSec": 0.0, "endSec": 1.0}],
    )
    assert m.extract_ts_array(src, "SUBTITLES") == [
        {"id": "s1", "text": text, "startFrame": 0, "endFrame": 30, "startSec": 0.0, "endSec": 1.0}
    ]
    # Other exports in the same file must still parse after a `];` inside SUBTITLES.
    assert len(m.extract_ts_array(src, "CHAPTERS")) == 1


def test_extract_ts_array_beat_title_containing_bracket_semicolon():
    title = "loop over items[0]; then stop"
    src = timeline_text(
        [{"id": "ch1", "startFrame": 0, "endFrame": 30, "startSec": 0.0, "endSec": 1.0}],
        [{"id": "b1", "title": title, "startFrame": 0, "endFrame": 30, "startSec": 0.0,
          "endSec": 1.0, "articleBlockId": "a1"}],
        [{"id": "s1", "text": "你好", "startFrame": 0, "endFrame": 30, "startSec": 0.0, "endSec": 1.0}],
    )
    assert m.extract_ts_array(src, "BEATS")[0]["title"] == title
    assert len(m.extract_ts_array(src, "SUBTITLES")) == 1


def test_extract_ts_array_missing_export_raises():
    try:
        m.extract_ts_array("export const OTHER = [];", "CHAPTERS")
    except ValueError as e:
        assert "CHAPTERS" in str(e)
    else:
        raise AssertionError("missing export should raise ValueError")


# --- extract_article_ids ----------------------------------------------------

def test_extract_article_ids_accepts_both_quote_styles():
    src = (
        'const ARTICLE_BLOCKS = [\n'
        '  { id: "block-1", title: "a" },\n'
        "  { id: 'block-2', title: 'b' },\n"
        '  { beatId: "not-an-article-id" },\n'
        "];\n"
    )
    assert m.extract_article_ids(src) == {"block-1", "block-2"}


# --- audit_timeline ---------------------------------------------------------

def _run_audit(tmp, chapters, beats, subs, article_ids=None):
    tl = write(tmp, "timelineData.ts", timeline_text(chapters, beats, subs))
    art = write(tmp, "articleData.ts", article_text(article_ids)) if article_ids is not None else None
    with contextlib.redirect_stdout(io.StringIO()):
        return m.audit_timeline(tl, art)


def test_audit_timeline_clean_fixture_passes():
    chapters = [{"id": "ch1", "startSec": 0.0, "endSec": 10.0, "startFrame": 0, "endFrame": 300}]
    beats = [{"id": "b1", "startSec": 0.0, "endSec": 2.0, "startFrame": 0, "endFrame": 60,
              "articleBlockId": "block-1"}]
    subs = [{"id": "s1", "text": "你好", "startSec": 0.0, "endSec": 2.0, "startFrame": 0, "endFrame": 60}]
    with tempfile.TemporaryDirectory() as d:
        assert _run_audit(d, chapters, beats, subs, ["block-1"]) == []


def test_audit_timeline_reports_monotonicity_and_duration_failures():
    chapters = [
        {"id": "ch1", "startSec": 0.0, "endSec": 5.0, "startFrame": 0, "endFrame": 100},
        {"id": "ch2", "startSec": 5.0, "endSec": 6.0, "startFrame": 50, "endFrame": 80},
        {"id": "ch3", "startSec": 6.0, "endSec": 10.0, "startFrame": 200, "endFrame": 200},
    ]
    beats = [
        {"id": "b1", "startSec": 0.0, "endSec": 1.0, "startFrame": 0, "endFrame": 30,
         "articleBlockId": "block-1"},
        {"id": "b2", "startSec": 0.5, "endSec": 3.0, "startFrame": 10, "endFrame": 90,
         "articleBlockId": "block-1"},
        {"id": "b3", "startSec": 6.0, "endSec": 8.0, "startFrame": 400, "endFrame": 420,
         "articleBlockId": "block-1"},
    ]
    subs = [
        {"id": "s1", "text": "一", "startSec": 0.0, "endSec": 0.5, "startFrame": 0, "endFrame": 15},
        {"id": "s2", "text": "二", "startSec": 0.1, "endSec": 2.0, "startFrame": 2, "endFrame": 60},
        {"id": "s3", "text": "三", "startSec": 3.0, "endSec": 3.1, "startFrame": 90, "endFrame": 93},
    ]
    with tempfile.TemporaryDirectory() as d:
        errors = _run_audit(d, chapters, beats, subs, ["block-1"])
    joined = "\n".join(errors)
    for expected in (
        "Chapter ch3 has non-positive duration",
        "Chapter overlap: ch1 -> ch2",
        "Suspiciously short beat b1: 1.00s",
        "Beat overlap: b1 (30) -> b2 (10)",
        "Beat gap: b2 (90) -> b3 (400)",
        "Flash subtitle s3 (0.10s): '三'",
        "Subtitle overlap: s1 (15) -> s2 (2)",
    ):
        assert expected in joined, (expected, joined)


def test_audit_timeline_reports_unknown_article_block_id():
    chapters = [{"id": "ch1", "startSec": 0.0, "endSec": 10.0, "startFrame": 0, "endFrame": 300}]
    beats = [{"id": "b1", "startSec": 0.0, "endSec": 2.0, "startFrame": 0, "endFrame": 60,
              "articleBlockId": "block-1"}]
    subs = [{"id": "s1", "text": "你好", "startSec": 0.0, "endSec": 2.0, "startFrame": 0, "endFrame": 60}]
    with tempfile.TemporaryDirectory() as d:
        assert _run_audit(d, chapters, beats, subs, ["other-block"]) == [
            "Beats reference missing articleBlockIds: ['block-1']"
        ]


# --- audit_mp4 --------------------------------------------------------------

PROBE_OK = {
    "streams": [
        {"codec_type": "video", "width": 1920, "height": 1080, "r_frame_rate": "30/1", "codec_name": "h264"},
        {"codec_type": "audio", "codec_name": "aac", "sample_rate": "48000", "channels": 2},
    ],
    "format": {"duration": "10.0", "size": "10485760"},
}


def loudnorm_stderr(i="-14.0", tp="-2.0", lra="5.0"):
    return "noise\n" + json.dumps(
        {"input_i": i, "input_tp": tp, "input_lra": lra, "input_thresh": "-24.0", "target_offset": "0.0"}
    ) + "\n"


def with_fake_subprocess(probe, loud):
    calls = []

    def run(cmd, **kw):
        calls.append(list(cmd))
        if cmd[0] == "ffprobe":
            return P(stdout=json.dumps(probe))
        return P(stderr=loud)

    return run, calls


def run_mp4(tmp, probe=PROBE_OK, loud=None, fake=None):
    mp4 = Path(tmp) / "video.mp4"
    mp4.write_bytes(b"")
    if fake is None:
        fake, _ = with_fake_subprocess(probe, loud if loud is not None else loudnorm_stderr())
    saved = m.subprocess.run
    m.subprocess.run = fake
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return m.audit_mp4(mp4, -14.0, -1.0)
    finally:
        m.subprocess.run = saved


def test_audit_mp4_missing_file_short_circuits():
    def fail(*a, **k):
        raise AssertionError("subprocess must not run for a missing file")

    saved = m.subprocess.run
    m.subprocess.run = fail
    try:
        with tempfile.TemporaryDirectory() as d:
            assert m.audit_mp4(Path(d) / "absent.mp4", -14.0, -1.0) == [
                f"MP4 file not found: {Path(d) / 'absent.mp4'}"
            ]
    finally:
        m.subprocess.run = saved


def test_audit_mp4_clean_pass():
    with tempfile.TemporaryDirectory() as d:
        assert run_mp4(d) == []


def test_audit_mp4_reports_missing_stream():
    only_video = dict(PROBE_OK, streams=[PROBE_OK["streams"][0]])
    with tempfile.TemporaryDirectory() as d:
        assert run_mp4(d, probe=only_video) == ["Missing video or audio stream (video=1, audio=0)"]


def test_audit_mp4_reports_loudness_and_peak_out_of_range():
    with tempfile.TemporaryDirectory() as d:
        errors = run_mp4(d, loud=loudnorm_stderr(i="-20.0", tp="-0.5"))
    joined = "\n".join(errors)
    assert "Integrated loudness -20.00 LUFS outside [-15.0, -13.0] LUFS" in joined, joined
    assert "True Peak -0.50 dBTP exceeds ceiling -1.0 dBTP" in joined, joined


def test_audit_mp4_reports_unparseable_loudnorm_output():
    with tempfile.TemporaryDirectory() as d:
        assert run_mp4(d, loud="ffmpeg said something unrelated\n") == [
            "Failed to parse ffmpeg loudnorm JSON output"
        ]


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for f in fns:
        f()
    print(f"all tests passed ({len(fns)})")
