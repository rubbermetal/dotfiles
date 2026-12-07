"""Tests for the chat record of a qwen-build run (.local/share/qwen-build/buildlog.py)."""
import http.client
import json
import os
import socket
import stat
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".local", "share", "qwen-build"))
import buildlog

SPEC = "Write a.js.\nOne function.\n"
TAIL = "\n\nTo suggest changes you MUST return the entire file."


class Model:
    """A fake llama-server: answers each completion with the next list of SSE lines."""

    def __init__(self):
        self.answers, self.requests, self.gate, self.hung_up = [], [], None, threading.Event()
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200); self.end_headers(); self.wfile.write(b'{"data":[]}')

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append((self.path, body, self.headers.get("Authorization")))
                status, lines = outer.answers.pop(0)
                self.send_response(status); self.send_header("Content-Type", "application/json"); self.end_headers()
                try:
                    for line in lines:
                        self.wfile.write(line.encode()); self.wfile.flush()
                        if outer.gate and "PAUSE" in line:
                            while not outer.gate.wait(0.05):
                                self.wfile.write(b": ping\n\n"); self.wfile.flush()
                except OSError:
                    outer.hung_up.set()

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"


def sse(delta=None, finish=None, **more):
    c = {"id": "x1", "created": 5, "model": "qwen", "choices": [{"index": 0, "delta": delta or {}, "finish_reason": finish}], **more}
    return "data: " + json.dumps(c) + "\n\n"


