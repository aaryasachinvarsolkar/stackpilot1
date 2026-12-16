"""Fault-contained Tree-sitter worker protocol.

Only JSON crosses the pipe. The coordinator owns hashes, IDs, persistence, and
publication; this child owns all native parser and AST operations.
"""
from __future__ import annotations

import atexit
import base64
import ctypes
import faulthandler
import hashlib
import json
import multiprocessing
import os
import sys
import threading
import time
import uuid
from dataclasses import asdict
from pathlib import PurePosixPath
from typing import Any

from app.code_parser.languages.registry import detect_language

from app.code_parser.models import PARSER_VERSION

PROTOCOL_VERSION = 2
_READY = {"protocol_version": PROTOCOL_VERSION, "parser_version": PARSER_VERSION, "outcome": "ready"}
_RESTART = "Restart the backend with matching coordinator and worker code, then retry indexing."
MAX_SOURCE_BYTES = 512 * 1024
MAX_REQUEST_BYTES = 1024 * 1024
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
PARSER_TIMEOUT_SECONDS = 30.0
WORKER_START_TIMEOUT_SECONDS = 10.0
WORKER_SHUTDOWN_SECONDS = 2.0
MAX_WORKER_RESTARTS_PER_INDEX = 16
_VALID_LANGUAGES = frozenset({"python", "javascript", "typescript", "tsx", "go"})
_NATIVE_PARSE = None


class ParserWorkerError(RuntimeError):
    """Base class for worker failures safe to expose as bounded diagnostics."""


class ParserWorkerFileError(ParserWorkerError):
    """A request-specific parser failure; the caller may mark only this file failed."""

    def __init__(self, category: str, message: str):
        super().__init__(message)
        self.category = category
        self.message = message


class ParserWorkerInfrastructureError(ParserWorkerError):
    """A systemic worker/protocol failure; the current index transaction must fail."""


