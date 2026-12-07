"""Records a qwen-build run as a chat that bonsai-chat can show, live.

Recorder writes the chat file (one chat per project and day). Proxy sits between aider and the
llama-server: it passes every request on, streams the answer and gives the Recorder the spec, the
test output sent back, Qwen's thinking and its reply as they arrive. aider gets the same plain
(not streamed) answer it would have had. A recording problem never stops a build.

Usage (qwen-build does this):
    log = Recorder("battleship", "public/js/sea.js")
    proxy = Proxy("http://127.0.0.1:8081", log, spec)     # point aider at proxy.url + "/v1"
    ...
    proxy.close(); log.result("lint: clean")

QWEN_BUILD_LOG=0 turns it off. QWEN_BUILD_CHATS=DIR writes the chats somewhere else.
"""
import fcntl
import http.client
import json
import os
import re
import select
import socket
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

CHATS = "~/.local/share/bonsai-chat/chats"
FLUSH_SECONDS = 2.0
MAX_TEXT = 150000       # of one message
MAX_CHAT = 1500000      # of one chat file; the oldest messages go first


def enabled():
    return os.environ.get("QWEN_BUILD_LOG", "1") != "0" and os.path.isdir(chats_dir())


def chats_dir():
    return os.path.expanduser(os.environ.get("QWEN_BUILD_CHATS") or CHATS)


def fenced(text):
    """Plain output (tests, compilers) as a code block."""
    return "```\n" + re.sub(r"(?m)^```", " ```", text.strip("\n")) + "\n```"


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass
    return True


class Recorder:
    """Appends one run's messages to the project's chat of the day."""

    def __init__(self, project, label, now=time.time, show=None):
        self.now = now
        self.label = label
        self.show = show        # shown for the first prompt, instead of all of it (fixed rules and so on)
        started = time.localtime(now())
        slug = re.sub(r"[^A-Za-z0-9_-]+", "-", project).strip("-")[:40] or "project"
        self.id = f"build-{slug}-{time.strftime('%Y%m%d', started)}"
        self.title = f"Build: {project}, {time.strftime('%b', started)} {started.tm_mday}"
        self.path = os.path.join(chats_dir(), self.id + ".json")
        self.run = f"{os.getpid()}-{int(now() * 1000)}"
        self.count = 0
        self.sent = None        # the last text sent to Qwen
        self.closed = False
        self.suffix = ""        # what aider adds after every prompt

    # ---- what happened

    def prompt(self, text, spec=None):
        """The text aider sends. The first one is the spec; the later ones are test or lint output."""
        if self.sent is None:
            if spec and text.startswith(spec.rstrip()):
                self.suffix = text[len(spec.rstrip()):].strip()
            elif spec:
                self.suffix = ""
        if self.suffix and text.rstrip().endswith(self.suffix):
            text = text.rstrip()[:-len(self.suffix)].rstrip()
        if text == self.sent:
            return              # aider asks again after a network error
        first = self.sent is None
        self.sent = text
        if first:
            self.put(self.key(), "user", "Claude", f"**{self.label}**\n\n{self.show or text}")
        else:
            self.put(self.key(), "user", "Checks", fenced(text))

    def key(self):
        self.count += 1
        return f"{self.run}-{self.count}"

    def reply(self, key, content, thinking, live):
        self.put(key, "assistant", "Qwen", content, thinking=thinking, live=live)

    def result(self, text):
        """The run is over: nothing of it is being written any more."""
        self.closed = True
        if text.strip():
            self.put(self.key(), "user", "Result", fenced(text))

    # ---- the file

    def put(self, key, role, who, content, thinking="", live=False):
        """Adds the message, or replaces the one with the same key. Never raises."""
        try:
            self._put(key, role, who, content, thinking, live)
        except Exception:
            pass

    def _put(self, key, role, who, content, thinking, live):
        ms = int(self.now() * 1000)
        msg = {"role": role, "from": who, "content": cut(content), "key": key, "ts": ms}
        if thinking:
            msg["thinking"] = cut(thinking)
        if live and not self.closed:
            msg["live"] = True
        with open(os.path.join(tempfile.gettempdir(), f"qwen-build-chat-{os.getuid()}.lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            chat = self._load(ms)
            messages = chat["messages"]
            for m in messages:          # a run that was killed leaves its reply marked as being written
                owner = str(m.get("key", "0"))
                if m.get("live") and (self.closed and owner.startswith(self.run + "-") or not alive(int(owner.split("-")[0]))):
                    del m["live"]
            at = next((i for i, m in enumerate(messages) if m.get("key") == key), None)
            if at is None:
                messages.append(msg)
            else:
                msg["ts"] = messages[at].get("ts", ms)
                messages[at] = msg
            chat["updated"] = ms
            size = [len(m["content"]) + len(m.get("thinking", "")) for m in messages]
            while sum(size) > MAX_CHAT and len(messages) > 1:
                messages.pop(0)
                size.pop(0)
            self._save(chat)

    def _load(self, ms):
        try:
            with open(self.path, encoding="utf-8") as f:
                chat = json.load(f)
            if chat["id"] == self.id and isinstance(chat["messages"], list):
                return chat
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return {"id": self.id, "title": self.title, "kind": "build", "created": ms, "updated": ms, "messages": []}

    def _save(self, chat):
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.path), prefix=".build-")   # made 0600
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(chat, f)
            os.replace(tmp, self.path)
        except BaseException:
            os.unlink(tmp)
            raise