def good(reply, thinking=""):
    out = [sse({"reasoning_content": thinking})] if thinking else []
    return 200, out + [sse({"content": p}) for p in (reply[:3], reply[3:])] + [
        sse(finish="stop"), "data: " + json.dumps({"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 9}}) + "\n\n", "data: [DONE]\n\n"]


@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.setenv("QWEN_BUILD_CHATS", str(tmp_path))
    model = Model()
    log = buildlog.Recorder("battle.ship", "public/a.js")
    proxy = buildlog.Proxy(model.url, log, SPEC)
    yield model, log, proxy
    proxy.close()
    model.server.shutdown(); model.server.server_close()


def ask(proxy, *users):
    c = http.client.HTTPConnection(proxy.url.split("//")[1], timeout=10)
    msgs = [{"role": "system", "content": "sys"}] + [{"role": "user", "content": u} for u in users]
    c.request("POST", "/v1/chat/completions", json.dumps({"model": "bonsai", "messages": msgs, "temperature": 0.1}),
              {"Content-Type": "application/json", "Authorization": "Bearer k"})
    r = c.getresponse()
    data = json.loads(r.read())
    c.close()
    return r.status, data


def chat(log):
    with open(log.path) as f:
        return json.load(f)


def test_aider_gets_an_ordinary_answer(rig):
    model, log, proxy = rig
    model.answers = [good("hello there", "hmm")]
    status, d = ask(proxy, SPEC.rstrip() + TAIL)
    assert status == 200
    assert d["choices"] == [{"index": 0, "message": {"role": "assistant", "content": "hello there", "reasoning_content": "hmm"}, "finish_reason": "stop"}]
    assert d["usage"] == {"prompt_tokens": 7, "completion_tokens": 9} and d["id"] == "x1" and d["object"] == "chat.completion"
    path, body, auth = model.requests[0]
    assert path == "/v1/chat/completions" and auth == "Bearer k" and body["temperature"] == 0.1 and body["stream"] is True


def test_the_conversation_is_saved_for_bonsai_chat(rig):
    model, log, proxy = rig
    model.answers = [good("first try", "hmm"), good("second try")]
    ask(proxy, SPEC.rstrip() + TAIL)
    ask(proxy, SPEC, "1 test failed\n```\nboom" + TAIL)
    log.result("tests: 4 passed")
    c = chat(log)
    assert c["id"] == log.id and c["id"].startswith("build-battle-ship-") and c["kind"] == "build" and c["title"].startswith("Build: battle.ship, ")
    assert isinstance(c["created"], int) and isinstance(c["updated"], int)
    assert [(m["role"], m["from"]) for m in c["messages"]] == [("user", "Claude"), ("assistant", "Qwen"), ("user", "Checks"), ("assistant", "Qwen"), ("user", "Result")]
    texts = [m["content"] for m in c["messages"]]
    assert texts[0] == "**public/a.js**\n\n" + SPEC.rstrip(), "aider's own closing instructions are left out"
    assert texts[1] == "first try" and c["messages"][1]["thinking"] == "hmm"
    assert texts[2] == "```\n1 test failed\n ```\nboom\n```", "a fence in the output must not end the block"
    assert texts[4] == "```\ntests: 4 passed\n```"
    assert not any(m.get("live") for m in c["messages"])
    assert stat.S_IMODE(os.stat(log.path).st_mode) == 0o600
    assert [n for n in os.listdir(os.path.dirname(log.path)) if n.startswith(".")] == []


def test_the_reply_shows_while_it_is_written(rig, monkeypatch):
    model, log, proxy = rig
    monkeypatch.setattr(buildlog, "FLUSH_SECONDS", 0)
    model.gate = threading.Event()
    status, lines = good("ok")
    model.answers = [(status, [sse({"reasoning_content": "PAUSE here"})] + lines)]
    t = threading.Thread(target=ask, args=(proxy, SPEC)); t.start()
    end = time.time() + 5
    while time.time() < end:
        m = chat(log)["messages"][-1] if os.path.exists(log.path) else {}
        if m.get("thinking"):
            break
        time.sleep(0.02)
    assert m["live"] is True and m["thinking"] == "PAUSE here" and m["content"] == ""
    model.gate.set(); t.join(5)
    m = chat(log)["messages"][-1]
    assert "live" not in m and m["content"] == "ok" and len(chat(log)["messages"]) == 2


def test_when_aider_hangs_up_the_model_is_stopped(rig):
    model, log, proxy = rig
    model.gate = threading.Event()
    model.answers = [(200, [sse({"content": "PAUSE"})])]
    host, port = proxy.url.split("//")[1].split(":")
    s = socket.create_connection((host, int(port)))
    body = json.dumps({"messages": [{"role": "user", "content": SPEC}]}).encode()
    s.sendall(b"POST /v1/chat/completions HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
    end = time.time() + 5
    while not model.requests and time.time() < end:
        time.sleep(0.02)
    s.close()
    assert model.hung_up.wait(5)
    end = time.time() + 5
    while chat(log)["messages"][-1].get("live") and time.time() < end:
        time.sleep(0.02)
    assert chat(log)["messages"][-1]["content"].endswith("(stopped)")


@pytest.mark.parametrize("answer, status, says", [
    ((500, ['{"error":{"message":"full"}}']), 500, "(error 500 from the model server)"),
    ((200, [sse({"content": "half"})]), 502, "half\n\n(error: the answer ended early)"),
    ((200, [sse({"content": "half"}), 'data: {"error":{"message":"oops"}}\n\n']), 502, 'oops'),
    ((200, ['error: {"message":"oops"}\n\n']), 502, 'oops'),
])
def test_model_errors_reach_aider_and_the_chat(rig, answer, status, says):
    model, log, proxy = rig
    model.answers = [answer]
    got, d = ask(proxy, SPEC)
    assert got == status and "error" in d
    m = chat(log)["messages"][-1]
    assert says in m["content"] and "live" not in m


def test_the_fixed_rules_need_not_be_shown(rig):
    model, log, proxy = rig
    log.show = "One function."
    model.answers = [good("a"), good("b")]
    ask(proxy, SPEC.rstrip() + TAIL); ask(proxy, "boom" + TAIL)
    assert [m["content"] for m in chat(log)["messages"]] == ["**public/a.js**\n\nOne function.", "a", "```\nboom\n```", "b"]


def test_a_retry_of_the_same_prompt_is_shown_once(rig):
    model, log, proxy = rig
    model.answers = [(500, ["{}"]), good("fine")]
    ask(proxy, SPEC + TAIL); ask(proxy, SPEC + TAIL)
    assert [m["from"] for m in chat(log)["messages"]] == ["Claude", "Qwen", "Qwen"]


def test_server_down_is_an_error_not_a_hang(rig):
    model, log, proxy = rig
    model.server.shutdown(); model.server.server_close()
    assert ask(proxy, SPEC)[0] == 502


def test_aiders_history_summaries_are_not_shown(rig):
    model, log, proxy = rig
    model.answers = [(200, ['{"choices":[{"message":{"content":"sum"}}]}'])]
    c = http.client.HTTPConnection(proxy.url.split("//")[1], timeout=5)
    c.request("POST", "/v1/chat/completions", json.dumps({"messages": [
        {"role": "system", "content": "*Briefly* summarize this partial conversation about programming.\nMore."}, {"role": "user", "content": "# USER\nhi"}]}))
    assert json.loads(c.getresponse().read())["choices"][0]["message"]["content"] == "sum"
    assert "stream" not in model.requests[0][1] and not os.path.exists(log.path)


def test_other_requests_pass_through(rig):
    model, log, proxy = rig
    c = http.client.HTTPConnection(proxy.url.split("//")[1], timeout=5)
    c.request("GET", "/v1/models")
    assert c.getresponse().read() == b'{"data":[]}'
    assert not os.path.exists(log.path)


def test_a_recording_problem_never_stops_the_build(rig, monkeypatch):
    model, log, proxy = rig
    log.path = "/nonexistent/x.json"
    model.answers = [good("hello")]
    assert ask(proxy, SPEC)[1]["choices"][0]["message"]["content"] == "hello"


def test_a_later_run_adds_to_the_same_chat_and_clears_what_a_killed_run_left(rig):
    model, log, proxy = rig
    log.put("999999999-1-1", "assistant", "Qwen", "half", live=True)
    log.put(log.key(), "assistant", "Qwen", "mine", live=True)
    other = buildlog.Recorder("battle.ship", "b.js")
    other.prompt("Write b.js.")
    ms = chat(log)["messages"]
    assert other.path == log.path and [m["content"] for m in ms] == ["half", "mine", "**b.js**\n\nWrite b.js."]
    assert "live" not in ms[0] and ms[1]["live"] is True


def test_the_end_of_a_run_ends_its_reply(rig):
    model, log, proxy = rig
    k = log.key()
    log.reply(k, "half", "", True)
    log.result("aider TIMED OUT")
    log.reply(k, "half more", "", True)
    assert [m.get("live") for m in chat(log)["messages"]] == [None, None]


def test_a_huge_chat_drops_its_oldest_messages(rig, monkeypatch):
    model, log, proxy = rig
    monkeypatch.setattr(buildlog, "MAX_CHAT", 100)
    for i in range(5):
        log.put(log.key(), "user", "Result", str(i) * 40)
    assert [m["content"][0] for m in chat(log)["messages"]] == ["3", "4"]


def test_off_switch_and_no_bonsai_chat(tmp_path, monkeypatch):
    monkeypatch.setenv("QWEN_BUILD_CHATS", str(tmp_path / "none"))
    assert not buildlog.enabled()
    monkeypatch.setenv("QWEN_BUILD_CHATS", str(tmp_path))
    assert buildlog.enabled()
    monkeypatch.setenv("QWEN_BUILD_LOG", "0")
    assert not buildlog.enabled()
