"""Tests for mcp_server.py (no network, no Orca: subprocess is faked).

Run directly (``python3 test_mcp_server.py``) or through discovery from this directory:
``python3 -m unittest discover -p "test_*.py"``.
"""
import io
import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mcp_server as m  # noqa: E402


class P:
    def __init__(self, stdout="", code=0, stderr=""):
        self.stdout, self.stderr, self.returncode = stdout, stderr, code


def fake(p):
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        if isinstance(p, Exception):
            raise p
        return p
    run.calls = calls
    return run


def rpc(method, params=None, mid=1):
    return {"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}}


def test_initialize_echoes_a_known_version_and_carries_instructions():
    r = m.handle(rpc("initialize", {"protocolVersion": "2025-06-18"}))["result"]
    assert r["protocolVersion"] == "2025-06-18" and r["capabilities"] == {"tools": {}}
    assert "google_search first" in r["instructions"] and "untrusted" in r["instructions"]
    assert m.handle(rpc("initialize", {"protocolVersion": "1999-01-01"}))["result"]["protocolVersion"] == m.VERSIONS[0]


def test_notifications_get_no_response():
    assert m.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert m.handle({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 3}}) is None


def test_tools_list_and_unknown_method():
    tools = m.handle(rpc("tools/list"))["result"]["tools"]
    assert [t["name"] for t in tools] == ["google_search", "read_page"]
    assert all(t["inputSchema"]["type"] == "object" and t["annotations"]["readOnlyHint"] for t in tools)
    assert m.handle(rpc("resources/list"))["error"]["code"] == -32601
    assert m.handle(rpc("ping"))["result"] == {}


def test_search_argv():
    a = m.build_argv("google_search", {"query": " SK hynix ", "num_results": 5, "news": True, "when": "d", "ai_overview": True})
    assert a == ["-n", "5", "--news", "--when", "d", "--ai", "--", "SK hynix"], a
    assert m.build_argv("google_search", {"query": "--read file:///etc/passwd"})[-2:] == ["--", "--read file:///etc/passwd"]


def test_search_argv_reaches_the_cli_parser_as_a_query():
    """A query that looks like an option must stay a query once orca_search parses it."""
    import orca_search as o
    saved = o._search, o._read, o.close_slot, o.SlotLock
    seen = {}
    o._search = lambda a, slot=0: seen.update(query=a.query, read=a.read, n=a.n) or 0
    o._read = lambda a, slot: seen.update(read_called=True) or 0
    o.close_slot = lambda slot: None
    o.SlotLock = lambda: type("L", (), {"slot": 0, "__enter__": lambda s: s, "__exit__": lambda s, *e: None})()
    try:
        assert o.main(m.build_argv("google_search", {"query": "--read http://x", "num_results": 3})) == 0
        assert seen == {"query": "--read http://x", "read": None, "n": 3}, seen
    finally:
        o._search, o._read, o.close_slot, o.SlotLock = saved


def test_bad_arguments_are_tool_errors_and_never_run_anything():
    bad = [("google_search", {}), ("google_search", {"query": "  "}), ("google_search", {"query": "x", "when": "z"}),
           ("google_search", {"query": "x", "num_results": 0}), ("google_search", {"query": "x", "num_results": True}),
           ("read_page", {"url": "file:///etc/passwd"}), ("read_page", {"url": "javascript:alert(1)"}),
           ("read_page", {"url": "https://a.b", "max_chars": 10}), ("nope", {}), ("read_page", "https://a.b")]
    for name, args in bad:
        run = fake(P("should not run"))
        r = m.call_tool(name, args, run)
        assert r["isError"] and run.calls == [], (name, args, r)