def _validate_request(request: Any) -> tuple[str, bytes]:
    required = {
        "protocol_version", "request_id", "relative_path", "language",
        "source_sha256", "parser_version", "source_b64",
    }
    if not isinstance(request, dict) or set(request) != required:
        raise ValueError("invalid_request_shape")
    if request["protocol_version"] != PROTOCOL_VERSION:
        raise ValueError("protocol_version_mismatch")
    try:
        uuid.UUID(request["request_id"])
    except (ValueError, TypeError, AttributeError):
        raise ValueError("invalid_request_id") from None
    relative = request["relative_path"]
    if (not isinstance(relative, str) or not relative or "\\" in relative
            or PurePosixPath(relative).is_absolute() or ".." in PurePosixPath(relative).parts):
        raise ValueError("invalid_relative_path")
    language = request["language"]
    if language not in _VALID_LANGUAGES or detect_language(relative) != language:
        raise ValueError("language_path_mismatch")
    digest = request["source_sha256"]
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("invalid_source_hash")
    if type(request["parser_version"]) is not int or request["parser_version"] != PARSER_VERSION:
        raise ValueError("invalid_parser_version")
    encoded = request["source_b64"]
    if not isinstance(encoded, str) or len(encoded) > ((MAX_SOURCE_BYTES + 2) // 3) * 4:
        raise ValueError("source_limit")
    try:
        source = base64.b64decode(encoded, validate=True)
    except (ValueError, base64.binascii.Error):
        raise ValueError("invalid_source_encoding") from None
    if len(source) > MAX_SOURCE_BYTES or hashlib.sha256(source).hexdigest() != digest:
        raise ValueError("source_hash_mismatch")
    return language, source


def _worker_response(request: dict) -> dict:
    language, source = _validate_request(request)
    path = request["relative_path"]
    common = {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": request["request_id"],
        "relative_path": path,
        "language": language,
        "source_sha256": request["source_sha256"],
        "parser_version": PARSER_VERSION,
    }
    try:
        parsed = _NATIVE_PARSE(source, path, language=language)
    except Exception:
        # Ordinary parser/extractor exceptions are attributable to this file.
        # Native process termination is observed separately by the coordinator.
        return {
            **common, "outcome": "failed", "parsed_file": None,
            "diagnostic": {
                "category": "parser_error",
                "message": "Parser extraction raised an error; no evidence was accepted.",
                "line": None, "column": None,
            },
        }
    if parsed.syntax_valid:
        return {**common, "outcome": "parsed", "parsed_file": asdict(parsed), "diagnostic": None}
    if parsed.error and "root.has_error" in parsed.error:
        category = "syntax_error"
        message = "Tree-sitter reported syntax errors."
    else:
        category = "parser_error"
        message = "The parser could not produce verified extraction for this file."
    return {
        **common, "outcome": "failed", "parsed_file": None,
        "diagnostic": {
            "category": category, "message": message,
            "line": parsed.error_line, "column": parsed.error_column,
        },
    }


def _set_quiet_windows_error_mode():
    if os.name != "nt":
        return
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        # Keep native crashes in the isolated child without a modal WER dialog.
        kernel32.SetErrorMode(0x0001 | 0x0002 | 0x8000)
    except Exception:
        pass


def _parser_worker_main(connection):
    _set_quiet_windows_error_mode()
    faulthandler.disable()
    try:
        null_fd = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null_fd, 2)
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
        os.close(null_fd)
    except OSError:
        pass
    # Load native bindings before advertising readiness. Import/grammar startup
    # failures are systemic and must not be charged to an individual file.
    try:
        from app.code_parser.parser import parse_source
    except BaseException as exc:
        startup_error = {
            "protocol_version": PROTOCOL_VERSION,
            "outcome": "startup_error",
            "category": type(exc).__name__,
            "detail": str(exc)[:120],
        }
        connection.send_bytes(json.dumps(startup_error).encode("utf-8"))
        connection.close()
        return
    global _NATIVE_PARSE
    _NATIVE_PARSE = parse_source
    connection.send_bytes(json.dumps(_READY).encode("utf-8"))
    while True:
        try:
            raw = connection.recv_bytes(MAX_REQUEST_BYTES)
        except (EOFError, OSError):
            break
        request = None
        try:
            request = json.loads(raw.decode("utf-8"))
            if isinstance(request, dict) and request.get("command") == "shutdown":
                response = {"protocol_version": PROTOCOL_VERSION, "outcome": "shutdown"}
                connection.send_bytes(json.dumps(response, separators=(",", ":")).encode())
                break
            response = _worker_response(request)
        except Exception:
            # Never echo source or arbitrary exception text across the boundary.
            response = {
                "protocol_version": PROTOCOL_VERSION, "outcome": "failed",
                "request_id": request.get("request_id") if isinstance(locals().get("request"), dict) else None,
                "diagnostic": {"category": "worker_request_error", "message": "Worker rejected the parser request."},
            }
        try:
            data = json.dumps(response, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError):
            data = b'{"protocol_version":1,"outcome":"failed","diagnostic":{"category":"serialization_error","message":"Worker could not serialize parser output."}}'
        if len(data) > MAX_RESPONSE_BYTES:
            data = json.dumps({
                "protocol_version": PROTOCOL_VERSION,
                "request_id": request.get("request_id") if isinstance(request, dict) else None,
                "relative_path": request.get("relative_path") if isinstance(request, dict) else None,
                "language": request.get("language") if isinstance(request, dict) else None,
                "source_sha256": request.get("source_sha256") if isinstance(request, dict) else None,
                "parser_version": request.get("parser_version") if isinstance(request, dict) else None,
                "outcome": "failed", "parsed_file": None,
                "diagnostic": {
                    "category": "response_limit",
                    "message": "Parser output exceeded the response size limit; no evidence was accepted.",
                    "line": None, "column": None,
                },
            }, separators=(",", ":")).encode("utf-8")
        try:
            connection.send_bytes(data)
        except (EOFError, OSError):
            break
    try:
        connection.close()
    except OSError:
        pass


