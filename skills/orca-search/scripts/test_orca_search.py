"""Tests for orca_search.py (no network, no Orca: subprocess is faked).

Run directly (``python3 test_orca_search.py``) or through discovery from this directory:
``python3 -m unittest discover -p "test_*.py"``.
"""
import argparse
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import orca_search as m  # noqa: E402


class P:
    def __init__(self, stdout, code=0):
        self.stdout, self.stderr, self.returncode = stdout, "", code


def fake(script):
    """A subprocess.run stand-in: script maps a key (first matching substring of the joined argv) to stdout or a callable."""
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        line = " ".join(argv)
        for k, v in script:
            if k in line:
                return P(v(argv) if callable(v) else v)
        raise AssertionError(f"unexpected call: {line}")
    run.calls = calls
    return run


def ok(result):
    return json.dumps({"ok": True, "result": result})


def test_search_url():
    u = m.search_url("SK hynix", news=True, when="d", n=5)
    assert "q=SK+hynix" in u and "tbm=nws" in u and "tbs=qdr%3Ad" in u and "num=10" in u, u
    assert "tbm" not in m.search_url("x")


def test_resolve_follows_302_and_shorteners():
    hops = {"https://www.google.com/goto?url=A": "302 https://t.co/x", "https://t.co/x": "301 https://news.example.com/a"}
    run = fake([("goto?url=A", lambda a: hops[a[-1]]), ("t.co/x", lambda a: hops[a[-1]])])
    assert m.resolve("https://www.google.com/goto?url=A", run=run) == "https://news.example.com/a"


def test_resolve_keeps_google_link_on_interstitial():
    run = fake([("goto", "200 ")])
    u = "https://www.google.com/goto?url=B"
    assert m.resolve(u, run=run) == u
    assert len(run.calls) == 2  # retried once


def test_resolve_passes_non_google_links_untouched():
    run = fake([])
    assert m.resolve("https://example.com/x", run=run) == "https://example.com/x"
    assert run.calls == []


def test_browser_resolve_clicks_continue_then_lands():
    state = {"n": 0}

    def get_url(_):
        state["n"] += 1
        return ok({"url": "https://www.google.com/goto?url=C" if state["n"] < 5 else "https://site.example/a"})
    run = fake([(" goto ", ok({"effects": {}})), ("get url", get_url), (" eval ", ok({"result": "clicked"}))])
    assert m.browser_resolve("p1", "https://www.google.com/goto?url=C", run=run, sleep=lambda s: None) == "https://site.example/a"
    assert any("eval" in c for c in run.calls), "Continue button was not tried"


def test_browser_resolve_gives_up():
    run = fake([(" goto ", ok({})), ("get url", ok({"url": "https://www.google.com/goto?url=D"})), (" eval ", ok({"result": "none"}))])
    u = "https://www.google.com/goto?url=D"
    assert m.browser_resolve("p1", u, run=run, wait_s=3, sleep=lambda s: None) == u


def test_orca_error_raises():
    run = fake([("tab", json.dumps({"ok": False, "error": {"code": "browser_no_tab"}}))])
    try:
        m.orca(["tab", "list"], run)
    except RuntimeError as e:
        assert "browser_no_tab" in str(e)
    else:
        raise AssertionError("no error raised")


def test_page_id_reuses_saved_tab_or_creates():
    with tempfile.TemporaryDirectory() as d:
        st = os.path.join(d, "s.json")
        json.dump({"page": "p-old"}, open(st, "w"))
        run = fake([("tab list", ok({"tabs": [{"browserPageId": "p-old"}]}))])
        assert m.page_id(run, st) == "p-old"
        run = fake([("tab list", ok({"tabs": []})), ("tab create", ok({"browserPageId": "p-new"}))])
        assert m.page_id(run, st) == "p-new"
        assert json.load(open(st))["page"] == "p-new"


def test_count_resets_each_day():
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, "c")
        json.dump({"date": "2000-01-01", "n": 99, "captcha_at": "2000-01-01T05:00:00Z"}, open(c, "w"))
        assert m.read_count(c)[1:] == (0, None)
        m.write_count(3, False, c)
        assert m.read_count(c)[1:] == (3, None)
        assert oct(os.stat(c).st_mode & 0o777) == "0o600"


