"""Parse-time tests for the numeric CLI flags of build_elevenlabs_narration.py.

Run: python3 test_build_narration_flags.py

No API, ffmpeg, or script.json is touched: every case stops inside parse_args().
"""
import contextlib
import io
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_elevenlabs_narration as m  # noqa: E402

BASE = ["--script", "script.json", "--out-audio-dir", "out", "--out-ts", "timeline.ts"]


def parse(*extra):
    """parse_args() on BASE + extra, returning the Namespace."""
    saved = sys.argv
    sys.argv = ["build_elevenlabs_narration.py", *BASE, *extra]
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            return m.parse_args()
    finally:
        sys.argv = saved


def rejects(flag, value):
    """Assert argparse exits with code 2 for `flag value`, and return its stderr text."""
    saved = sys.argv
    sys.argv = ["build_elevenlabs_narration.py", *BASE, flag, str(value)]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stderr(buf):
            try:
                m.parse_args()
            except SystemExit as e:
                assert e.code == 2, f"{flag} {value}: exit code {e.code}, expected 2"
            else:
                raise AssertionError(f"accepted {flag} {value}")
    finally:
        sys.argv = saved
    return buf.getvalue()


def test_defaults_are_unchanged():
    a = parse()
    assert a.speed == 1.05 and a.stability == 0.45 and a.similarity == 0.78, a
    assert a.fps is None, "--fps must stay unset so script.json's fps is used"


def test_accepts_in_range_values():
    a = parse("--speed", "0.5", "--stability", "0", "--similarity", "1", "--fps", "1")
    assert (a.speed, a.stability, a.similarity, a.fps) == (0.5, 0.0, 1.0, 1)
    a = parse("--speed", "2.0", "--stability", "1", "--similarity", "0", "--fps", "60")
    assert (a.speed, a.stability, a.similarity, a.fps) == (2.0, 1.0, 0.0, 60)
    a = parse("--speed", "1.05", "--stability", "0.45", "--similarity", "0.78", "--fps", "30")
    assert (a.speed, a.stability, a.similarity, a.fps) == (1.05, 0.45, 0.78, 30)


def test_speed_is_bounded():
    for v in ("0", "-1", "0.49", "2.01", "nan", "inf", "-inf", "abc"):
        err = rejects("--speed", v)
        assert "speed" in err, err


def test_stability_is_unit_interval():
    for v in ("-0.01", "1.01", "2", "nan", "inf", "abc"):
        err = rejects("--stability", v)
        assert "stability" in err, err


def test_similarity_is_unit_interval():
    for v in ("-0.01", "1.01", "2", "nan", "inf", "abc"):
        err = rejects("--similarity", v)
        assert "similarity" in err, err


def test_fps_is_positive_integer():
    for v in ("0", "-1", "1.5", "nan", "abc"):
        err = rejects("--fps", v)
        assert "fps" in err, err


def test_bound_errors_name_the_allowed_range():
    assert "0.5 and 2.0" in rejects("--speed", "9")
    assert "0.0 and 1.0" in rejects("--stability", "9")
    assert "0.0 and 1.0" in rejects("--similarity", "9")
    assert "1 or more" in rejects("--fps", "0")


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for f in fns:
        f()
    print(f"all tests passed ({len(fns)})")