def housekeeping(req):
    """True for aider's own request to summarize its history, which is not part of the conversation."""
    return any(m.get("role") == "system" and str(m.get("content")).startswith("*Briefly* summarize")
               for m in req.get("messages") or [])


def cut(text):
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "\n(cut)"


class Proxy:
    """A local HTTP server that forwards to upstream and records the chat completions."""

    def __init__(self, upstream, recorder, spec=None):
        u = urlsplit(upstream)
        outer = self
        self.recorder, self.spec = recorder, spec

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_GET(self):
                self.forward(None)

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                try:
                    req = json.loads(body)
                except ValueError:
                    req = None
                plain = (not self.path.split("?")[0].endswith("/chat/completions") or not isinstance(req, dict)
                         or req.get("stream") or req.get("tools"))
                if plain or housekeeping(req):
                    self.forward(body)
                else:
                    self.complete(req)

            def ask(self, body):
                up = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=3600)
                headers = {k: self.headers[k] for k in ("Authorization", "Content-Type", "Accept") if self.headers.get(k)}
                up.request(self.command, self.path, body=body, headers=headers)
                return up, up.getresponse()

            def answer(self, status, body, ctype="application/json"):
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def problem(self, status, text):
                self.answer(status, json.dumps({"error": {"message": text, "type": "server_error", "code": status}}).encode())

            def forward(self, body):
                try:
                    up, r = self.ask(body)
                    data = r.read()
                    up.close()
                except (OSError, http.client.HTTPException) as exc:
                    return self.problem(502, f"model server: {exc}")
                self.answer(r.status, data, r.getheader("Content-Type") or "application/json")

            def gone(self):
                """True when aider has hung up, so the model must not go on writing for nobody."""
                try:
                    ready, _, _ = select.select([self.connection], [], [], 0)
                    return bool(ready) and self.connection.recv(1, socket.MSG_PEEK) == b""
                except OSError:
                    return True

            def complete(self, req):
                log = outer.recorder
                try:
                    users = [m["content"] for m in req["messages"] if m["role"] == "user" and isinstance(m["content"], str)]
                    log.prompt(users[-1], outer.spec)
                except Exception:
                    pass
                key = log.key()
                body = json.dumps(dict(req, stream=True, stream_options={"include_usage": True})).encode()
                text, think, finish, usage, head = [], [], None, None, {}
                up = None
                try:
                    up, r = self.ask(body)
                    if r.status != 200:
                        data = r.read()
                        log.reply(key, f"(error {r.status} from the model server)", "", False)
                        return self.answer(r.status, data, r.getheader("Content-Type") or "application/json")
                    log.reply(key, "", "", True)
                    flushed = time.monotonic()
                    while True:
                        line = r.readline()
                        if not line:
                            break
                        if self.gone():
                            self.close_connection = True
                            log.reply(key, "".join(text) + "\n\n(stopped)", "".join(think), False)
                            return None
                        name, _, data = line.decode("utf-8", "replace").strip().partition(":")
                        data = data.strip()
                        if name not in ("data", "error") or data == "[DONE]":
                            continue
                        chunk = json.loads(data)
                        if name == "error" or "error" in chunk:
                            raise ValueError(json.dumps(chunk.get("error", chunk)))
                        head = head or {k: chunk[k] for k in ("id", "created", "model") if k in chunk}
                        usage = chunk.get("usage") or usage
                        for c in chunk.get("choices") or []:
                            d = c.get("delta") or {}
                            think.append(d.get("reasoning_content") or "")
                            text.append(d.get("content") or "")
                            finish = c.get("finish_reason") or finish
                        if time.monotonic() - flushed >= FLUSH_SECONDS:
                            log.reply(key, "".join(text), "".join(think), True)
                            flushed = time.monotonic()
                    if finish is None:
                        raise ValueError("the answer ended early")
                except (OSError, http.client.HTTPException, ValueError) as exc:
                    log.reply(key, "".join(text) + f"\n\n(error: {exc})", "".join(think), False)
                    return self.problem(502, f"model server: {exc}")
                finally:
                    if up:
                        up.close()
                content, thinking = "".join(text), "".join(think)
                note = "\n\n(cut off: reached the length limit)" if finish == "length" else ""
                log.reply(key, (content + note) or "(no reply)", thinking, False)
                message = {"role": "assistant", "content": content}
                if thinking:
                    message["reasoning_content"] = thinking
                out = dict(head, object="chat.completion", choices=[{"index": 0, "message": message, "finish_reason": finish}])
                if usage:
                    out["usage"] = usage
                return self.answer(200, json.dumps(out).encode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        # block_on_close would wait for a request still being answered
        self.server.block_on_close = False
        self.server.server_close()