def test_ai_overview_extract():
    md = "Search Results\nAI Overview\n### AI Mode reply\nSK hynix rose 8%.\nYahoo Finance +2\nShow more\nAI responses may include mistakes.\n1. other"
    out = m.ai_overview(md)
    assert "SK hynix rose 8%." in out and "Yahoo Finance +2" not in out and "Show more" not in out, out
    assert m.ai_overview("no overview here") == ""


def test_run_search_marks_blocked_page():
    page = {"url": "https://www.google.com/sorry/index", "blocked": True, "results": []}
    with tempfile.TemporaryDirectory() as d:
        st = os.path.join(d, "s.json")
        json.dump({"page": "p1"}, open(st, "w"))
        orig = m.STATE
        m.STATE = st
        try:
            run = fake([("tab list", ok({"tabs": [{"browserPageId": "p1"}]})), (" goto ", ok({})), (" wait ", ok({})),
                        (" eval ", ok({"result": json.dumps(page)}))])
            res = m.run_search("q", run=run)
        finally:
            m.STATE = orig
    assert res["blocked"] is True and res["results"] == []


def test_captcha_time_is_kept_as_information_only():
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, "c")
        m.write_count(1, True, c)
        at = m.read_count(c)[2]
        assert at and at.endswith("Z")
        m.write_count(2, False, c)
        assert m.read_count(c) == (m.today(), 2, at)


def test_fallback_url():
    assert m.fallback_url("btc etf") == "https://duckduckgo.com/?q=btc+etf&ia=web"
    u = m.fallback_url("btc etf", news=True, when="h")
    assert "ia=news" in u and "iar=news" in u and "df=d" in u


def test_fallback_search_parses_results_or_hands_over_the_page_text():
    page = {"url": "https://duckduckgo.com/?q=x", "results": [{"title": "T", "url": "https://e.com/a", "source": "e.com", "snippet": "S"}, {"title": "", "url": "https://e.com/b"}]}
    run = fake([("goto", ok({})), ("wait", ok({})), ("eval", ok({"result": json.dumps(page)}))])
    r = m.fallback_search("p0", "x", run=run)
    assert r["results"] == [{"title": "T", "source": "e.com", "age": "", "snippet": "S", "url": "https://e.com/a", "link": "https://e.com/a"}] and r["content"] == ""
    run = fake([("goto", ok({})), ("wait", ok({})), ("eval", ok({"result": json.dumps({"url": "u", "results": []})})), ("read", ok({"content": "page text"}))])
    assert m.fallback_search("p0", "x", run=run) == {"url": "u", "results": [], "content": "page text"}


def test_captcha_falls_back_to_duckduckgo_and_blocks_nothing():
    """A Google captcha costs one call: the query goes to DuckDuckGo in the same tab, exit 0, and the next search runs."""
    saved = m.COUNT, m.CAP, m.run_search, m.fallback_search
    with tempfile.TemporaryDirectory() as d:
        try:
            m.COUNT, m.CAP = os.path.join(d, "c.count"), 0
            opened = []
            blocked = {"query": "x", "news": False, "when": None, "blocked": True, "ai_overview": None, "page": "p0",
                       "page_url": "https://www.google.com/sorry/index", "results": []}
            good = {**blocked, "blocked": False, "page_url": "https://www.google.com/search?q=x",
                    "results": [{"title": "t", "source": "s", "age": "", "snippet": "", "url": "https://e.com", "link": "https://e.com"}]}
            m.run_search = lambda q, *a, **k: blocked
            hit = {"title": "Result one", "source": "e.com", "age": "", "snippet": "s", "url": "https://e.com/1", "link": "https://e.com/1"}
            m.fallback_search = lambda pid, q, news, when, n, max_chars: (opened.append((pid, q)) or {"url": m.fallback_url(q), "results": [hit], "content": ""})
            a = argparse.Namespace(query="x", n=10, news=False, when=None, ai=False, resolve_all=False, open=None, json=True, max_chars=100)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                assert m._search(a) == 0
            j = json.loads(out.getvalue())
            assert j["blocked"] is True and j["engine"] == "duckduckgo" and j["results"] == [hit] and j["page_url"].startswith("https://duckduckgo.com/")
            assert opened == [("p0", "x")]
            assert m.read_count(m.COUNT)[1] == 1 and m.read_count(m.COUNT)[2]
            m.run_search = lambda q, *a, **k: good  # the next call is not refused
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                assert m._search(a) == 0
            m.run_search = lambda q, *a, **k: blocked  # captcha and an empty fallback page: exit 3 for this call
            m.fallback_search = lambda pid, q, news, when, n, max_chars: {"url": "", "results": [], "content": "  "}
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                assert m._search(a) == 3
        finally:
            m.COUNT, m.CAP, m.run_search, m.fallback_search = saved


