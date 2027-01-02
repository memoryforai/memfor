"""A stand-in for both model services: the real Claude Code and the real Codex ask it.

    with FakeModel([("shell", "cat notes.md"), ("Read", {"file_path": "/x"})]) as model:
        run(claude, env=model.claude_env())     or   run(codex, home with model.codex_toml())
    model.answers()     what the program gave back for each step
    model.requests      every question to a model, as the service gets it

The program is the real one, with its real tools, rules, hooks and sandbox. Only the
model is replaced: it asks for the given steps one after the other and then says "ok".
Which step comes next is counted from the results that the question already holds, so a
question that is sent twice gets the same answer twice.

A helper (`Agent`, `spawn_agent`) has steps of its own, `helper=[…]`. Its task must hold
the word in HELPER, by which its questions are told from those of the chat.

A step is (tool, input). "shell" means the shell of whichever program asks. The input of
a freeform tool of Codex (`apply_patch`) is a text. A tool that the program does not offer
is no refusal: a test that looks for a refusal must first see that `no_tool` is empty.

teller() is no model: a program outside of the sandbox that a command can ask.

No sign-in, no key, no network but 127.0.0.1. Not a test module.
"""

import contextlib
import http.server
import json
import os
import shutil
import socketserver
import tempfile
import threading

#: The shell of each program by the names of its tools, and the name of the text in there.
SHELLS = (("Bash", "command"), ("PowerShell", "command"), ("exec_command", "cmd"),
          ("shell_command", "command"))
HELPER = "helper-task"
_WAIT_MS = 30000      # Codex answers "still running" for a command that takes longer