class ParserWorkerClient:
    """One reusable spawned parser, serialized requests, and bounded restarts."""

    def __init__(self, request_timeout: float = PARSER_TIMEOUT_SECONDS,
                 startup_timeout: float = WORKER_START_TIMEOUT_SECONDS,
                 context_factory=None):
        self.request_timeout = request_timeout
        self.startup_timeout = startup_timeout
        self._context_factory = context_factory or multiprocessing.get_context
        self._lock = threading.Lock()
        self._process = None
        self._connection = None

    def _start(self):
        parent = child = None
        process = None
        try:
            context = self._context_factory("spawn")
            parent, child = context.Pipe(duplex=True)
            process = context.Process(target=_parser_worker_main, args=(child,), daemon=True)
            process.start()
            child.close()
            self._process, self._connection = process, parent
            if not parent.poll(self.startup_timeout):
                self._discard()
                raise ParserWorkerInfrastructureError("Parser worker startup timed out.")
            ready = json.loads(parent.recv_bytes(1024).decode("utf-8"))
            if isinstance(ready, dict) and ready.get("outcome") == "startup_error":
                self._discard()
                raise ParserWorkerInfrastructureError(
                    f"Parser worker initialization failed ({ready.get('category', 'unknown')}: "
                    f"{ready.get('detail', '')})."
                )
            if ready != _READY:
                self._discard()
                # Never include arbitrary strings from a child in diagnostics.
                def version(key):
                    value = ready.get(key) if isinstance(ready, dict) else None
                    return value if type(value) is int and 0 <= value < 100000 else "unknown"

                raise ParserWorkerInfrastructureError(
                    f"Worker handshake mismatch: expected protocol/parser {PROTOCOL_VERSION}/{PARSER_VERSION}, "
                    f"received {version('protocol_version')}/{version('parser_version')}. {_RESTART}"
                )
            return
        except ParserWorkerInfrastructureError:
            raise
        except Exception as exc:
            exit_code = process.exitcode if process is not None else None
            self._process = self._connection = None
            try:
                parent.close()
            except Exception:
                pass
            try:
                child.close()
            except Exception:
                pass
            if process is not None and process.pid is not None:
                try:
                    process.terminate()
                    process.join(WORKER_SHUTDOWN_SECONDS)
                    process.close()
                except (OSError, ValueError):
                    pass
            raise ParserWorkerInfrastructureError(
                f"Parser worker could not start ({type(exc).__name__}: {str(exc)[:120]}, exit={exit_code})."
            ) from None

    def _discard(self, graceful: bool = False):
        process, connection = self._process, self._connection
        self._process = self._connection = None
        exit_code = None
        if connection is not None:
            if graceful and process is not None and process.is_alive():
                try:
                    connection.send_bytes(b'{"command":"shutdown"}')
                    if connection.poll(WORKER_SHUTDOWN_SECONDS):
                        connection.recv_bytes(MAX_RESPONSE_BYTES)
                except (EOFError, OSError, ValueError):
                    pass
            try:
                connection.close()
            except OSError:
                pass
        if process is not None:
            try:
                process.join(WORKER_SHUTDOWN_SECONDS)
                if process.is_alive():
                    process.terminate()
                    process.join(WORKER_SHUTDOWN_SECONDS)
                if process.is_alive() and hasattr(process, "kill"):
                    process.kill()
                    process.join(WORKER_SHUTDOWN_SECONDS)
                exit_code = process.exitcode
                process.close()
            except (OSError, ValueError):
                pass
        return exit_code

    def parse(self, relative_path: str, language: str, source: bytes,
              source_sha256: str, parser_version: int, budget: ParserWorkerBudget) -> dict:
        if len(source) > MAX_SOURCE_BYTES:
            raise ParserWorkerFileError("file_too_large", "Source exceeds the parser worker input limit.")
        if hashlib.sha256(source).hexdigest() != source_sha256:
            raise ParserWorkerInfrastructureError("Coordinator source hash changed before parser dispatch.")
        if parser_version != PARSER_VERSION:
            raise ParserWorkerInfrastructureError(f"Coordinator parser version mismatch. {_RESTART}")
        request = {
            "protocol_version": PROTOCOL_VERSION,
            "request_id": str(uuid.uuid4()),
            "relative_path": relative_path,
            "language": language,
            "source_sha256": source_sha256,
            "parser_version": parser_version,
            "source_b64": base64.b64encode(source).decode("ascii"),
        }
        encoded = json.dumps(request, separators=(",", ":")).encode("utf-8")
        if len(encoded) > MAX_REQUEST_BYTES:
            raise ParserWorkerFileError("request_limit", "Parser request exceeded its size limit.")
        with self._lock:
            for attempt in range(2):
                if self._process is None:
                    self._start()
                try:
                    return self._exchange_locked(request, encoded, budget)
                except ParserWorkerFileError as exc:
                    if exc.category != "parser_worker_crash" or attempt == 1:
                        if exc.category == "parser_worker_crash" and attempt == 1:
                            raise ParserWorkerFileError(
                                "parser_worker_crash",
                                "A fresh parser worker also crashed on this file; no extraction was accepted. "
                                + exc.message,
                            ) from None
                        raise
            raise ParserWorkerInfrastructureError("Parser retry loop exited unexpectedly.")

    def _exchange_locked(self, request: dict, encoded: bytes, budget: ParserWorkerBudget) -> dict:
        try:
            self._connection.send_bytes(encoded)
        except (EOFError, OSError, ValueError):
            self._discard()
            budget.record_restart()
            raise ParserWorkerFileError(
                "parser_worker_crash", "Parser worker exited before returning this file's result."
            ) from None
        try:
            ready = self._connection.poll(self.request_timeout)
        except (OSError, ValueError):
            ready = False
        if not ready:
            alive = self._process is not None and self._process.is_alive()
            self._discard()
            budget.record_restart()
            if alive:
                category = "parser_timeout"
                message = "Parser worker exceeded the per-file time limit; no extraction was accepted."
            else:
                category = "parser_worker_crash"
                message = "Parser worker exited before returning this file's result."
            raise ParserWorkerFileError(category, message)
        try:
            raw_response = self._connection.recv_bytes(MAX_RESPONSE_BYTES)
        except (EOFError, OSError, ValueError):
            exit_code = self._discard()
            if exit_code is None:
                raise ParserWorkerInfrastructureError("Parser worker communication channel failed.") from None
            budget.record_restart()
            raise ParserWorkerFileError(
                "parser_worker_crash", f"Parser worker exited unexpectedly (code {exit_code})."
            ) from None
        try:
            response = json.loads(raw_response.decode("utf-8"))
            self._validate_response(request, response)
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, KeyError) as exc:
            self._discard()
            reason = str(exc) if type(exc) is ValueError else ""
            if reason in {"parsed_file_contract_mismatch", "invalid_architecture_fact", "invalid_constructor_call",
                          "response_protocol_version_mismatch", "response_parser_version_mismatch",
                          "parsed_response_shape", "failed_response_shape"}:
                raise ParserWorkerInfrastructureError(
                    f"Parser worker returned an invalid response ({reason}). {_RESTART}"
                ) from None
            raise ParserWorkerInfrastructureError(
                f"Parser worker returned an invalid response ({type(exc).__name__})."
            ) from None
        return response

    @staticmethod
    def _validate_response(request: dict, response: Any):
        if not isinstance(response, dict):
            raise ValueError("response_not_object")
        for key in ("protocol_version", "request_id", "relative_path", "language", "source_sha256", "parser_version"):
            expected = PROTOCOL_VERSION if key == "protocol_version" else request[key]
            if response.get(key) != expected:
                raise ValueError(f"response_{key}_mismatch")
        if response.get("outcome") == "parsed":
            if set(response) != {
                "protocol_version", "request_id", "relative_path", "language", "source_sha256",
                "parser_version", "outcome", "parsed_file", "diagnostic",
            }:
                raise ValueError("parsed_response_shape")
            if not isinstance(response.get("parsed_file"), dict) or response.get("diagnostic") is not None:
                raise ValueError("invalid_parsed_payload")
            _validate_parsed_file(response["parsed_file"], request["language"])
        elif response.get("outcome") == "failed":
            if set(response) != {
                "protocol_version", "request_id", "relative_path", "language", "source_sha256",
                "parser_version", "outcome", "parsed_file", "diagnostic",
            }:
                raise ValueError("failed_response_shape")
            diagnostic = response.get("diagnostic")
            if (response.get("parsed_file") is not None or not isinstance(diagnostic, dict)
                    or set(diagnostic) != {"category", "message", "line", "column"}
                    or not isinstance(diagnostic.get("category"), str)
                    or diagnostic["category"] not in {"syntax_error", "parser_error", "response_limit"}
                    or not isinstance(diagnostic.get("message"), str)):
                raise ValueError("invalid_failure_payload")
            for coordinate in ("line", "column"):
                value = diagnostic.get(coordinate)
                if value is not None and (not isinstance(value, int) or value < 1):
                    raise ValueError("invalid_diagnostic_location")
        else:
            raise ValueError("invalid_outcome")


