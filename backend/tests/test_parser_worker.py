"""Parser subprocess contract, crash containment, timeout and lifecycle tests."""
import hashlib
import json
import multiprocessing
import queue
import time

import pytest

from app.code_parser.worker import (
    MAX_RESPONSE_BYTES,
    PARSER_VERSION,
    PROTOCOL_VERSION,
    ParserWorkerBudget,
    ParserWorkerClient,
    ParserWorkerFileError,
    ParserWorkerInfrastructureError,
    _worker_response,
)
from app.code_parser.parser import parse_source
import app.code_parser.worker as worker_module

worker_module._NATIVE_PARSE = parse_source


class _PipeState:
    def __init__(self, behavior):
        self.behavior = behavior
        self.messages = queue.Queue()
        self.process = None


class _FakeConnection:
    def __init__(self, state, side):
        self.state, self.side = state, side
        self.buffer = None
        self.closed = False

    def send_bytes(self, data):
        if self.side == "child":
            self.state.messages.put(data)
            return
        if data == b'{"command":"shutdown"}':
            self.state.messages.put(b'{"protocol_version":1,"outcome":"shutdown"}')
            self.state.process.alive = False
            return
        if self.state.behavior == "crash":
            self.state.process.alive = False
            self.state.process.code = 0xC0000005
            self.state.messages.put(None)
        elif self.state.behavior == "timeout":
            return
        elif self.state.behavior == "malformed":
            self.state.messages.put(b"{")
        elif self.state.behavior == "mismatch":
            value = json.loads(data)
            result = _worker_response(value)
            result["source_sha256"] = "0" * 64
            self.state.messages.put(json.dumps(result).encode())
        else:
            result = _worker_response(json.loads(data))
            if self.state.behavior == "old_shape":
                del result["parsed_file"]["constructor_calls"]
            self.state.messages.put(json.dumps(result, separators=(",", ":")).encode())

    def poll(self, timeout=0):
        try:
            self.buffer = self.state.messages.get(timeout=timeout)
            return True
        except queue.Empty:
            return False

    def recv_bytes(self, maxlength=MAX_RESPONSE_BYTES):
        data, self.buffer = self.buffer, None
        if data is None:
            raise EOFError
        if len(data) > maxlength:
            raise OSError("oversized")
        return data

    def close(self):
        self.closed = True


class _FakeProcess:
    next_pid = 1000

    def __init__(self, state, should_fail_start=False):
        self.state = state
        self.should_fail_start = should_fail_start
        self.alive = False
        self.code = None
        self.pid = None
        self.closed = False
        self.terminated = False
        state.process = self

    @property
    def exitcode(self):
        return self.code

    def start(self):
        if self.should_fail_start:
            raise OSError("controlled worker startup failure")
        self.pid = _FakeProcess.next_pid
        _FakeProcess.next_pid += 1
        self.alive = True
        ready = dict(protocol_version=PROTOCOL_VERSION, parser_version=PARSER_VERSION, outcome="ready")
        if self.state.behavior == "legacy":
            ready = dict(protocol_version=1, outcome="ready")
        if self.state.behavior == "old_parser":
            ready["parser_version"] -= 1
        self.state.messages.put(json.dumps(ready).encode())

    def is_alive(self):
        return self.alive

    def join(self, _timeout=None):
        return None

    def terminate(self):
        self.terminated = True
        self.alive = False
        self.code = -15

    def kill(self):
        self.terminate()

    def close(self):
        self.closed = True


class _FakeContext:
    def __init__(self, behaviors):
        self.behaviors = list(behaviors)
        self.states = []
        self.fail_start = False

    def Pipe(self, duplex=True):
        state = _PipeState(self.behaviors.pop(0) if self.behaviors else "normal")
        self.states.append(state)
        return _FakeConnection(state, "parent"), _FakeConnection(state, "child")

    def Process(self, target, args, daemon=True):
        return _FakeProcess(args[0].state, self.fail_start)


def _request(client, path="main.py", source=b"def value():\n    return 1\n", budget=None):
    return client.parse(path, "python", source, hashlib.sha256(source).hexdigest(), PARSER_VERSION,
                        budget or ParserWorkerBudget())


def test_real_spawn_worker_parses_and_shuts_down_cleanly():
    client = ParserWorkerClient()
    started = time.perf_counter()
    result = _request(client)
    elapsed = time.perf_counter() - started
    pid = client._process.pid
    assert result["outcome"] == "parsed"
    assert result["parsed_file"]["symbols"][0]["name"] == "value"
    client._discard(graceful=True)
    assert client._process is None and client._connection is None
    assert pid is not None
    assert all(child.pid != pid for child in multiprocessing.active_children())
    print({"parser_worker_start_and_parse_seconds": round(elapsed, 4), "worker_pid": pid})


def test_real_spawn_worker_returns_syntax_diagnostic_with_one_based_location():
    client = ParserWorkerClient()
    source = b"function f() {}\n}\n"
    result = client.parse("broken.js", "javascript", source, hashlib.sha256(source).hexdigest(), PARSER_VERSION,
                          ParserWorkerBudget())
    assert result["outcome"] == "failed"
    assert result["diagnostic"]["category"] == "syntax_error"
    assert result["diagnostic"]["line"] == 2
    assert result["diagnostic"]["column"] == 1
    client._discard(graceful=True)