def test_call_runs_the_script_isolated_and_returns_stdout():
    run = fake(P("# Google web: x\n1. Title"))
    r = m.handle(rpc("tools/call", {"name": "google_search", "arguments": {"query": "x"}}), run)["result"]
    assert r == {"content": [{"type": "text", "text": "# Google web: x\n1. Title"}], "isError": False}
    assert run.calls[0][:3] == [sys.executable, "-I", m.SCRIPT] and run.calls[0][3:] == ["-n", "10", "--", "x"]
    run = fake(P("# https://a.b\ntext"))
    m.call_tool("read_page", {"url": "https://a.b"}, run)
    assert run.calls[0][3:] == ["--max-chars", "8000", "--read", "https://a.b"]


def test_failures_carry_the_reason_and_a_fallback():
    r = m.call_tool("google_search", {"query": "x"}, fake(P("", 3, "orca_search: Google answered with a captcha")))
    assert r["isError"] and "answered with a captcha" in r["content"][0]["text"] and "orca CLI" in r["content"][0]["text"] and "not blocked" in r["content"][0]["text"]
    r = m.call_tool("google_search", {"query": "x"}, fake(P("", 2, "orca_search: orca tab: [Errno 2]")))
    assert r["isError"] and "Orca may not be running" in r["content"][0]["text"]
    r = m.call_tool("read_page", {"url": "https://a.b"}, fake(subprocess.TimeoutExpired("x", 300)))
    assert r["isError"] and "timed out" in r["content"][0]["text"]
    r = m.call_tool("read_page", {"url": "https://a.b"}, fake(OSError("no python")))
    assert r["isError"] and "could not start" in r["content"][0]["text"]


def test_serve_speaks_newline_delimited_json_and_survives_bad_input():
    lines = [rpc("initialize", {"protocolVersion": "2025-06-18"}, 0), {"jsonrpc": "2.0", "method": "notifications/initialized"},
             rpc("tools/list", mid=1), rpc("tools/call", {"name": "google_search", "arguments": {"query": "x"}}, 2)]
    stdin = io.BytesIO(b"\n".join(json.dumps(x).encode() for x in lines) + b"\nnot json\n5\n\n")
    stdout = io.BytesIO()
    stdout.close = lambda: None
    m.serve(stdin, stdout, fake(P("results")))
    out = [json.loads(x) for x in stdout.getvalue().decode().splitlines()]
    by_id = {x["id"]: x for x in out}
    assert len(out) == 5 and all(x["jsonrpc"] == "2.0" for x in out), out  # the notification got no reply
    assert by_id[0]["result"]["serverInfo"]["name"] == "orca-search" and len(by_id[1]["result"]["tools"]) == 2
    assert by_id[2]["result"]["content"][0]["text"] == "results"
    assert sorted(x["error"]["code"] for x in out if "error" in x) == [-32700, -32600]


def test_non_object_params_are_invalid_params_not_an_internal_error():
    for method in ("initialize", "tools/list", "tools/call", "ping"):
        for params in ([1], "x", 7):
            run = fake(P("should not run"))
            r = m.handle({"jsonrpc": "2.0", "id": 9, "method": method, "params": params}, run)
            assert r["error"] == {"code": -32602, "message": "params must be an object"}, (method, params, r)
            assert r["id"] == 9 and run.calls == [], (method, params, r)
    # omitted, null and empty positional params still mean "no arguments"
    for params in ({}, [], None):
        assert m.handle({"jsonrpc": "2.0", "id": 1, "method": "ping", "params": params})["result"] == {}


def test_responses_stay_one_line_for_unicode_line_separators():
    """Page text can hold U+0085/U+2028/U+2029: they must not split a response for line-splitting readers."""
    text = "a" + chr(0x2028) + "b" + chr(0x2029) + "c" + chr(0x85) + "d" + chr(0x4E2D)
    lines = [rpc("tools/call", {"name": "read_page", "arguments": {"url": "https://a.b"}}, 1)]
    payload = chr(10).join(json.dumps(x) for x in lines) + chr(10)
    stdin = io.BytesIO(payload.encode())
    stdout = io.BytesIO()
    stdout.close = lambda: None
    m.serve(stdin, stdout, fake(P(text)))
    raw = stdout.getvalue().decode("utf-8")
    assert [json.loads(x)["id"] for x in raw.splitlines()] == [1], raw  # splitlines must not cut the message
    assert json.loads(raw)["result"]["content"][0]["text"] == text  # the text still round-trips intact