def test_same_query():
    assert m.same_query("https://www.google.com/search?q=SK+hynix&hl=en", "sk hynix")
    assert not m.same_query("https://www.google.com/search?q=ethereum+staking", "bitcoin ETF flows")


def test_lock_excludes_a_second_holder():
    with tempfile.TemporaryDirectory() as d:
        lk = os.path.join(d, "l")
        with m.SearchLock(lk):
            try:
                with m.SearchLock(lk, wait_s=0.5, sleep=lambda s: None):
                    raise AssertionError("second lock acquired")
            except TimeoutError:
                pass
        with m.SearchLock(lk, wait_s=0.5):
            pass


def test_slot_lock_hands_out_different_tabs():
    with tempfile.TemporaryDirectory() as d:
        base = os.path.join(d, "l")
        with m.SlotLock(tabs=2, base=base) as a, m.SlotLock(tabs=2, base=base, wait_s=0.5, sleep=lambda s: None) as b:
            assert {a.slot, b.slot} == {0, 1}
            try:
                with m.SlotLock(tabs=2, base=base, wait_s=0.5, sleep=lambda s: None):
                    raise AssertionError("third holder got a tab")
            except TimeoutError:
                pass


def test_bump_count_adds_under_lock():
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, "c")
        assert m.bump_count(False, c) == 1 and m.bump_count(False, c) == 2
        assert m.read_count(c)[1:] == (2, None)


def test_page_id_per_slot_keeps_old_key():
    with tempfile.TemporaryDirectory() as d:
        st = os.path.join(d, "s.json")
        json.dump({"page": "p0"}, open(st, "w"))
        run = fake([("tab list", ok({"tabs": [{"browserPageId": "p0"}]})), ("tab create", ok({"browserPageId": "p1"}))])
        assert m.page_id(run, st, slot=0) == "p0"
        assert m.page_id(run, st, slot=1) == "p1"
        saved = json.load(open(st))
        assert saved["page"] == "p0" and saved["pages"]["1"] == "p1"


def test_close_slot_closes_and_forgets_tab():
    with tempfile.TemporaryDirectory() as d:
        st = os.path.join(d, "s.json")
        json.dump({"page": "p0", "pages": {"0": "p0", "1": "p1"}}, open(st, "w"))
        run = fake([("tab close", ok({"closed": True}))])
        m.close_slot(1, run=run, state=st)
        assert any("p1" in c for c in run.calls), run.calls
        saved = json.load(open(st))
        assert "1" not in saved["pages"] and saved["page"] == "p0"
        m.close_slot(0, run=run, state=st)
        saved = json.load(open(st))
        assert "page" not in saved and saved["pages"] == {}
        m.close_slot(2, run=fake([]), state=st)  # nothing saved for slot 2: no orca call


def test_close_slot_keeps_a_tab_whose_close_failed():
    """A failed `orca tab close` must not forget the tab: the pid stays in the state, so the next run reuses or closes
    it instead of leaving a live tab that nothing records (an orphan)."""
    with tempfile.TemporaryDirectory() as d:
        st = os.path.join(d, "s.json")
        open(st, "w").write(json.dumps({"pages": {"1": "p1"}}))
        run = fake([("tab close", json.dumps({"ok": False, "error": {"code": "tab_not_found"}}))])
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            m.close_slot(1, run=run, state=st)
        assert "could not close tab p1" in err.getvalue(), err.getvalue()
        assert json.load(open(st))["pages"] == {"1": "p1"}, "the failed close forgot the tab"