def _validate_parsed_file(payload: dict, expected_language: str):
    required = {"language", "symbols", "imports", "syntax_valid", "error", "error_line", "error_column",
                "calls", "bases", "bindings", "module_name", "architecture", "constructor_calls"}
    if set(payload) != required or payload["language"] != expected_language or payload["syntax_valid"] is not True:
        raise ValueError("parsed_file_contract_mismatch")
    if payload["error"] is not None or not all(isinstance(payload[k], list) for k in ("symbols", "imports", "calls", "bases", "bindings")):
        raise ValueError("invalid_parsed_file")
    for key in ("error_line", "error_column"):
        if payload[key] is not None and (type(payload[key]) is not int or payload[key] < 1):
            raise ValueError("invalid_parsed_location")
    if payload["module_name"] is not None and not isinstance(payload["module_name"], str):
        raise ValueError("invalid_module_name")
    if not isinstance(payload["constructor_calls"], list):
        raise ValueError("invalid_constructor_calls")
    for site in payload["constructor_calls"]:
        if (not isinstance(site, dict) or set(site) != {"caller", "target", "line", "column"}
                or not all(isinstance(site[k], str) and site[k] for k in ("caller", "target"))
                or not all(type(site[k]) is int and site[k] > 0 for k in ("line", "column"))):
            raise ValueError("invalid_constructor_call")
    if not isinstance(payload["architecture"], list):
        raise ValueError("invalid_architecture")
    for fact in payload["architecture"]:
        if (not isinstance(fact, dict)
                or set(fact) != {"category", "framework", "owner", "start_column", "start_line", "end_line", "evidence", "metadata"}
                or not all(isinstance(fact[k], str) and fact[k] for k in ("category", "framework", "owner", "evidence"))
                or not all(type(fact[k]) is int for k in ("start_line", "end_line"))
                or type(fact["start_column"]) is not int or fact["start_column"] < 1
                or not 1 <= fact["start_line"] <= fact["end_line"]
                or not isinstance(fact["metadata"], dict)
                or not fact["metadata"].keys() <= {"method", "path", "prefix", "router", "handler", "table", "field", "context"}
                or not all(isinstance(v, str) for v in fact["metadata"].values())):
            raise ValueError("invalid_architecture_fact")
    symbol_keys = {
        "name", "kind", "start_line", "end_line", "parent_symbol", "signature", "docstring",
        "qualified_name", "declaration_column", "scope_key", "exported", "default_export",
        "receiver_name", "receiver_type", "receiver_pointer", "export_names", "is_static",
    }
    nullable_strings = {"parent_symbol", "signature", "docstring", "receiver_name", "receiver_type"}
    for symbol in payload["symbols"]:
        if (not isinstance(symbol, dict) or set(symbol) != symbol_keys
                or not isinstance(symbol.get("name"), str)
                or symbol.get("kind") not in {"function", "method", "class", "interface", "type_def", "struct"}
                or not isinstance(symbol.get("qualified_name"), str)
                or not isinstance(symbol.get("scope_key"), str)
                or type(symbol.get("start_line")) is not int or type(symbol.get("end_line")) is not int
                or symbol["start_line"] < 1 or symbol["end_line"] < symbol["start_line"]
                or type(symbol.get("declaration_column")) is not int or symbol["declaration_column"] < 1
                or any(symbol[key] is not None and not isinstance(symbol[key], str) for key in nullable_strings)
                or any(type(symbol[key]) is not bool for key in ("exported", "default_export", "receiver_pointer", "is_static"))
                or not isinstance(symbol["export_names"], list)
                or any(not isinstance(value, str) for value in symbol["export_names"])):
            raise ValueError("invalid_symbol")
    import_keys = {"module", "names", "is_wildcard", "alias", "line_number", "scope_key",
                   "relative_level", "type_only", "bindings", "is_from", "column", "is_reexport", "is_commonjs"}
    binding_keys = {"imported_name", "bound_name", "type_only", "line_number", "column"}
    for reference in payload["imports"]:
        if (not isinstance(reference, dict) or set(reference) != import_keys
                or not isinstance(reference["module"], str)
                or not isinstance(reference["names"], list)
                or any(not isinstance(value, str) for value in reference["names"])
                or (reference["alias"] is not None and not isinstance(reference["alias"], str))
                or not isinstance(reference["scope_key"], str)
                or type(reference["line_number"]) is not int or reference["line_number"] < 1
                or type(reference["column"]) is not int or reference["column"] < 1
                or type(reference["relative_level"]) is not int or reference["relative_level"] < 0
                or any(type(reference[key]) is not bool for key in (
                    "is_wildcard", "type_only", "is_from", "is_reexport", "is_commonjs"
                ))
                or not isinstance(reference["bindings"], list)):
            raise ValueError("invalid_import")
        for binding in reference["bindings"]:
            if (not isinstance(binding, dict) or set(binding) != binding_keys
                    or not isinstance(binding["imported_name"], str)
                    or not isinstance(binding["bound_name"], str)
                    or type(binding["type_only"]) is not bool
                    or type(binding["line_number"]) is not int or binding["line_number"] < 1
                    or type(binding["column"]) is not int or binding["column"] < 1):
                raise ValueError("invalid_import_binding")
    call_keys = {"caller", "callee_name", "receiver", "qualified_scope", "line_number", "column", "form"}
    for call in payload["calls"]:
        if (not isinstance(call, dict) or set(call) != call_keys
                or not isinstance(call["caller"], str) or not isinstance(call["callee_name"], str)
                or (call["receiver"] is not None and not isinstance(call["receiver"], str))
                or not isinstance(call["qualified_scope"], str)
                or type(call["line_number"]) is not int or call["line_number"] < 1
                or type(call["column"]) is not int or call["column"] < 1
                or call["form"] not in {"direct", "member", "dynamic"}):
            raise ValueError("invalid_call_reference")
    base_keys = {"owner", "base_name", "receiver", "line_number", "column"}
    for base in payload["bases"]:
        if (not isinstance(base, dict) or set(base) != base_keys
                or not isinstance(base["owner"], str) or not isinstance(base["base_name"], str)
                or (base["receiver"] is not None and not isinstance(base["receiver"], str))
                or type(base["line_number"]) is not int or base["line_number"] < 1
                or type(base["column"]) is not int or base["column"] < 1):
            raise ValueError("invalid_base_reference")
    scope_keys = {"scope_key", "name", "kind", "line_number", "column"}
    for binding in payload["bindings"]:
        if (not isinstance(binding, dict) or set(binding) != scope_keys
                or any(not isinstance(binding[key], str) for key in ("scope_key", "name", "kind"))
                or type(binding["line_number"]) is not int or binding["line_number"] < 1
                or type(binding["column"]) is not int or binding["column"] < 1):
            raise ValueError("invalid_scope_binding")


class ParserWorkerBudget:
    """Per-index-run restart accounting, independent across concurrent projects."""
    def __init__(self, maximum: int = MAX_WORKER_RESTARTS_PER_INDEX):
        self.maximum = maximum
        self.restarts = 0

    def record_restart(self):
        self.restarts += 1
        if self.restarts > self.maximum:
            raise ParserWorkerInfrastructureError(
                f"Parser worker restart limit ({self.maximum}) exceeded for this indexing run."
            )


_CLIENT = ParserWorkerClient()
atexit.register(_CLIENT._discard)


def parse_isolated(relative_path: str, language: str, source: bytes,
                   source_sha256: str, parser_version: int, budget: ParserWorkerBudget) -> dict:
    return _CLIENT.parse(relative_path, language, source, source_sha256, parser_version, budget)


def close_parser_worker():
    _CLIENT._discard(graceful=True)


def parser_worker_pid() -> int | None:
    process = _CLIENT._process
    return process.pid if process is not None and process.is_alive() else None