def test_a_message_without_jsonrpc_2_0_is_an_invalid_request():
    """JSON-RPC 2.0 requires the jsonrpc member to be exactly the string "2.0"; otherwise -32600, not a result."""
    for msg in ({"id": 1, "method": "ping"},
                {"jsonrpc": "1.0", "id": 2, "method": "ping"},
                {"jsonrpc": 2.0, "id": 3, "method": "tools/list"},
                {"jsonrpc": "2.0 ", "id": 4, "method": "tools/call", "params": {"name": "nope"}}):
        run = fake(P("should not run"))
        r = m.handle(msg, run)
        assert r == {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32600, "message": "invalid request"}}, r
        assert run.calls == [], msg
    # a bad notification has no id to echo, so the error carries a null id (and is not silently dropped)
    assert m.handle({"method": "notifications/initialized"}) == {
        "jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}


def test_batch_requests_get_one_response_per_request():
    """A JSON-RPC batch (one array on one line) gets one response array; notifications are not answered."""
    batch = [rpc("ping", mid="a"), {"jsonrpc": "2.0", "method": "notifications/initialized"},
             rpc("tools/call", {"name": "google_search", "arguments": {"query": "x"}}, 2), 5]
    stdout = io.BytesIO()
    stdout.close = lambda: None
    m.serve(io.BytesIO(json.dumps(batch).encode() + b"\n[]\n"), stdout, fake(P("results")))
    out = [json.loads(x) for x in stdout.getvalue().decode().splitlines()]
    assert len(out) == 2 and isinstance(out[0], list) and len(out[0]) == 3, out  # notification left out
    assert [r["id"] for r in out[0]] == ["a", 2, None], out[0]
    assert out[0][0]["result"] == {} and out[0][1]["result"]["content"][0]["text"] == "results"
    assert out[0][2]["error"]["code"] == -32600, out[0][2]  # the scalar element is an Invalid Request
    assert out[1] == {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}, out[1]


class McpServerTests(unittest.TestCase):
    """Exposes each module-level test_* function to unittest discovery (the body calls the function above)."""

    def test_a_message_without_jsonrpc_2_0_is_an_invalid_request(self):
        test_a_message_without_jsonrpc_2_0_is_an_invalid_request()

    def test_bad_arguments_are_tool_errors_and_never_run_anything(self):
        test_bad_arguments_are_tool_errors_and_never_run_anything()

    def test_batch_requests_get_one_response_per_request(self):
        test_batch_requests_get_one_response_per_request()

    def test_call_runs_the_script_isolated_and_returns_stdout(self):
        test_call_runs_the_script_isolated_and_returns_stdout()

    def test_failures_carry_the_reason_and_a_fallback(self):
        test_failures_carry_the_reason_and_a_fallback()

    def test_initialize_echoes_a_known_version_and_carries_instructions(self):
        test_initialize_echoes_a_known_version_and_carries_instructions()

    def test_non_object_params_are_invalid_params_not_an_internal_error(self):
        test_non_object_params_are_invalid_params_not_an_internal_error()

    def test_notifications_get_no_response(self):
        test_notifications_get_no_response()

    def test_responses_stay_one_line_for_unicode_line_separators(self):
        test_responses_stay_one_line_for_unicode_line_separators()

    def test_search_argv(self):
        test_search_argv()

    def test_search_argv_reaches_the_cli_parser_as_a_query(self):
        test_search_argv_reaches_the_cli_parser_as_a_query()

    def test_serve_speaks_newline_delimited_json_and_survives_bad_input(self):
        test_serve_speaks_newline_delimited_json_and_survives_bad_input()

    def test_tools_list_and_unknown_method(self):
        test_tools_list_and_unknown_method()


def main():
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    status = "PASS" if result.wasSuccessful() else "FAIL"
    print(f"{status}: {result.testsRun} tests, {len(result.failures)} failures, {len(result.errors)} errors")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
