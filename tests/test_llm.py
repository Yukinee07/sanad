"""The optional Claude summary, run through the real SDK against a stand-in server.

What matters most: a quotation that is not in the source never reaches a reader.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import anthropic
import pytest

from app import llm

SOURCES = [
    {"slug": "bukhari:1", "label": "Sahih al-Bukhari 1", "grade": "Sahih", "tier": 1, "narrator": "Narrated 'Umar bin Al-Khattab:",
     "en": "I heard Allah's Messenger (\ufdfa) saying, \"The reward of deeds depends upon the intentions and every person will get the reward according to what he has intended.\""},
    {"slug": "ibnmajah:4102", "label": "Sunan Ibn Majah 4102", "grade": "Scholars differ", "tier": 3, "narrator": "", "en": "Be indifferent towards this world, and Allah will love you."},
]


def reply(points, answered=True, stop="end_turn"):
    text = json.dumps({"answered": answered, "points": points})
    msg = {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "content": [], "stop_reason": None, "stop_sequence": None,
           "usage": {"input_tokens": 10, "output_tokens": 1}}
    ev = [
        ("message_start", {"type": "message_start", "message": msg}),
        ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}}),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        ("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 50}}),
        ("message_stop", {"type": "message_stop"}),
    ]
    return "".join(f"event: {n}\ndata: {json.dumps(d)}\n\n" for n, d in ev).encode()


@pytest.fixture
def claude():
    class Handler(BaseHTTPRequestHandler):
        body, status, seen = b"", 200, {}

        def do_POST(self):
            Handler.seen = {"path": self.path, "headers": dict(self.headers), "json": json.loads(self.rfile.read(int(self.headers["Content-Length"])))}
            self.send_response(Handler.status)
            self.send_header("Content-Type", "text/event-stream" if Handler.status == 200 else "application/json")
            self.end_headers()
            self.wfile.write(Handler.body)

        def log_message(self, *_):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    client = anthropic.Anthropic(api_key="test", base_url=f"http://127.0.0.1:{srv.server_port}", max_retries=0)
    yield Handler, client
    srv.shutdown()


GOOD = {"statement": "Deeds are rewarded by intention.", "narration": 1, "quotation": "The reward of deeds depends upon the intentions"}


def test_a_true_quotation_is_kept_and_placed(claude):
    server, client = claude
    server.body = reply([GOOD])
    r = llm.summarise("do intentions matter?", SOURCES, client)
    assert r["ok"] and r["answered"] and r["dropped"] == 0
    p = r["points"][0]
    assert SOURCES[0]["en"][p["start"] : p["end"]] == p["quote"] and p["slug"] == "bukhari:1"


def test_the_request_is_shaped_as_intended(claude):
    server, client = claude
    server.body = reply([GOOD])
    llm.summarise("do intentions matter?", SOURCES, client)
    j = server.seen["json"]
    assert j["model"] == "claude-opus-5-6" and j["stream"] is True and j["fallbacks"] == "default"
    assert j["output_config"]["effort"] == "medium" and j["output_config"]["format"]["type"] == "json_schema"
    assert "server-side-fallback-2026-07-01" in {k.lower(): v for k, v in server.seen["headers"].items()}["anthropic-beta"]
    said = json.dumps(j["messages"], ensure_ascii=False)
    assert "[1] Sahih al-Bukhari 1 (grading: Sahih)" in said and "do intentions matter?" in said


@pytest.mark.parametrize(
    "bad",
    [
        {**GOOD, "quotation": "The reward of actions depends upon the intentions"},  # one word changed
        {**GOOD, "quotation": "Actions are but by intentions, and faith is seventy branches"},  # invented
        {**GOOD, "narration": 2},  # true words, wrong narration
        {**GOOD, "narration": 9},  # no such narration
        {**GOOD, "quotation": "deeds"},  # too short to check anything
        {**GOOD, "statement": "  "},
    ],
)
def test_anything_unsupported_is_dropped(claude, bad):
    server, client = claude
    server.body = reply([bad, GOOD])
    r = llm.summarise("q", SOURCES, client)
    assert [p["statement"] for p in r["points"]] == [GOOD["statement"]] and r["dropped"] == 1
    server.body = reply([bad])
    r = llm.summarise("q", SOURCES, client)
    assert r["points"] == [] and r["answered"] is False


def test_no_answer_is_passed_on_as_no_answer(claude):
    server, client = claude
    server.body = reply([], answered=False)
    r = llm.summarise("q", SOURCES, client)
    assert r["ok"] and not r["answered"] and r["points"] == []


@pytest.mark.parametrize("stop", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_an_unfinished_reply_is_never_shown(claude, stop):
    server, client = claude
    server.body = reply([GOOD], stop=stop)
    assert llm.summarise("q", SOURCES, client)["ok"] is False


@pytest.mark.parametrize("status,word", [(401, "credentials"), (429, "too many"), (500, "500")])
def test_errors_are_explained(claude, status, word):
    server, client = claude
    server.status, server.body = status, json.dumps({"type": "error", "error": {"type": "x", "message": "m"}}).encode()
    try:
        r = llm.summarise("q", SOURCES, client)
    finally:
        server.status = 200
    assert r["ok"] is False and word in r["error"]


def test_it_is_off_unless_switched_on(monkeypatch):
    monkeypatch.delenv("HADITH_LLM", raising=False)
    assert llm.enabled() is False
    monkeypatch.setenv("HADITH_LLM", "on")
    assert llm.enabled() is True