def test_count_write_is_atomic_so_a_crash_does_not_reset_the_day():
    """An interrupted count write (crash, full disk) must leave the old file intact: a half-written count reads as 0,
    which silently resets the daily cap and loses the captcha stamp."""
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, "c")
        m.write_count(7, True, c)
        before = m.read_count(c)
        real_dump = json.dump

        def half(obj, f, **kw):
            f.write('{"date": "' + m.today() + '", "n": ')
            f.flush()
            raise OSError("disk full")

        json.dump = half
        try:
            try:
                m.write_count(8, False, c)
            except OSError:
                pass
            else:
                raise AssertionError("the injected write failure did not surface")
        finally:
            json.dump = real_dump
        assert m.read_count(c) == before, "a failed write reset the count"
        assert json.load(open(c))["n"] == 7


def test_state_write_is_atomic_so_saved_tabs_survive_a_crash():
    """page_id's state write must not truncate the file when it fails: otherwise the saved tab ids are lost and the
    tabs they name are leaked (nothing can reuse or close them)."""
    with tempfile.TemporaryDirectory() as d:
        st = os.path.join(d, "s.json")
        open(st, "w").write(json.dumps({"pages": {"0": "p0"}}))
        run = fake([("tab create", ok({"browserPageId": "p1"}))])
        real_dump = json.dump

        def half(obj, f, **kw):
            f.write("{")
            f.flush()
            raise OSError("disk full")

        json.dump = half
        try:
            try:
                m.page_id(run, st, slot=1)
            except OSError:
                pass
            else:
                raise AssertionError("the injected write failure did not surface")
        finally:
            json.dump = real_dump
        assert json.load(open(st))["pages"] == {"0": "p0"}, "a failed write lost the saved tab"


def test_ai_overview_is_read_before_resolve_all_moves_the_tab():
    """--ai --resolve-all: the overview is on the result page, so read it before the links are followed in that tab."""
    page = {"url": "https://www.google.com/search?q=q", "blocked": False,
            "results": [{"title": "T", "source": "s", "age": "", "snippet": "", "url": "https://www.google.com/goto?url=A"}]}
    current = {"url": ""}

    def goto(argv):
        url = argv[argv.index("--url") + 1]
        current["url"] = "https://news.example.com/a" if "/goto?url=A" in url else url  # the check page lands on the article
        return ok({"effects": {"url": current["url"]}})

    def read(_):
        on_results = "google.com/search" in current["url"]
        return ok({"content": "AI Overview\nAnswer text.\nAI responses may include mistakes." if on_results else "article body"})

    run = fake([("curl", "200 "), ("tab list", ok({"tabs": []})), ("tab create", ok({"browserPageId": "p1"})),
                (" goto ", goto), (" wait ", ok({})), (" eval ", ok({"result": json.dumps(page)})), (" read", read)])
    with tempfile.TemporaryDirectory() as d:
        orig, m.STATE = m.STATE, os.path.join(d, "s.json")
        try:
            res = m.run_search("q", ai=True, resolve_all=True, run=run, sleep=lambda s: None)
        finally:
            m.STATE = orig
    assert res["results"][0]["link"] == "https://news.example.com/a", res["results"]
    assert res["ai_overview"] and "Answer text." in res["ai_overview"], res["ai_overview"]


def test_rejects_counts_and_chars_that_would_cut_the_wrong_end():
    """-n 0/-3 dropped every (or the last) result and a negative --max-chars trimmed the page from the end: refuse them."""
    for argv in (["-n", "0", "x"], ["-n", "-3", "x"], ["--max-chars", "-1", "x"], ["--read", "https://e.com", "--max-chars", "-5"]):
        try:
            m.main(argv)
        except SystemExit as e:
            assert e.code == 2, (argv, e.code)
        else:
            raise AssertionError(f"accepted {argv}")


def test_read_refuses_non_http_urls():
    for u in ("file:///etc/passwd", "javascript:alert(1)", "example.com"):
        try:
            m.main(["--read", u])
        except SystemExit as e:
            assert e.code == 2
        else:
            raise AssertionError(f"accepted {u}")