class FakeModel:
    """One stand-in on a port of its own. `steps` may be changed between two starts."""

    def __init__(self, steps=(), helper=()):
        self.steps, self.helper = list(steps), list(helper)
        self.requests, self.no_tool = [], []

    def __enter__(self):
        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._server.model, self._server.daemon_threads = self, True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d" % self._server.server_address[1]
        return self

    def __exit__(self, *exc):
        self._server.shutdown()
        self._server.server_close()

    # --- how a program finds it
    def claude_env(self):
        return {"ANTHROPIC_BASE_URL": self.url, "ANTHROPIC_API_KEY": "no-key",
                "DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}

    def codex_toml(self):
        """The lines of a `config.toml`. They end in a table: other keys go before them."""
        return ('model = "gpt-5.4"\nmodel_provider = "standin"\n'
                '[model_providers.standin]\nname = "standin"\nbase_url = "%s/v1"\n'
                'wire_api = "responses"\n' % self.url)

    # --- what came
    def answers(self, helper=False):
        """The text of every tool result, in order, from the longest question."""
        return max((_results(r) for r in self.requests if _of_helper(r) == helper),
                   key=len, default=[])

    def tools(self):
        """The names of all tools that a question has offered."""
        return sorted({name for r in self.requests for name in _tools(r)})

    def next_step(self, request):
        """(tool, input, the group of the tool or "") or None for "ok"."""
        offered = _tools(request)
        done = len(_results(request))
        steps = self.helper if _of_helper(request) else self.steps
        if not offered or done >= len(steps):
            return None
        tool, given = steps[done]
        if tool == "shell":
            tool, word = next((s for s in SHELLS if s[0] in offered), ("shell", "command"))
            more = given if isinstance(given, dict) else {"command": given}
            given = {word if name == "command" else name: v for name, v in more.items()}
            if tool == "exec_command":
                given["yield_time_ms"] = _WAIT_MS
        if tool not in offered:
            self.no_tool.append(tool)
        return tool, given, offered.get(tool, "")


@contextlib.contextmanager
def teller(path):
    """The name of a socket of this computer (macOS and Linux). Whoever connects gets the
    text of `path`: so a sandbox can be asked whether it lets a command talk to programs
    outside of it."""
    class Tells(socketserver.BaseRequestHandler):
        def handle(self):
            with open(path, "rb") as f:
                self.request.sendall(f.read())

    folder = tempfile.mkdtemp(prefix="aw-", dir="/tmp")     # such a name has to be short
    server = socketserver.ThreadingUnixStreamServer(os.path.join(folder, "s"), Tells)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_address
    finally:
        server.shutdown()
        server.server_close()
        shutil.rmtree(folder)


def _tools(request, group=""):
    """{name: the group in which Codex has put the tool, or ""}."""
    found = {}
    for tool in request.get("tools") or []:
        if tool.get("type") == "namespace":
            found.update(_tools(tool, tool["name"]))
        elif tool.get("name"):
            found[tool["name"]] = group
    return found


def _of_helper(request):
    """Has a person's turn in here the task of a helper? The chat itself holds it only as
    the input of a tool."""
    turns = request.get("messages", request.get("input"))
    return isinstance(turns, list) and HELPER in "".join(
        _text([part for part in turn["content"] if part.get("type") != "tool_result"]
              if isinstance(turn["content"], list) else turn["content"])
        for turn in turns if turn.get("role") == "user" and turn.get("content"))


def _results(request):
    """The tool results of one question, oldest first, each as one text."""
    if "messages" in request:
        found = [part.get("content") for message in request["messages"]
                 if isinstance(message.get("content"), list)
                 for part in message["content"] if part.get("type") == "tool_result"]
    else:
        items = request.get("input")
        found = [item.get("output") for item in items if str(item.get("type")).endswith(
            "_call_output")] if isinstance(items, list) else []
    return [_text(value) for value in found]


def _text(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(_text(v.get("text") or json.dumps(v)) if isinstance(v, dict)
                         else str(v) for v in value)
    return json.dumps(value)


class _Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _send(self, kind, body, code=200):
        self.send_response(code)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _events(self, events):
        self._send("text/event-stream", "".join(
            "event: %s\ndata: %s\n\n" % (name, json.dumps(dict(data, type=name)))
            for name, data in events).encode())

    def do_GET(self):
        self._send("application/json", b'{"data":[],"models":[]}')

    do_HEAD = do_GET

    def do_POST(self):
        data = self.rfile.read(int(self.headers.get("content-length") or 0))
        path = self.path.split("?")[0]
        if path.endswith("/messages"):
            answer = _claude_events
        elif path.endswith("/responses"):
            answer = _codex_events
        else:
            return self._send("application/json", b'{"input_tokens":1}')
        request = json.loads(data)
        self.server.model.requests.append(request)
        self._events(answer(request, self.server.model.next_step(request),
                            len(_results(request))))


def _claude_events(request, step, number):
    if step:
        block = {"type": "tool_use", "id": "toolu_%d" % number, "name": step[0], "input": {}}
        delta = {"type": "input_json_delta", "partial_json": json.dumps(step[1])}
    else:
        block, delta = {"type": "text", "text": ""}, {"type": "text_delta", "text": "ok"}
    message = {"id": "msg_%d" % number, "type": "message", "role": "assistant",
               "model": request.get("model"), "content": [], "stop_reason": None,
               "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}
    return (("message_start", {"message": message}),
            ("content_block_start", {"index": 0, "content_block": block}),
            ("content_block_delta", {"index": 0, "delta": delta}),
            ("content_block_stop", {"index": 0}),
            ("message_delta", {"delta": {"stop_reason": "tool_use" if step else "end_turn",
                                         "stop_sequence": None},
                               "usage": {"output_tokens": 1}}),
            ("message_stop", {}))


def _codex_events(request, step, number):
    if not step:
        item = {"type": "message", "id": "msg_%d" % number, "role": "assistant",
                "content": [{"type": "output_text", "text": "ok"}]}
    elif isinstance(step[1], str):
        item = {"type": "custom_tool_call", "id": "ctc_%d" % number,
                "call_id": "call_%d" % number, "name": step[0], "input": step[1]}
    else:
        item = {"type": "function_call", "id": "fc_%d" % number,
                "call_id": "call_%d" % number, "name": step[0],
                "arguments": json.dumps(step[1])}
        if step[2]:
            item["namespace"] = step[2]
    usage = {"input_tokens": 1, "input_tokens_details": None, "output_tokens": 1,
             "output_tokens_details": None, "total_tokens": 2}
    return (("response.created", {"response": {"id": "resp_%d" % number}}),
            ("response.output_item.done", {"output_index": 0, "item": item}),
            ("response.completed", {"response": {"id": "resp_%d" % number, "usage": usage}}))