def test_parser_exception_is_a_file_failure_without_source_echo(monkeypatch):
    request = {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": "789b5ca9-1da5-4f6a-9a7c-78cbf5ac1f20",
        "relative_path": "main.py",
        "language": "python",
        "source_sha256": hashlib.sha256(b"def value(): pass\n").hexdigest(),
        "parser_version": PARSER_VERSION,
        "source_b64": __import__("base64").b64encode(b"def value(): pass\n").decode("ascii"),
    }
    monkeypatch.setattr(worker_module, "_NATIVE_PARSE", lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("private source context")))
    result = _worker_response(request)
    ParserWorkerClient._validate_response(request, result)
    assert result["outcome"] == "failed"
    assert result["diagnostic"]["category"] == "parser_error"
    assert "private source context" not in str(result)


def test_crashed_worker_is_replaced_and_same_file_retries_once():
    context = _FakeContext(["crash", "normal"])
    client = ParserWorkerClient(context_factory=lambda _method: context)
    budget = ParserWorkerBudget()
    result = _request(client, budget=budget)
    assert result["outcome"] == "parsed"
    assert budget.restarts == 1
    assert len(context.states) == 2
    client._discard(graceful=True)


def test_reproducible_crash_marks_only_file_and_replacement_continues():
    context = _FakeContext(["crash", "crash", "normal"])
    client = ParserWorkerClient(context_factory=lambda _method: context)
    budget = ParserWorkerBudget(maximum=8)
    with pytest.raises(ParserWorkerFileError) as failure:
        _request(client, path="crashes.py", budget=budget)
    assert failure.value.category == "parser_worker_crash"
    result = _request(client, path="valid.py", budget=budget)
    assert result["outcome"] == "parsed"
    assert budget.restarts == 2
    client._discard(graceful=True)


def test_multiple_crashing_files_are_isolated_from_a_later_valid_file():
    context = _FakeContext(["crash", "crash", "crash", "crash", "normal"])
    client = ParserWorkerClient(context_factory=lambda _method: context)
    budget = ParserWorkerBudget(maximum=8)
    for path in ("first.py", "second.py"):
        with pytest.raises(ParserWorkerFileError) as failure:
            _request(client, path=path, budget=budget)
        assert failure.value.category == "parser_worker_crash"
    assert _request(client, path="valid.py", budget=budget)["outcome"] == "parsed"
    assert budget.restarts == 4
    assert len(context.states) == 5
    client._discard(graceful=True)


def test_retry_budget_stops_repeated_crash_loop():
    context = _FakeContext(["crash", "crash", "crash"])
    client = ParserWorkerClient(context_factory=lambda _method: context)
    with pytest.raises(ParserWorkerInfrastructureError, match="restart limit"):
        _request(client, budget=ParserWorkerBudget(maximum=1))
    client._discard()


def test_timeout_is_file_failure_and_process_is_terminated():
    context = _FakeContext(["timeout"])
    client = ParserWorkerClient(request_timeout=0.001, context_factory=lambda _method: context)
    with pytest.raises(ParserWorkerFileError) as failure:
        _request(client)
    assert failure.value.category == "parser_timeout"
    assert context.states[0].process.terminated
    assert context.states[0].process.closed


def test_malformed_and_mismatched_responses_fail_systemically():
    for behavior in ("malformed", "mismatch"):
        context = _FakeContext([behavior])
        client = ParserWorkerClient(context_factory=lambda _method, ctx=context: ctx)
        with pytest.raises(ParserWorkerInfrastructureError, match="invalid response"):
            _request(client)
        assert context.states[0].process.closed


@pytest.mark.parametrize("behavior,reason", [
    ("legacy", "handshake mismatch"),
    ("old_parser", "handshake mismatch"),
    ("old_shape", "parsed_file_contract_mismatch"),
])
def test_version_skew_is_actionable_and_never_a_file_failure(behavior, reason):
    context = _FakeContext([behavior, "normal"])
    client = ParserWorkerClient(context_factory=lambda _method: context)
    with pytest.raises(ParserWorkerInfrastructureError, match=reason) as failure:
        _request(client)
    assert "Restart the backend" in str(failure.value)
    assert context.states[0].process.closed
    assert _request(client)["outcome"] == "parsed"
    client._discard(graceful=True)


def test_worker_startup_failure_is_systemic():
    context = _FakeContext([])
    context.fail_start = True
    client = ParserWorkerClient(context_factory=lambda _method: context)
    with pytest.raises(ParserWorkerInfrastructureError, match="could not start"):
        _request(client)


def test_hash_mismatch_is_rejected_before_worker_start():
    context = _FakeContext(["normal"])
    client = ParserWorkerClient(context_factory=lambda _method: context)
    with pytest.raises(ParserWorkerInfrastructureError, match="source hash"):
        client.parse("main.py", "python", b"def value(): pass\n", "0" * 64, PARSER_VERSION, ParserWorkerBudget())
    assert context.states == []