def test_max_chars_defaults_to_6000_for_search_and_8000_for_read():
    """--max-chars defaults to 6000 for a search and 8000 for --read (see the docstring and SKILL.md); an explicit
    --max-chars wins in both modes."""
    saved = m._search, m._read, m.SlotLock, m.close_slot
    seen = []

    class FakeSlot:
        slot = 0

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    try:
        m.SlotLock = FakeSlot
        m.close_slot = lambda slot, *a, **k: None
        m._search = lambda a, slot=0: (seen.append(("search", a.max_chars)) or 0)
        m._read = lambda a, slot: (seen.append(("read", a.max_chars)) or 0)
        for argv, want in ((["q"], ("search", 6000)),
                           (["--read", "https://e.com"], ("read", 8000)),
                           (["--max-chars", "123", "q"], ("search", 123)),
                           (["--read", "https://e.com", "--max-chars", "123"], ("read", 123))):
            assert m.main(argv) == 0, argv
            assert seen.pop() == want, (argv, seen)
        assert not seen, seen
    finally:
        m._search, m._read, m.SlotLock, m.close_slot = saved


def test_no_daily_cap_unless_one_is_set():
    """Searches are unlimited by default; ORCA_SEARCH_DAILY_CAP > 0 refuses past that count; an earlier captcha refuses nothing."""
    saved = m.COUNT, m.CAP, m.run_search
    with tempfile.TemporaryDirectory() as d:
        try:
            m.COUNT = os.path.join(d, "c.count")
            m.run_search = lambda q, *a, **k: {"query": q, "news": False, "when": None, "blocked": False, "ai_overview": None,
                                               "page": "p0", "page_url": "https://www.google.com/search?q=" + q,
                                               "results": [{"title": "t", "source": "s", "age": "", "snippet": "", "url": "https://e.com", "link": "https://e.com"}]}
            a = argparse.Namespace(query="x", n=10, news=False, when=None, ai=False, resolve_all=False, open=None, json=True, max_chars=100)
            m.write_count(5000, False, m.COUNT)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                m.CAP = 0
                assert m._search(a) == 0
                assert m.read_count(m.COUNT)[1] == 5001
                m.CAP = 40
                assert m._search(a) == 3
                m.CAP = 0
                m.write_count(1, True, m.COUNT)
                assert m._search(a) == 0
        finally:
            m.COUNT, m.CAP, m.run_search = saved


def test_open_out_of_range_reports_and_keeps_results():
    """--open 0 or K above the count: the results still print, stderr names K and the count, exit 2; a valid K opens."""
    saved = m.COUNT, m.CAP, m.run_search, m.open_result
    with tempfile.TemporaryDirectory() as d:
        try:
            m.COUNT, m.CAP = os.path.join(d, "c.count"), 0
            results = [{"title": f"Result {i}", "source": "e.com", "age": "", "snippet": "",
                        "url": f"https://e.com/{i}", "link": f"https://e.com/{i}"} for i in (1, 2, 3)]
            m.run_search = lambda q, *a, **k: {"query": q, "news": False, "when": None, "blocked": False, "ai_overview": None,
                                               "page": "p0", "page_url": "https://www.google.com/search?q=" + q,
                                               "results": results}
            opened = []
            m.open_result = lambda pid, url, max_chars: (opened.append((pid, url)) or ("https://e.com/2", "article body"))

            def run(k, as_json=False):
                a = argparse.Namespace(query="x", n=10, news=False, when=None, ai=False, resolve_all=False,
                                       open=k, json=as_json, max_chars=100)
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = m._search(a)
                return code, out.getvalue(), err.getvalue()

            for k in (0, 4):  # below and above 1..3
                code, out, err = run(k)
                assert code == 2 and "Result 3" in out, (k, code, out)  # the results are still printed
                assert f"--open {k}" in err and "3 result" in err, (k, err)
                assert not opened, opened
            code, out, err = run(0, as_json=True)  # --json keeps the full results too
            j = json.loads(out)
            assert code == 2 and len(j["results"]) == 3 and j["opened"] is None and "--open 0" in err, (code, err)
            code, out, err = run(2)
            assert code == 0 and opened == [("p0", "https://e.com/2")] and "article body" in out and not err, (code, out, err)
            assert json.loads(run(2, as_json=True)[1])["opened"]["k"] == 2
        finally:
            m.COUNT, m.CAP, m.run_search, m.open_result = saved


class OrcaSearchTests(unittest.TestCase):
    """Exposes each module-level test_* function to unittest discovery (the body calls the function above)."""

    def test_ai_overview_extract(self):
        test_ai_overview_extract()

    def test_ai_overview_is_read_before_resolve_all_moves_the_tab(self):
        test_ai_overview_is_read_before_resolve_all_moves_the_tab()

    def test_browser_resolve_clicks_continue_then_lands(self):
        test_browser_resolve_clicks_continue_then_lands()

    def test_browser_resolve_gives_up(self):
        test_browser_resolve_gives_up()

    def test_bump_count_adds_under_lock(self):
        test_bump_count_adds_under_lock()

    def test_captcha_falls_back_to_duckduckgo_and_blocks_nothing(self):
        test_captcha_falls_back_to_duckduckgo_and_blocks_nothing()

    def test_captcha_time_is_kept_as_information_only(self):
        test_captcha_time_is_kept_as_information_only()

    def test_close_slot_closes_and_forgets_tab(self):
        test_close_slot_closes_and_forgets_tab()

    def test_close_slot_keeps_a_tab_whose_close_failed(self):
        test_close_slot_keeps_a_tab_whose_close_failed()

    def test_count_resets_each_day(self):
        test_count_resets_each_day()

    def test_count_write_is_atomic_so_a_crash_does_not_reset_the_day(self):
        test_count_write_is_atomic_so_a_crash_does_not_reset_the_day()

    def test_fallback_search_parses_results_or_hands_over_the_page_text(self):
        test_fallback_search_parses_results_or_hands_over_the_page_text()

    def test_fallback_url(self):
        test_fallback_url()

    def test_lock_excludes_a_second_holder(self):
        test_lock_excludes_a_second_holder()

    def test_max_chars_defaults_to_6000_for_search_and_8000_for_read(self):
        test_max_chars_defaults_to_6000_for_search_and_8000_for_read()

    def test_no_daily_cap_unless_one_is_set(self):
        test_no_daily_cap_unless_one_is_set()

    def test_open_out_of_range_reports_and_keeps_results(self):
        test_open_out_of_range_reports_and_keeps_results()

    def test_orca_error_raises(self):
        test_orca_error_raises()

    def test_page_id_per_slot_keeps_old_key(self):
        test_page_id_per_slot_keeps_old_key()

    def test_page_id_reuses_saved_tab_or_creates(self):
        test_page_id_reuses_saved_tab_or_creates()

    def test_read_refuses_non_http_urls(self):
        test_read_refuses_non_http_urls()

    def test_rejects_counts_and_chars_that_would_cut_the_wrong_end(self):
        test_rejects_counts_and_chars_that_would_cut_the_wrong_end()

    def test_resolve_follows_302_and_shorteners(self):
        test_resolve_follows_302_and_shorteners()

    def test_resolve_keeps_google_link_on_interstitial(self):
        test_resolve_keeps_google_link_on_interstitial()

    def test_resolve_passes_non_google_links_untouched(self):
        test_resolve_passes_non_google_links_untouched()

    def test_run_search_marks_blocked_page(self):
        test_run_search_marks_blocked_page()

    def test_same_query(self):
        test_same_query()

    def test_search_url(self):
        test_search_url()

    def test_slot_lock_hands_out_different_tabs(self):
        test_slot_lock_hands_out_different_tabs()

    def test_state_write_is_atomic_so_saved_tabs_survive_a_crash(self):
        test_state_write_is_atomic_so_saved_tabs_survive_a_crash()


def main():
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    status = "PASS" if result.wasSuccessful() else "FAIL"
    print(f"{status}: {result.testsRun} tests, {len(result.failures)} failures, {len(result.errors)} errors")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
