"""High-Concurrency Pure-Stdlib Asyncio HTTP/1.1 Serving Engine for ModelBank."""

from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
import hmac
import ipaddress
import json
import math
import re
import socket
import ssl
import time
import urllib.parse
from http import HTTPStatus
from typing import Any, Callable, Coroutine, Dict, List, Optional, Set, Tuple

from .backend_pool import BackendNode, HotPlugBackendPool
from .collaborator import CollaborationReport, MultiExpertCollaborator
from .config import (
    VALID_COLLABORATION_MODES,
    ModelBankConfig,
    _check_ip_allowed,
    format_host_header,
    has_control_chars,
)
from .evolve_loop import (
    AdaptiveBanditRouter,
    ExperienceDistiller,
    OfflineLoRAEvolver,
    SpeculativePrefetcher,
)
from .omni_experts import ExpertSpec, OmniExpertCoordinator
from .ram_cache import RamDiskHotCache
from .storage import DiskEvolveStore, normalize_text
from .tool_guard import _fenced_code_spans, _in_spans, normalize_and_guard_tool_calls
from .ui import load_theme_css, render_control_plane_html
from .web_guard import BaseSearchProvider, CrashProofWebGateway, WebEvidenceResult

__version__ = "1.0.3"

MAX_REQ_BYTES = 4 * 1024 * 1024
MAX_RESP_BYTES = 16 * 1024 * 1024
MAX_HEADER_COUNT = 100
MAX_HEADER_BYTES = 65536
HTTP_READ_TIMEOUT_S = 15.0
_MAX_KB_BATCH_SIZE = 500
_EXPERIENCE_DELIMITER_RE = re.compile(
    r"</?(?:verified_experience_memory|untrusted_web_evidence)[^>]*>",
    re.IGNORECASE,
)
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class _PayloadTooLargeError(Exception):
    """Raised when an HTTP request or chunked body exceeds MAX_REQ_BYTES."""


class _HeaderTooLargeError(Exception):
    """Raised when HTTP headers exceed count or byte limits."""


_XML_WEB_SEARCH_RE = re.compile(
    r"<tool_call>\s*<function=web_search>([\s\S]*?)</function>\s*</tool_call>",
    re.IGNORECASE,
)
_XML_PARAM_RE = re.compile(
    r"<parameter=([^>]+)>([\s\S]*?)</parameter>",
    re.IGNORECASE,
)
_JSON_TOOL_CALL_RE = re.compile(
    r"<tool_call>\s*(\{[\s\S]*?\})\s*</tool_call>",
    re.IGNORECASE,
)


def _extract_web_search_call(
    message: Dict[str, Any],
) -> Tuple[Optional[str], Optional[str]]:
    """Detect structured or XML web_search tool calls (ignoring fenced code blocks).

    Returns (query, tool_call_id).
    """
    tool_calls = message.get("tool_calls")
    if isinstance(tool_calls, list):
        for tc in tool_calls:
            if not isinstance(tc, dict):
                continue
            fn = tc.get("function") or {}
            if str(fn.get("name") or "").strip().lower() == "web_search":
                raw_args = fn.get("arguments") or "{}"
                try:
                    args = (
                        json.loads(raw_args)
                        if isinstance(raw_args, str)
                        else dict(raw_args)
                    )
                except Exception:
                    args = {}
                q = str(args.get("query") or args.get("q") or "").strip()
                if q:
                    tc_id = str(tc.get("id") or "").strip() or None
                    return q, tc_id

    content = str(message.get("content") or "")
    if "<tool_call>" not in content.lower():
        return None, None

    code_spans = _fenced_code_spans(content)
    for m in _XML_WEB_SEARCH_RE.finditer(content):
        if _in_spans(m.start(), code_spans):
            continue
        inner = m.group(1)
        params = {
            k.strip().lower(): v.strip() for k, v in _XML_PARAM_RE.findall(inner)
        }
        q = params.get("query") or params.get("q") or ""
        if q:
            return q, None

    for jm in _JSON_TOOL_CALL_RE.finditer(content):
        if _in_spans(jm.start(), code_spans):
            continue
        try:
            obj = json.loads(jm.group(1))
            if isinstance(obj, dict) and str(obj.get("name") or "").strip().lower() == "web_search":
                args = obj.get("arguments") or {}
                if isinstance(args, str):
                    args = json.loads(args)
                if isinstance(args, dict):
                    q = str(args.get("query") or args.get("q") or "").strip()
                    if q:
                        return q, (str(obj.get("id") or "").strip() or None)
        except Exception:
            pass
    return None, None


def _extract_web_search_query(message: Dict[str, Any]) -> Optional[str]:
    q, _ = _extract_web_search_call(message)
    return q


def _extract_user_prompt(messages: List[Dict[str, Any]]) -> str:
    """Return the latest user turn text for routing and memory retrieval."""
    for msg in reversed(messages):
        if str(msg.get("role") or "") == "user":
            content = msg.get("content")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                parts = [
                    str(p.get("text") or "")
                    for p in content
                    if isinstance(p, dict) and p.get("type") == "text"
                ]
                return "\n".join(parts)
    return ""


def _canonicalize_messages(messages: List[Dict[str, Any]]) -> str:
    """Deterministic serialization of conversation messages including tool metadata for cache keying."""
    normalized = []
    for m in messages:
        if not isinstance(m, dict):
            normalized.append(json.dumps(m, sort_keys=True, ensure_ascii=False))
            continue
        role = str(m.get("role") or "")
        content = m.get("content")
        if isinstance(content, str):
            c_norm = normalize_text(content)
        else:
            c_norm = json.dumps(content, sort_keys=True, ensure_ascii=False)
        entry: Dict[str, Any] = {"role": role, "content": c_norm}
        if m.get("name"):
            entry["name"] = str(m.get("name"))
        if m.get("tool_call_id"):
            entry["tool_call_id"] = str(m.get("tool_call_id"))
        if m.get("tool_calls"):
            entry["tool_calls"] = m.get("tool_calls")
        normalized.append(json.dumps(entry, sort_keys=True, ensure_ascii=False))
    return "\n".join(normalized)


async def _read_chunked_body(
    reader: asyncio.StreamReader,
    max_bytes: int = MAX_REQ_BYTES,
) -> bytes:
    """Strictly bounded RFC 7230 chunked transfer decoder (blocks DoS & smuggling)."""
    chunks: List[bytes] = []
    total_bytes = 0
    while True:
        try:
            line = await reader.readline()
        except asyncio.LimitOverrunError as exc:
            raise ValueError(f"Chunk header line too long: {exc}") from exc
        if not line:
            raise ValueError("Unexpected EOF reading chunk size")
        if not line.endswith(b"\n"):
            raise ValueError("Truncated chunk size line")
        size_token = line.split(b";", 1)[0].strip()
        if not size_token or not all(c in b"0123456789abcdefABCDEF" for c in size_token):
            raise ValueError("Malformed chunk size token")
        chunk_size = int(size_token, 16)
        if chunk_size < 0:
            raise ValueError("Negative chunk size")
        if chunk_size == 0:
            trailer_lines = 0
            trailer_bytes = 0
            while True:
                try:
                    trailer = await reader.readline()
                except asyncio.LimitOverrunError as exc:
                    raise ValueError(f"Chunk trailer too long: {exc}") from exc
                if not trailer:
                    raise ValueError("Unexpected EOF in chunk trailers")
                if trailer in (b"\r\n", b"\n"):
                    break
                trailer_lines += 1
                trailer_bytes += len(trailer)
                if trailer_lines > 100 or trailer_bytes > 16384:
                    raise ValueError("Chunk trailers exceed safety limits")
            break
        if total_bytes + chunk_size > max_bytes:
            raise _PayloadTooLargeError(f"Chunked body exceeds {max_bytes} byte limit")
        data = await reader.readexactly(chunk_size)
        chunks.append(data)
        total_bytes += chunk_size
        crlf = await reader.readexactly(2)
        if crlf != b"\r\n":
            raise ValueError("Missing CRLF terminator after chunk data")
    return b"".join(chunks)


async def _read_bounded_eof(
    reader: asyncio.StreamReader,
    max_bytes: int,
) -> bytes:
    buf: List[bytes] = []
    total = 0
    while True:
        chunk = await reader.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise _PayloadTooLargeError(f"Response exceeds {max_bytes} byte limit")
        buf.append(chunk)
    return b"".join(buf)


def _parse_finite_float(raw: Any, field_name: str, default: float = 0.0) -> float:
    """Strictly parse a JSON scalar as a finite float; raise ValueError (HTTP 400) on bad types."""
    if raw is None:
        return default
    if isinstance(raw, bool):
        raise ValueError(f"'{field_name}' must be a finite number, not boolean")
    try:
        val = float(raw)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f"'{field_name}' must be a finite number") from exc
    if not math.isfinite(val):
        raise ValueError(f"'{field_name}' must be a finite number")
    return val


def _parse_int(raw: Any, field_name: str, default: int = 0) -> int:
    """Strictly parse a JSON scalar as an integer; raise ValueError (HTTP 400) on bad types."""
    if raw is None:
        return default
    if isinstance(raw, bool):
        raise ValueError(f"'{field_name}' must be an integer, not boolean")
    if isinstance(raw, float) and not math.isfinite(raw):
        raise ValueError(f"'{field_name}' must be a finite integer")
    try:
        return int(raw)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f"'{field_name}' must be an integer") from exc


async def async_http_post_json(
    url: str,
    payload: Dict[str, Any],
    headers: Optional[Dict[str, str]] = None,
    timeout_s: float = 120.0,
    max_resp_bytes: int = MAX_RESP_BYTES,
    allow_private: bool = True,
) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
    """Pure-stdlib non-blocking asyncio HTTP/1.1 POST JSON client with DNS-rebinding pinning, CRLF, IPv6, and byte-cap safety."""
    if has_control_chars(url):
        raise ValueError("Outbound URL must not contain CR/LF or control characters")
    parsed = urllib.parse.urlparse(url)
    scheme = (parsed.scheme or "http").lower()
    if scheme not in ("http", "https"):
        raise ValueError(f"Unsupported outbound scheme: {scheme!r}")
    host = (parsed.hostname or "127.0.0.1").strip()
    port = parsed.port or (443 if scheme == "https" else 80)
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"
    if has_control_chars(host) or has_control_chars(path):
        raise ValueError("Outbound host/path must not contain control characters")

    body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req_headers = {
        "Host": format_host_header(host, port),
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Content-Length": str(len(body_bytes)),
        "Connection": "close",
    }
    if headers:
        for hk, hv in headers.items():
            sk = str(hk)
            sv = str(hv)
            if has_control_chars(sk) or has_control_chars(sv) or ":" in sk or " " in sk:
                raise ValueError(f"Invalid outbound HTTP header: {sk!r}")
            req_headers[sk] = sv

    header_lines = [f"POST {path} HTTP/1.1"] + [
        f"{k}: {v}" for k, v in req_headers.items()
    ]
    raw_req = ("\r\n".join(header_lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    async def _exchange() -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        # Resolve DNS once, validate EVERY returned IP against SSRF/IPv6-transition rules, and pin connect target
        loop = asyncio.get_running_loop()
        connect_candidates: List[str] = []
        is_literal_ip = False
        try:
            lit_ip = ipaddress.ip_address(host.rstrip("."))
            is_literal_ip = True
            _check_ip_allowed(lit_ip, allow_private=allow_private)
            connect_candidates.append(str(lit_ip))
        except ValueError as exc:
            if "Outbound URL target IP" in str(exc):
                raise

        if not is_literal_ip:
            clean_host = host.rstrip(".")
            if not clean_host:
                raise ValueError("Outbound hostname must be non-empty")
            infos = await loop.getaddrinfo(clean_host, port, type=socket.SOCK_STREAM)
            if not infos:
                raise ValueError(f"Cannot resolve outbound hostname {clean_host!r}")
            seen_ips: Set[str] = set()
            for info in infos:
                sockaddr = info[4]
                if not sockaddr:
                    continue
                ip_str = str(sockaddr[0]).split("%", 1)[0]
                try:
                    resolved_ip = ipaddress.ip_address(ip_str)
                except ValueError:
                    continue
                _check_ip_allowed(resolved_ip, allow_private=allow_private)
                canon = str(resolved_ip)
                if canon not in seen_ips:
                    seen_ips.add(canon)
                    connect_candidates.append(canon)
            if not connect_candidates:
                raise ValueError(f"No valid IP addresses resolved for {clean_host!r}")

        ssl_ctx = ssl.create_default_context() if scheme == "https" else None
        conn_kwargs: Dict[str, Any] = {"ssl": ssl_ctx, "limit": MAX_HEADER_BYTES}
        if ssl_ctx is not None:
            conn_kwargs["server_hostname"] = host

        reader: Optional[asyncio.StreamReader] = None
        writer: Optional[asyncio.StreamWriter] = None
        last_conn_err: Optional[OSError] = None
        for target_ip in connect_candidates:
            try:
                reader, writer = await asyncio.open_connection(target_ip, port, **conn_kwargs)
                break
            except OSError as exc:
                last_conn_err = exc
        if reader is None or writer is None:
            raise last_conn_err or ConnectionError(f"Failed to connect to {host}:{port}")

        try:
            writer.write(raw_req)
            await writer.drain()

            status_line = await reader.readline()
            if not status_line:
                raise ConnectionError("Empty HTTP response from backend")
            parts = status_line.decode("latin-1").strip().split(" ", 2)
            status_code = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 502

            resp_headers: Dict[str, str] = {}
            header_count = 0
            header_bytes = 0
            while True:
                hline = await reader.readline()
                if not hline or hline in (b"\r\n", b"\n"):
                    break
                header_count += 1
                header_bytes += len(hline)
                if header_count > MAX_HEADER_COUNT or header_bytes > MAX_HEADER_BYTES:
                    raise ValueError("Upstream HTTP response headers exceed safety limits")
                decoded = hline.decode("latin-1").strip()
                if ":" in decoded:
                    k, v = decoded.split(":", 1)
                    resp_headers[k.strip().lower()] = v.strip()

            te = resp_headers.get("transfer-encoding", "").lower()
            if "chunked" in te:
                resp_body = await _read_chunked_body(reader, max_bytes=max_resp_bytes)
            elif "content-length" in resp_headers:
                cl_str = resp_headers["content-length"].strip()
                if not (cl_str.isascii() and cl_str.isdigit()):
                    raise ValueError("Invalid upstream Content-Length")
                cl = int(cl_str)
                if cl > max_resp_bytes:
                    raise _PayloadTooLargeError(f"Upstream response exceeds {max_resp_bytes} bytes")
                resp_body = await reader.readexactly(cl) if cl > 0 else b""
            else:
                resp_body = await _read_bounded_eof(reader, max_bytes=max_resp_bytes)

            text = resp_body.decode("utf-8", errors="replace").strip()
            data = json.loads(text) if text else {}
            return status_code, resp_headers, data
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    return await asyncio.wait_for(_exchange(), timeout=timeout_s)


class ModelBankServer:
    """High-concurrency, 4-tier cached, hot-plug multi-backend, self-evolving serving engine."""

    def __init__(
        self,
        config: ModelBankConfig,
        store: Optional[DiskEvolveStore] = None,
        ram_cache: Optional[RamDiskHotCache] = None,
        search_provider: Optional[BaseSearchProvider] = None,
        backend_caller: Optional[
            Callable[[Dict[str, Any]], Coroutine[Any, Any, Dict[str, Any]]]
        ] = None,
    ) -> None:
        self.config = config
        self._owns_store = store is None

        if ram_cache is not None:
            self.ram_cache: Optional[RamDiskHotCache] = ram_cache
        elif config.enable_ram_cache:
            self.ram_cache = RamDiskHotCache(
                max_ram_cache_mb=config.max_ram_cache_mb,
                ramdisk_dir=config.ramdisk_dir or None,
            )
        else:
            self.ram_cache = None

        self.store = store or DiskEvolveStore(
            db_path=config.db_path,
            max_disk_cache_mb=config.max_disk_cache_mb,
            default_response_ttl_s=config.response_cache_ttl_s,
            default_web_ttl_s=config.web_cache_ttl_s,
            min_free_disk_pct=config.min_free_disk_pct,
            min_free_disk_gb=config.min_free_disk_gb,
            min_free_ram_pct=config.min_free_ram_pct,
            ram_cache=self.ram_cache,
            max_capsule_db_bytes=config.max_capsule_db_bytes,
        )
        if store is not None and self.ram_cache is not None and store.ram_cache is None:
            store.attach_ram_cache(self.ram_cache)

        # Hot-plug multi-backend pool automatically seeded with default node
        self.backend_pool = HotPlugBackendPool(
            cb_failure_threshold=config.backend_cb_failure_threshold,
            cb_recovery_timeout_s=config.backend_cb_recovery_timeout_s,
            audit_callback=self.store.log_audit,
        )
        if config.backend_base_url:
            self.backend_pool.add_node(
                BackendNode(
                    node_id="default",
                    base_url=config.backend_base_url,
                    backend_type=config.backend_type,
                    weight=1.0,
                    max_concurrent=config.max_concurrent_llm,
                    api_key=config.backend_api_key,
                    enabled=True,
                    allow_private=config.allow_private_backends,
                ),
                replace=True,
            )

        self.web_gateway = CrashProofWebGateway(
            config=config, store=self.store, provider=search_provider
        )
        self.bandit = AdaptiveBanditRouter(store=self.store)
        self.distiller = ExperienceDistiller(store=self.store)
        self.evolver = OfflineLoRAEvolver(config=config, store=self.store)
        self.prefetcher = SpeculativePrefetcher(
            config=config, store=self.store, web_gateway=self.web_gateway
        )
        self.omni_experts = OmniExpertCoordinator(
            store=self.store,
            cache_ttl_s=config.response_cache_ttl_s,
            cb_failure_threshold=config.cb_failure_threshold,
            cb_recovery_timeout_s=config.cb_recovery_timeout_s,
            allow_private_backends=config.allow_private_backends,
        )
        self.collaborator = MultiExpertCollaborator(
            config=config,
            store=self.store,
            web_gateway=self.web_gateway,
        )
        self._custom_search_provider = search_provider
        self._custom_backend_caller = backend_caller

        self._server: Optional[asyncio.AbstractServer] = None
        self._llm_semaphore: Optional[asyncio.Semaphore] = None
        self._inflight: Dict[str, asyncio.Future] = {}
        self._client_writers: Set[asyncio.StreamWriter] = set()
        self._bg_tasks: Set[asyncio.Task] = set()
        self.bound_host: str = config.host
        self.bound_port: int = config.port
        self._started_at: float = time.monotonic()

        # Live runtime metrics
        self._active_requests: int = 0
        self.total_chat_requests: int = 0
        self.response_cache_hits: int = 0
        self.ram_cache_hits: int = 0
        self.disk_cache_hits: int = 0
        self.single_flight_coalesced: int = 0
        self.backend_invocations: int = 0

    def _get_llm_semaphore(self) -> asyncio.Semaphore:
        if self._llm_semaphore is None:
            self._llm_semaphore = asyncio.Semaphore(self.config.max_concurrent_llm)
        return self._llm_semaphore

    def _track_task(self, task: asyncio.Task) -> asyncio.Task:
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)
        return task

    async def start(self) -> Tuple[str, int]:
        self._started_at = time.monotonic()
        self._llm_semaphore = asyncio.Semaphore(self.config.max_concurrent_llm)
        if (
            self.config.host not in _LOOPBACK_HOSTS
            and not self.config.admin_api_key
        ):
            print(
                "[ModelBank SECURITY WARNING] Non-loopback bind "
                f"({self.config.host}) with empty admin_api_key — set "
                "MODELBANK_ADMIN_API_KEY to protect mutating /v1/modelbank/* routes.",
                flush=True,
            )
        self._server = await asyncio.start_server(
            self._handle_connection,
            host=self.config.host,
            port=self.config.port,
            backlog=256,
            limit=MAX_HEADER_BYTES,
        )
        sock = self._server.sockets[0]
        addr = sock.getsockname()
        self.bound_host = str(addr[0])
        self.bound_port = int(addr[1])
        if (
            self._custom_search_provider is None
            and self.config.auto_detect_network
            and self.config.notification_mode != "offline_only"
        ):
            self._track_task(asyncio.create_task(self.web_gateway.probe_startup_connectivity()))
        return self.bound_host, self.bound_port

    async def stop(self) -> None:
        pending = list(self._bg_tasks)
        for task in pending:
            task.cancel()
        if pending:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*pending, return_exceptions=True),
                    timeout=2.0,
                )
            except Exception:
                pass
        self._bg_tasks.clear()

        for cw in list(self._client_writers):
            try:
                cw.close()
            except Exception:
                pass
        self._client_writers.clear()

        if self._server is not None:
            self._server.close()
            try:
                await asyncio.wait_for(self._server.wait_closed(), timeout=2.0)
            except Exception:
                pass
            self._server = None
        if self._owns_store:
            self.store.close()

    # ------------------------------------------------------------------
    # Hot-Plug Multi-Backend LLM Invocation with Per-Node Failover
    # ------------------------------------------------------------------
    async def _call_backend_chat(
        self, payload: Dict[str, Any]
    ) -> Tuple[Dict[str, Any], str]:
        self.backend_invocations += 1
        if self._custom_backend_caller is not None:
            return await self._custom_backend_caller(payload), "custom"

        tried: Set[str] = set()
        last_exc: Optional[Exception] = None
        max_attempts = max(
            1,
            len(self.backend_pool) + int(self.config.backend_max_retries),
        )

        for attempt in range(max_attempts):
            node = self.backend_pool.acquire_node(exclude_ids=tried)
            if node is None and len(self.backend_pool) == 1 and tried:
                # Single-node pool retry if circuit has not tripped yet
                tried.clear()
                node = self.backend_pool.acquire_node()
            if node is None:
                break

            req_payload = payload
            if node.model:
                req_payload = dict(payload)
                req_payload["model"] = node.model

            url = f"{node.base_url}/v1/chat/completions"
            headers: Dict[str, str] = {}
            api_key = node.api_key or self.config.backend_api_key
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"

            released = False
            try:
                status, _, data = await async_http_post_json(
                    url=url,
                    payload=req_payload,
                    headers=headers,
                    timeout_s=self.config.backend_timeout_s,
                    allow_private=self.config.allow_private_backends,
                )
                if status >= 500:
                    raise RuntimeError(f"Backend[{node.node_id}] HTTP {status}")
                if status >= 400:
                    self.backend_pool.release_node(node.node_id, success=True, node_ref=node)
                    released = True
                    raise ValueError(f"Backend client error HTTP {status}")
                self.backend_pool.release_node(node.node_id, success=True, node_ref=node)
                released = True
                return data, node.node_id
            except ValueError:
                raise
            except asyncio.CancelledError:
                if not released:
                    self.backend_pool.release_node_cancelled(node.node_id, node_ref=node)
                    released = True
                raise
            except Exception as exc:
                if not released:
                    self.backend_pool.release_node(
                        node.node_id,
                        success=False,
                        error=type(exc).__name__,
                        node_ref=node,
                    )
                    released = True
                tried.add(node.node_id)
                last_exc = exc
                if attempt + 1 < max_attempts:
                    await asyncio.sleep(0.03 * (attempt + 1))
            finally:
                if not released:
                    self.backend_pool.release_node_cancelled(node.node_id, node_ref=node)
                    released = True

        raise RuntimeError(
            f"All backend pool nodes unavailable after {max_attempts} attempts ({type(last_exc).__name__ if last_exc else 'none'})"
        )

    # ------------------------------------------------------------------
    # Core Chat Completions Pipeline
    # ------------------------------------------------------------------
    @staticmethod
    def _inject_experience_memory(
        messages: List[Dict[str, Any]],
        experiences: List[Dict[str, Any]],
        kb_version: int,
    ) -> List[Dict[str, Any]]:
        if not experiences:
            return copy.deepcopy(messages)
        lines = [
            f"- [source={_EXPERIENCE_DELIMITER_RE.sub('', str(e['source']))}, "
            f"conf={float(e['confidence']):.2f}, "
            f"title={_EXPERIENCE_DELIMITER_RE.sub('', str(e['title']))}] "
            f"{_EXPERIENCE_DELIMITER_RE.sub('', str(e['content']))}"
            for e in experiences
        ]
        block = (
            f'<verified_experience_memory count="{len(experiences)}" kb_version="{kb_version}">\n'
            + "\n".join(lines)
            + "\n</verified_experience_memory>"
        )
        updated = copy.deepcopy(messages)
        if updated and str(updated[0].get("role") or "") == "system":
            updated[0]["content"] = (
                f"{updated[0].get('content') or ''}\n\n{block}".strip()
            )
        else:
            updated.insert(0, {"role": "system", "content": block})
        return updated

    def _apply_notification_mode(
        self,
        response_obj: Dict[str, Any],
        web_results: List[WebEvidenceResult],
        kb_hits: int,
        context_bucket: str,
        arm_id: str,
        backend_node: str,
        collab_report: Optional[CollaborationReport] = None,
        tool_guard_meta: Optional[Dict[str, Any]] = None,
        tool_guard_header: str = "clean",
        force_offline: bool = False,
    ) -> Tuple[Dict[str, Any], Dict[str, str]]:
        mode = self.config.notification_mode
        search_used = len(web_results) > 0 and mode != "offline_only" and not force_offline
        cb_state = self.web_gateway.circuit_state

        if web_results:
            last_web = web_results[-1]
            trust_score = last_web.trust_score
            if last_web.status == "cached_web":
                cache_hit_label = "web_cache"
            elif last_web.status in ("degraded_disk_cache", "degraded_local_kb"):
                cache_hit_label = last_web.status
            else:
                cache_hit_label = "miss"
            web_status = last_web.status
            web_cached = last_web.cached
            web_sources = len(last_web.snippets)
        else:
            trust_score = 1.0
            cache_hit_label = "miss"
            web_status = "none"
            web_cached = False
            web_sources = 0

        out = copy.deepcopy(response_obj)
        sources_meta: List[Dict[str, Any]] = []
        if web_results:
            for sn in web_results[-1].snippets:
                if isinstance(sn, dict):
                    sources_meta.append(
                        {
                            "title": str(sn.get("title") or ""),
                            "url": str(sn.get("url") or ""),
                            "trust": round(
                                float(sn.get("trust_score", sn.get("trust", trust_score))),
                                3,
                            ),
                        }
                    )
                else:
                    sources_meta.append(
                        {
                            "title": str(getattr(sn, "title", "")),
                            "url": str(getattr(sn, "url", "")),
                            "trust": round(
                                float(getattr(sn, "trust_score", trust_score)), 3
                            ),
                        }
                    )

        # Structured metadata outside choices[0].message.content for clean JSON/IDE/UI pipelines
        collab_dict = (
            collab_report.to_dict()
            if collab_report is not None
            else {
                "enabled": False,
                "mode": self.config.collaboration_mode,
                "profile": "general",
                "experts_invoked": ["single_pass_core"],
                "parallel_candidates": 1,
                "consensus_agreed": True,
                "self_corrected": False,
                "verifier_checks": [],
                "critic_verdict": "SKIPPED",
                "rounds": 1,
                "web_citations_used": 0,
                "fallback_used": False,
                "elapsed_ms": 0.0,
            }
        )
        collab_hdr = (
            collab_report.header_value()
            if collab_report is not None
            else "off"
        )
        out["modelbank_meta"] = {
            "mode": mode,
            "search_used": search_used,
            "web_status": web_status,
            "cache_hit": cache_hit_label,
            "cached": web_cached,
            "trust_score": round(float(trust_score), 3),
            "circuit_state": cb_state,
            "kb_hits": kb_hits,
            "context_bucket": context_bucket,
            "arm_id": arm_id,
            "backend_node": backend_node,
            "sources": sources_meta,
            "collaboration": collab_dict,
            "tool_guard": tool_guard_meta
            or {
                "normalized_count": 0,
                "gui_actions_validated": [],
                "clamped_actions": [],
                "flagged_destructive": [],
                "safe": True,
            },
        }

        if mode == "hybrid_badge" and web_results:
            choices = out.get("choices") or []
            if choices and isinstance(choices[0], dict):
                msg = choices[0].get("message")
                if isinstance(msg, dict) and isinstance(msg.get("content"), str):
                    badge = (
                        f"\n\n---\n_[ModelBank | status={web_status} | "
                        f"trust={trust_score:.2f} | sources={web_sources} | "
                        f"cached={'true' if web_cached else 'false'} | "
                        f"circuit={cb_state}]_"
                    )
                    if "_[ModelBank |" not in msg["content"]:
                        msg["content"] = msg["content"] + badge

        headers = {
            "X-ModelBank-Mode": mode,
            "X-ModelBank-Search-Used": "true" if search_used else "false",
            "X-ModelBank-Cache-Hit": cache_hit_label,
            "X-ModelBank-Trust-Score": f"{trust_score:.2f}",
            "X-ModelBank-Circuit-State": cb_state,
            "X-ModelBank-KB-Hits": str(kb_hits),
            "X-ModelBank-Context-Bucket": context_bucket,
            "X-ModelBank-Arm-Id": arm_id,
            "X-ModelBank-Single-Flight": "miss",
            "X-ModelBank-Backend-Node": backend_node,
            "X-ModelBank-Collaboration": collab_hdr,
            "X-ModelBank-Tool-Guard": tool_guard_header,
        }

        if mode == "silent_audited":
            self.store.log_audit(
                "silent_completion",
                {
                    "search_used": search_used,
                    "web_status": web_status,
                    "trust_score": trust_score,
                    "kb_hits": kb_hits,
                    "circuit_state": cb_state,
                    "context_bucket": context_bucket,
                    "arm_id": arm_id,
                    "backend_node": backend_node,
                },
            )
        return out, headers

    async def _execute_completion(
        self,
        req_body: Dict[str, Any],
        user_prompt: str,
        context_bucket: str,
        arm_id: str,
        effort: str,
        kb_top_k: int,
        kb_version: int,
        cache_key: str,
        cache_eligible: bool,
        req_offline: bool = False,
        use_kb: bool = True,
        allow_prefetch: bool = True,
    ) -> Tuple[Dict[str, Any], Dict[str, str]]:
        t0 = time.perf_counter()
        messages = req_body.get("messages") or []
        effective_kb_k = kb_top_k if (self.config.kb_top_k > 0 and use_kb) else 0
        experiences = (
            self.store.search_experiences(
                user_prompt,
                top_k=effective_kb_k,
                min_confidence=0.70,
                min_overlap=0.18,
            )
            if effective_kb_k > 0
            else []
        )
        working_messages = self._inject_experience_memory(
            messages, experiences, kb_version
        )

        backend_payload = {
            k: v
            for k, v in req_body.items()
            if k not in (
                "bypass_cache",
                "effort",
                "stream",
                "modelbank_options",
                "collaboration_mode",
                "web_search",
            )
        }
        backend_payload["stream"] = False
        backend_payload["model"] = str(
            req_body.get("model") or self.config.backend_model
        )
        backend_payload["messages"] = working_messages

        # Normalize outbound reasoning_effort for strict upstream vLLM/standard servers
        explicit_effort = req_body.get("reasoning_effort") or req_body.get("effort")
        if explicit_effort is not None and str(explicit_effort).strip() != "":
            exp_str = str(explicit_effort).strip()
            if exp_str.lower() == "off":
                backend_payload.pop("reasoning_effort", None)
            else:
                backend_payload["reasoning_effort"] = exp_str
        else:
            eff_low = str(effort or "").strip().lower()
            if eff_low == "off" or not eff_low:
                backend_payload.pop("reasoning_effort", None)
            elif eff_low == "xhigh":
                backend_payload["reasoning_effort"] = "high"
            else:
                backend_payload["reasoning_effort"] = str(effort).strip()

        web_results: List[WebEvidenceResult] = []
        seen_turn_queries: Set[str] = set()
        force_offline = bool(req_offline or (self.config.notification_mode == "offline_only"))
        llm_sem = self._get_llm_semaphore()

        resp_obj, served_node, collab_web, collab_report = await self.collaborator.run(
            req_body=req_body,
            working_messages=working_messages,
            base_payload=backend_payload,
            user_prompt=user_prompt,
            invoke_backend=self._call_backend_chat,
            force_offline=force_offline,
            llm_semaphore=llm_sem,
        )
        if collab_web:
            web_results.extend(collab_web)

        for _ in range(max(0, int(self.config.max_tool_rounds))):
            choices = resp_obj.get("choices") or []
            if not choices or not isinstance(choices[0], dict):
                break
            assistant_msg = choices[0].get("message") or {}
            search_query, search_tc_id = _extract_web_search_call(assistant_msg)
            if not search_query:
                break
            norm_sq = " ".join(search_query.lower().split())
            if norm_sq in seen_turn_queries:
                break
            seen_turn_queries.add(norm_sq)

            # Execute web search OUTSIDE llm_semaphore; skip live network fetch when force_offline
            web_res = await self.web_gateway.search(
                search_query, force_offline=force_offline
            )
            web_results.append(web_res)

            asst_hist: Dict[str, Any] = {
                "role": "assistant",
                "content": str(assistant_msg.get("content") or ""),
            }
            if isinstance(assistant_msg.get("tool_calls"), list) and assistant_msg["tool_calls"]:
                asst_hist["tool_calls"] = assistant_msg["tool_calls"]
            working_messages.append(asst_hist)
            if web_res.evidence_xml:
                tool_payload = web_res.evidence_xml
            else:
                tool_payload = json.dumps(
                    {
                        "status": web_res.status,
                        "circuit_state": web_res.circuit_state,
                        "note": "Web search unavailable; answer cleanly using verified local knowledge.",
                    },
                    ensure_ascii=False,
                )
            tool_hist: Dict[str, Any] = {
                "role": "tool",
                "name": "web_search",
                "content": tool_payload,
            }
            if search_tc_id:
                tool_hist["tool_call_id"] = search_tc_id
            working_messages.append(tool_hist)
            backend_payload["messages"] = working_messages
            async with llm_sem:
                resp_obj, served_node = await self._call_backend_chat(backend_payload)

        resp_obj, tool_guard_meta, tool_guard_hdr = normalize_and_guard_tool_calls(
            resp_obj,
            req_body,
            block_destructive=self.config.block_destructive_tool_calls,
        )
        if tool_guard_meta.get("flagged_destructive"):
            await asyncio.to_thread(
                self.store.log_audit,
                "tool_guard_destructive_flagged",
                {
                    "flagged": tool_guard_meta["flagged_destructive"],
                    "blocked": tool_guard_meta.get("blocked_destructive", []),
                    "context_bucket": context_bucket,
                },
            )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        final_obj, resp_headers = self._apply_notification_mode(
            response_obj=resp_obj,
            web_results=web_results,
            kb_hits=len(experiences),
            context_bucket=context_bucket,
            arm_id=arm_id,
            backend_node=served_node,
            collab_report=collab_report,
            tool_guard_meta=tool_guard_meta,
            tool_guard_header=tool_guard_hdr,
            force_offline=force_offline,
        )

        self.bandit.record_outcome(
            context_bucket=context_bucket,
            arm_id=arm_id,
            outcome_score=0.25,
            latency_ms=elapsed_ms,
        )

        if cache_eligible and self.config.response_cache_ttl_s > 0:
            await asyncio.to_thread(
                self.store.put_response_cache,
                cache_key,
                user_prompt,
                effort,
                kb_version,
                {"body": final_obj, "headers": resp_headers},
                self.config.response_cache_ttl_s,
            )

        if allow_prefetch and not force_offline:
            wm = await asyncio.to_thread(self.store.check_resource_watermarks)
            if not wm["ram_pressure_active"] and not wm["disk_growth_frozen"]:
                ans_text = ""
                ch0 = (final_obj.get("choices") or [{}])[0]
                if isinstance(ch0, dict):
                    ans_text = str((ch0.get("message") or {}).get("content") or "")
                for p_task in self.prefetcher.maybe_schedule(
                    user_prompt=user_prompt,
                    assistant_answer=ans_text,
                    active_requests=self._active_requests,
                ):
                    self._track_task(p_task)

        return final_obj, resp_headers

    async def handle_chat_completions(
        self, req_body: Dict[str, Any]
    ) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        self.total_chat_requests += 1
        messages = req_body.get("messages")
        if not isinstance(messages, list) or not messages:
            return (
                400,
                {"X-ModelBank-Mode": self.config.notification_mode},
                {"error": {"message": "'messages' must be a non-empty list"}},
            )

        user_prompt = _extract_user_prompt(messages)
        canonical_prompt = _canonicalize_messages(messages)
        model_name = str(req_body.get("model") or self.config.backend_model)
        temperature = _parse_finite_float(req_body.get("temperature", 0.0), "temperature", default=0.0)
        bypass_cache = bool(req_body.get("bypass_cache", False))
        opts = req_body.get("modelbank_options") if isinstance(req_body.get("modelbank_options"), dict) else {}
        req_offline = (
            (self.config.notification_mode == "offline_only")
            or (req_body.get("web_search") is False)
            or (opts.get("web_search") is False)
            or bool(opts.get("offline_only"))
        )
        use_kb = opts.get("use_kb", True) is not False
        allow_prefetch = (not req_offline) and (opts.get("prefetch") is not False)

        context_bucket, arm = self.bandit.select_arm(
            user_prompt, offline_only=req_offline
        )
        explicit_effort = req_body.get("reasoning_effort") or req_body.get("effort")
        effort = str(explicit_effort or arm.effort)
        collab_mode = self.collaborator.resolve_mode(req_body)
        cache_effort = f"{explicit_effort or 'auto'}|collab={collab_mode}"
        kb_top_k = max(self.config.kb_top_k, arm.kb_top_k) if (self.config.kb_top_k > 0 and use_kb) else 0
        kb_version = self.store.get_kb_version()
        iso_fields = {
            "tools": req_body.get("tools"),
            "tool_choice": req_body.get("tool_choice"),
            "response_format": req_body.get("response_format"),
            "screen_size": opts.get("screen_size"),
            "block_destructive": opts.get("block_destructive"),
            "max_tokens": req_body.get("max_tokens"),
            "max_completion_tokens": req_body.get("max_completion_tokens"),
            "offline": req_offline,
            "use_kb": use_kb,
        }
        extra_salt = hashlib.sha256(
            json.dumps(iso_fields, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
        ).hexdigest()
        cache_key = self.store.make_response_cache_key(
            canonical_prompt,
            cache_effort,
            kb_version,
            model=model_name,
            extra_salt=extra_salt,
        )
        cache_eligible = (temperature <= 0.3) and (not bypass_cache)

        # 1) Tier-0 RAMDisk -> Tier-1 NVMe Disk Response Cache Lookup
        if cache_eligible:
            cached, tier = await asyncio.to_thread(
                self.store.get_response_cache_with_tier, cache_key
            )
            if cached is not None:
                self.response_cache_hits += 1
                if tier == "ram_response":
                    self.ram_cache_hits += 1
                else:
                    self.disk_cache_hits += 1
                self.store.log_audit(
                    "cache_hit",
                    {
                        "tier": tier,
                        "context_bucket": context_bucket,
                        "kb_version": kb_version,
                    },
                )
                body = copy.deepcopy(cached.get("body", cached))
                if isinstance(body.get("modelbank_meta"), dict):
                    body["modelbank_meta"]["cache_hit"] = tier
                    body["modelbank_meta"]["cached"] = True
                hdrs = dict(cached.get("headers") or {})
                hdrs["X-ModelBank-Mode"] = self.config.notification_mode
                hdrs["X-ModelBank-Cache-Hit"] = tier
                hdrs["X-ModelBank-Single-Flight"] = "miss"
                hdrs["X-ModelBank-Circuit-State"] = self.web_gateway.circuit_state
                hdrs.setdefault("X-ModelBank-Search-Used", "false")
                hdrs.setdefault("X-ModelBank-Trust-Score", "1.00")
                hdrs.setdefault("X-ModelBank-Backend-Node", "cache")
                return 200, hdrs, body

        # 2) Single-Flight Request Coalescing (100 concurrent identical queries -> 1 backend call)
        if self.config.enable_single_flight and cache_eligible:
            existing_fut = self._inflight.get(cache_key)
            if existing_fut is not None:
                self.single_flight_coalesced += 1
                body, hdrs = await asyncio.shield(existing_fut)
                out_body = copy.deepcopy(body)
                if isinstance(out_body.get("modelbank_meta"), dict):
                    out_body["modelbank_meta"]["cache_hit"] = "single_flight"
                out_hdrs = dict(hdrs)
                out_hdrs["X-ModelBank-Single-Flight"] = "coalesced"
                out_hdrs["X-ModelBank-Cache-Hit"] = "single_flight"
                return 200, out_hdrs, out_body

            loop = asyncio.get_running_loop()
            leader_fut: asyncio.Future = loop.create_future()
            self._inflight[cache_key] = leader_fut
            try:
                body, hdrs = await self._execute_completion(
                    req_body=req_body,
                    user_prompt=user_prompt,
                    context_bucket=context_bucket,
                    arm_id=arm.arm_id,
                    effort=effort,
                    kb_top_k=kb_top_k,
                    kb_version=kb_version,
                    cache_key=cache_key,
                    cache_eligible=cache_eligible,
                    req_offline=req_offline,
                    use_kb=use_kb,
                    allow_prefetch=allow_prefetch,
                )
                if not leader_fut.done():
                    leader_fut.set_result((body, hdrs))
                out_hdrs = dict(hdrs)
                out_hdrs["X-ModelBank-Single-Flight"] = "leader"
                return 200, out_hdrs, copy.deepcopy(body)
            except BaseException as exc:
                if not leader_fut.done():
                    leader_fut.set_exception(exc)
                    if not leader_fut.cancelled():
                        leader_fut.exception()
                raise
            finally:
                self._inflight.pop(cache_key, None)

        # 3) Direct execution (uncacheable / single-flight disabled)
        body, hdrs = await self._execute_completion(
            req_body=req_body,
            user_prompt=user_prompt,
            context_bucket=context_bucket,
            arm_id=arm.arm_id,
            effort=effort,
            kb_top_k=kb_top_k,
            kb_version=kb_version,
            cache_key=cache_key,
            cache_eligible=cache_eligible,
            req_offline=req_offline,
            use_kb=use_kb,
            allow_prefetch=allow_prefetch,
        )
        return 200, hdrs, body

    # ------------------------------------------------------------------
    # Evolution, Knowledge, Expert & Hot-Plug Backend Endpoints
    # ------------------------------------------------------------------
    async def handle_feedback(
        self, req_body: Dict[str, Any]
    ) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        prompt = str(req_body.get("prompt") or "").strip()
        response = str(req_body.get("response") or "").strip()
        rating = _parse_int(req_body.get("rating", 0), "rating", default=0)
        correction = str(req_body.get("correction") or "").strip()
        domain = str(req_body.get("domain") or "general").strip()
        context_bucket = str(
            req_body.get("context_bucket")
            or self.bandit.classify_context(prompt)
        )
        arm_id = str(req_body.get("arm_id") or "balanced_kb")
        latency_ms = _parse_finite_float(req_body.get("latency_ms", 0.0), "latency_ms", default=0.0)
        if latency_ms < 0.0:
            return 400, {}, {"error": {"message": "'latency_ms' must be a finite non-negative number"}}
        effort = str(req_body.get("effort") or "high")

        if not prompt:
            return 400, {}, {"error": {"message": "'prompt' is required"}}

        outcome = 1.0 if rating > 0 else (-1.0 if rating < 0 else 0.0)
        bandit_reward = self.bandit.record_outcome(
            context_bucket=context_bucket,
            arm_id=arm_id,
            outcome_score=outcome,
            latency_ms=latency_ms,
        )

        exp_id = self.distiller.distill_and_store(
            prompt=prompt,
            response=response,
            rating=rating,
            correction=correction,
            domain=domain,
        )

        rpo_pair_id: Optional[int] = None
        chosen_content = str(req_body.get("chosen_content") or correction).strip()
        rejected_content = str(req_body.get("rejected_content") or response).strip()
        if chosen_content and rejected_content and chosen_content != rejected_content:
            rpo_pair_id = self.store.enqueue_rpo_pair(
                prompt=prompt,
                chosen_reasoning=str(req_body.get("chosen_reasoning") or ""),
                chosen_content=chosen_content,
                rejected_reasoning=str(req_body.get("rejected_reasoning") or ""),
                rejected_content=rejected_content,
                domain=domain,
                effort=effort,
                verifier_tag=str(
                    req_body.get("verifier_tag")
                    or ("user_correction" if correction else "user_feedback")
                ),
            )

        self.store.log_audit(
            "feedback_recorded",
            {
                "context_bucket": context_bucket,
                "arm_id": arm_id,
                "rating": rating,
                "experience_id": exp_id,
                "rpo_pair_id": rpo_pair_id,
            },
        )
        return (
            200,
            {"X-ModelBank-Mode": self.config.notification_mode},
            {
                "status": "ok",
                "context_bucket": context_bucket,
                "arm_id": arm_id,
                "bandit_reward": bandit_reward,
                "experience_id": exp_id,
                "rpo_pair_id": rpo_pair_id,
                "kb_version": self.store.get_kb_version(),
            },
        )

    async def handle_media_generation(
        self,
        expert_name: str,
        req_body: Dict[str, Any],
    ) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        """Handle standard POST /v1/images/generations and POST /v1/videos/generations via OmniExpertCoordinator."""
        prompt = str(req_body.get("prompt") or "").strip()
        if not prompt:
            return (
                400,
                {"X-ModelBank-Mode": self.config.notification_mode},
                {"error": {"message": "'prompt' is required"}},
            )

        params = {
            k: v
            for k, v in req_body.items()
            if k not in ("prompt", "bypass_cache")
        }
        invoke_args: Dict[str, Any] = {"prompt": prompt}
        if params:
            invoke_args["params"] = params

        result = await self.omni_experts.invoke(
            expert_name=expert_name,
            args=invoke_args,
            bypass_cache=bool(req_body.get("bypass_cache", False)),
        )

        raw_out = result.output if isinstance(result.output, dict) else {"result": result.output}
        if isinstance(raw_out.get("data"), list):
            data_items = raw_out["data"]
        else:
            item: Dict[str, Any] = {"revised_prompt": prompt}
            if "url" in raw_out:
                item["url"] = raw_out["url"]
            elif "artifact_url" in raw_out:
                item["url"] = raw_out["artifact_url"]
            if "b64_json" in raw_out:
                item["b64_json"] = raw_out["b64_json"]
            if "fallback_strategy" in raw_out:
                item["fallback_strategy"] = raw_out["fallback_strategy"]
            if result.note:
                item["note"] = result.note
            data_items = [item]

        payload = {
            "created": int(time.time()),
            "data": data_items,
            "modelbank_meta": {
                "expert": result.expert,
                "modality": result.modality,
                "status": result.status,
                "cached": result.cached,
                "circuit_state": result.circuit_state,
                "latency_ms": result.latency_ms,
                "note": result.note,
            },
        }
        headers = {
            "X-ModelBank-Mode": self.config.notification_mode,
            "X-ModelBank-Expert": result.expert,
            "X-ModelBank-Expert-Status": result.status,
            "X-ModelBank-Cache-Hit": "omni_cache" if result.cached else "miss",
        }
        return 200, headers, payload

    async def handle_kb_ingest(
        self, req_body: Dict[str, Any]
    ) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        items = req_body.get("items")
        if items is None:
            items = [req_body]
        if not isinstance(items, list) or not items:
            return (
                400,
                {},
                {"error": {"message": "Provide a KB item or non-empty 'items' list"}},
            )
        if len(items) > _MAX_KB_BATCH_SIZE:
            return (
                400,
                {},
                {"error": {"message": f"KB batch exceeds max size ({_MAX_KB_BATCH_SIZE})"}},
            )

        ingested_ids: List[int] = []
        for item in items:
            if not isinstance(item, dict) or not item.get("content"):
                return (
                    400,
                    {},
                    {"error": {"message": "Each KB item must include 'content'"}},
                )
            conf_f = _parse_finite_float(item.get("confidence", 0.95), "confidence", default=0.95)
            exp_id = await asyncio.to_thread(
                self.store.upsert_experience,
                str(item.get("category") or "enterprise_kb"),
                str(item.get("title") or "private_fact"),
                str(item.get("content") or ""),
                str(item.get("keywords") or ""),
                str(item.get("source") or "admin_kb"),
                conf_f,
                bool(item.get("supersede_existing", True)),
            )
            ingested_ids.append(exp_id)

        self.store.log_audit(
            "kb_ingest", {"count": len(ingested_ids), "ids": ingested_ids}
        )
        return (
            200,
            {"X-ModelBank-Mode": self.config.notification_mode},
            {
                "status": "ok",
                "ingested_ids": ingested_ids,
                "kb_version": self.store.get_kb_version(),
            },
        )

    async def handle_add_backend(
        self, req_body: Dict[str, Any]
    ) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        node_id = str(req_body.get("node_id") or "").strip()
        base_url = str(req_body.get("base_url") or "").strip()
        if not node_id or not base_url:
            return (
                400,
                {},
                {"error": {"message": "'node_id' and 'base_url' are required"}},
            )
        weight_f = _parse_finite_float(req_body.get("weight", 1.0), "weight", default=1.0)
        if weight_f <= 0.0:
            return 400, {}, {"error": {"message": "'weight' must be finite and > 0"}}
        max_conc = max(1, min(4096, _parse_int(req_body.get("max_concurrent", self.config.max_concurrent_llm), "max_concurrent", default=self.config.max_concurrent_llm)))
        node = BackendNode(
            node_id=node_id,
            base_url=base_url,
            backend_type=str(req_body.get("backend_type") or "custom"),
            weight=weight_f,
            max_concurrent=max_conc,
            api_key=str(req_body.get("api_key") or ""),
            model=str(req_body.get("model") or ""),
            enabled=bool(req_body.get("enabled", True)),
            allow_private=self.config.allow_private_backends,
        )
        replace = bool(req_body.get("replace", False))
        self.backend_pool.add_node(node, replace=replace)
        return (
            200,
            {"X-ModelBank-Mode": self.config.notification_mode},
            {
                "status": "ok",
                "node": node.to_dict(self.config.backend_cb_recovery_timeout_s),
                "backends": self.backend_pool.list_nodes(),
            },
        )

    async def handle_remove_backend(
        self, node_id: str, timeout_s: Optional[float] = None
    ) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        try:
            report = await self.backend_pool.drain_and_remove_node(
                node_id=node_id,
                timeout_s=float(
                    timeout_s
                    if timeout_s is not None
                    else self.config.backend_drain_timeout_s
                ),
            )
        except KeyError:
            return (
                404,
                {"X-ModelBank-Mode": self.config.notification_mode},
                {"error": {"message": f"Backend node '{node_id}' not found"}},
            )
        return (
            200,
            {"X-ModelBank-Mode": self.config.notification_mode},
            {
                "status": "ok",
                **report,
                "backends": self.backend_pool.list_nodes(),
            },
        )

    def get_status_payload(self) -> Dict[str, Any]:
        total = max(1, self.total_chat_requests)
        hit_rate = round(
            (self.response_cache_hits + self.single_flight_coalesced) / float(total),
            4,
        )
        return {
            "status": "ok",
            "engine": "ModelBank",
            "version": __version__,
            "notification_mode": self.config.notification_mode,
            "uptime_s": round(time.monotonic() - self._started_at, 2),
            "inflight_requests": self._active_requests,
            "inflight_single_flight_keys": len(self._inflight),
            "total_chat_requests": self.total_chat_requests,
            "backend_invocations": self.backend_invocations,
            "response_cache_hits": self.response_cache_hits,
            "ram_cache_hits": self.ram_cache_hits,
            "disk_cache_hits": self.disk_cache_hits,
            "single_flight_coalesced": self.single_flight_coalesced,
            "cache_hit_rate": hit_rate,
            "backend_pool": self.backend_pool.get_summary(),
            "storage": self.store.get_storage_stats(),
            "web_gateway": self.web_gateway.get_metrics(),
            "prefetcher": self.prefetcher.get_metrics(),
            "omni_experts": self.omni_experts.list_experts(),
            "collaborator": self.collaborator.get_metrics(),
            "bandit_rankings": self.bandit.get_rankings(),
        }

    # ------------------------------------------------------------------
    # Admin Auth & Safe CORS Helpers
    # ------------------------------------------------------------------
    def _check_admin_auth(self, headers: Dict[str, str]) -> bool:
        """Verify Bearer / X-ModelBank-Admin-Key using constant-time hmac.compare_digest."""
        expected = self.config.admin_api_key
        if not expected:
            return True
        candidate = (headers.get("x-modelbank-admin-key") or "").strip()
        if not candidate:
            auth_hdr = (headers.get("authorization") or "").strip()
            if auth_hdr.lower().startswith("bearer "):
                candidate = auth_hdr[7:].strip()
        if not candidate:
            return False
        return hmac.compare_digest(candidate.encode("utf-8"), expected.encode("utf-8"))

    def _cors_headers(self, origin: str, path: str) -> Dict[str, str]:
        """Never emit wildcard '*' CORS (especially on /v1/modelbank/*); allow only configured or same-origin loopback."""
        clean_origin = (origin or "").strip()
        if not clean_origin or has_control_chars(clean_origin):
            return {}
        is_admin_route = path.startswith("/v1/modelbank/")
        allowed_raw = (self.config.cors_allow_origins or "").strip()
        allowed_list = [
            item.strip().rstrip("/")
            for item in allowed_raw.split(",")
            if item.strip()
        ]
        norm_origin = clean_origin.rstrip("/")
        matched = False
        if norm_origin in allowed_list:
            matched = True
        else:
            try:
                po = urllib.parse.urlparse(norm_origin)
                o_host = (po.hostname or "").lower()
                if (
                    po.scheme == "http"
                    and o_host in _LOOPBACK_HOSTS
                    and (po.port == self.bound_port or (not is_admin_route and po.port is not None))
                ):
                    matched = True
            except Exception:
                matched = False

        if not matched:
            return {"Vary": "Origin"} if not is_admin_route else {}
        return {
            "Access-Control-Allow-Origin": norm_origin,
            "Access-Control-Allow-Headers": "Content-Type, Authorization, X-ModelBank-Admin-Key",
            "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
            "Vary": "Origin",
        }

    # ------------------------------------------------------------------
    # Pure-Stdlib Asyncio HTTP/1.1 Connection Handler
    # ------------------------------------------------------------------
    @staticmethod
    async def _send_raw_http_response(
        writer: asyncio.StreamWriter,
        status_code: int,
        body: bytes,
        content_type: str,
        extra_headers: Optional[Dict[str, str]] = None,
        keep_alive: bool = False,
    ) -> None:
        try:
            reason = HTTPStatus(status_code).phrase
        except ValueError:
            reason = "OK"
        headers = {
            "Content-Type": content_type,
            "Content-Length": str(len(body)),
            "Connection": "keep-alive" if keep_alive else "close",
            "X-Content-Type-Options": "nosniff",
        }
        if extra_headers:
            for k, v in extra_headers.items():
                sk = str(k)
                sv = str(v)
                if not has_control_chars(sk) and not has_control_chars(sv):
                    headers[sk] = sv
        head = (
            f"HTTP/1.1 {status_code} {reason}\r\n"
            + "".join(f"{k}: {v}\r\n" for k, v in headers.items())
            + "\r\n"
        ).encode("utf-8")
        writer.write(head + body)
        await writer.drain()

    @classmethod
    async def _send_http_response(
        cls,
        writer: asyncio.StreamWriter,
        status_code: int,
        payload: Dict[str, Any],
        extra_headers: Optional[Dict[str, str]] = None,
        keep_alive: bool = False,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        await cls._send_raw_http_response(
            writer=writer,
            status_code=status_code,
            body=body,
            content_type="application/json; charset=utf-8",
            extra_headers=extra_headers,
            keep_alive=keep_alive,
        )

    @staticmethod
    async def _send_sse_completion(
        writer: asyncio.StreamWriter,
        payload: Dict[str, Any],
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        """Emit standard /v1/chat/completions SSE stream (including indexed delta.tool_calls + periodic drain)."""
        headers = {
            "Content-Type": "text/event-stream; charset=utf-8",
            "Cache-Control": "no-cache",
            "Connection": "close",
            "X-Content-Type-Options": "nosniff",
        }
        if extra_headers:
            for k, v in extra_headers.items():
                sk = str(k)
                sv = str(v)
                if not has_control_chars(sk) and not has_control_chars(sv):
                    headers[sk] = sv
        head = (
            "HTTP/1.1 200 OK\r\n"
            + "".join(f"{k}: {v}\r\n" for k, v in headers.items())
            + "\r\n"
        ).encode("utf-8")
        writer.write(head)

        cid = str(payload.get("id") or f"chatcmpl-{int(time.time()*1000)}")
        model = str(payload.get("model") or "ModelBank/ModelBank-MB1-Ultra")
        created = int(payload.get("created") or time.time())
        ch0 = (payload.get("choices") or [{}])[0]
        msg = ch0.get("message") or {}
        content = str(msg.get("content") or "") if msg.get("content") is not None else ""
        reasoning = str(msg.get("reasoning_content") or msg.get("reasoning") or "")
        tool_calls = msg.get("tool_calls") if isinstance(msg.get("tool_calls"), list) else []
        finish_reason = ch0.get("finish_reason") or "stop"

        def _chunk(
            delta: Dict[str, Any],
            fin: Optional[str] = None,
            meta: Optional[Dict[str, Any]] = None,
        ) -> bytes:
            obj: Dict[str, Any] = {
                "id": cid,
                "object": "chat.completion.chunk",
                "created": created,
                "model": model,
                "choices": [{"index": 0, "delta": delta, "finish_reason": fin}],
            }
            if meta is not None:
                obj["modelbank_meta"] = meta
            return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n".encode("utf-8")

        writer.write(_chunk({"role": "assistant", "content": ""}))
        chunks_written = 1

        if reasoning:
            for i in range(0, len(reasoning), 96):
                writer.write(_chunk({"reasoning_content": reasoning[i : i + 96]}))
                chunks_written += 1
                if chunks_written % 8 == 0:
                    await writer.drain()
        if content:
            for i in range(0, len(content), 96):
                writer.write(_chunk({"content": content[i : i + 96]}))
                chunks_written += 1
                if chunks_written % 8 == 0:
                    await writer.drain()
        if tool_calls:
            for tc_idx, tc in enumerate(tool_calls):
                if not isinstance(tc, dict):
                    continue
                fn = tc.get("function") or {}
                delta_tc: Dict[str, Any] = {
                    "index": tc_idx,
                    "type": str(tc.get("type") or "function"),
                    "function": {
                        "name": str(fn.get("name") or ""),
                        "arguments": str(fn.get("arguments") or "{}"),
                    },
                }
                if tc.get("id"):
                    delta_tc["id"] = str(tc["id"])
                writer.write(_chunk({"tool_calls": [delta_tc]}))
                chunks_written += 1
                if chunks_written % 8 == 0:
                    await writer.drain()

        writer.write(_chunk({}, fin=finish_reason, meta=payload.get("modelbank_meta")))
        writer.write(b"data: [DONE]\n\n")
        await writer.drain()

    async def _handle_connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self._client_writers.add(writer)
        try:
            while True:
                try:
                    req_line = await asyncio.wait_for(reader.readline(), timeout=HTTP_READ_TIMEOUT_S)
                except asyncio.TimeoutError:
                    break
                except asyncio.LimitOverrunError:
                    await self._send_http_response(
                        writer, 431, {"error": {"message": "Request line exceeds limit"}}
                    )
                    break
                if not req_line:
                    break

                line_str = req_line.decode("latin-1").strip()
                if not line_str:
                    continue
                parts = line_str.split(" ")
                if len(parts) < 2 or len(parts) > 3:
                    await self._send_http_response(
                        writer, 400, {"error": {"message": "Malformed HTTP request line"}}
                    )
                    break

                method = parts[0].upper()
                target = parts[1]
                version = parts[2].upper() if len(parts) >= 3 else "HTTP/1.1"
                parsed_url = urllib.parse.urlparse(target)
                path = parsed_url.path
                query_params = urllib.parse.parse_qs(parsed_url.query)

                headers: Dict[str, str] = {}
                content_length_values: List[str] = []
                transfer_encoding_values: List[str] = []
                header_count = 0
                header_bytes = 0
                header_error: Optional[Tuple[int, str]] = None

                while True:
                    try:
                        hline = await asyncio.wait_for(
                            reader.readline(), timeout=HTTP_READ_TIMEOUT_S
                        )
                    except asyncio.TimeoutError:
                        header_error = (408, "Header read timeout")
                        break
                    except asyncio.LimitOverrunError:
                        header_error = (431, "Header line exceeds size limit")
                        break
                    if not hline:
                        header_error = (400, "Unexpected EOF in headers")
                        break
                    if hline in (b"\r\n", b"\n"):
                        break
                    header_count += 1
                    header_bytes += len(hline)
                    if header_count > MAX_HEADER_COUNT or header_bytes > MAX_HEADER_BYTES:
                        header_error = (431, "Request headers exceed safety limits")
                        break
                    decoded = hline.decode("latin-1").rstrip("\r\n")
                    if ":" not in decoded:
                        header_error = (400, "Malformed HTTP header line")
                        break
                    raw_k, raw_v = decoded.split(":", 1)
                    if not raw_k or any(c.isspace() or ord(c) < 0x20 for c in raw_k):
                        header_error = (400, "Invalid HTTP header name")
                        break
                    if "\x00" in raw_v or "\r" in raw_v or "\n" in raw_v:
                        header_error = (400, "Invalid control character in HTTP header value")
                        break
                    hk = raw_k.lower()
                    hv = raw_v.strip()
                    if hk == "content-length":
                        content_length_values.append(hv)
                    elif hk == "transfer-encoding":
                        transfer_encoding_values.append(hv)
                    headers[hk] = hv

                if header_error is not None:
                    await self._send_http_response(
                        writer, header_error[0], {"error": {"message": header_error[1]}}
                    )
                    break

                # Smuggling checks: reject TE+CL, duplicate conflicting CL, non-digit/negative CL
                if transfer_encoding_values and content_length_values:
                    await self._send_http_response(
                        writer,
                        400,
                        {"error": {"message": "Ambiguous Transfer-Encoding and Content-Length"}},
                    )
                    break

                cl_int: Optional[int] = None
                if content_length_values:
                    uniq_cl = set(content_length_values)
                    if len(uniq_cl) > 1:
                        await self._send_http_response(
                            writer, 400, {"error": {"message": "Conflicting Content-Length headers"}}
                        )
                        break
                    cl_str = content_length_values[0]
                    if not (cl_str.isascii() and cl_str.isdigit()):
                        await self._send_http_response(
                            writer, 400, {"error": {"message": "Invalid Content-Length header"}}
                        )
                        break
                    cl_int = int(cl_str)
                    if cl_int > MAX_REQ_BYTES:
                        await self._send_http_response(
                            writer,
                            413,
                            {"error": {"message": f"Request exceeds {MAX_REQ_BYTES} byte limit"}},
                        )
                        break

                use_chunked = False
                if transfer_encoding_values:
                    te_norm = ",".join(v.lower() for v in transfer_encoding_values).strip()
                    if te_norm != "chunked":
                        await self._send_http_response(
                            writer, 400, {"error": {"message": "Unsupported Transfer-Encoding"}}
                        )
                        break
                    use_chunked = True

                conn_hdr = headers.get("connection", "").lower()
                keep_alive = (
                    (version == "HTTP/1.1" and conn_hdr != "close")
                    or (version == "HTTP/1.0" and conn_hdr == "keep-alive")
                )

                raw_body = b""
                try:
                    if use_chunked:
                        raw_body = await asyncio.wait_for(
                            _read_chunked_body(reader, max_bytes=MAX_REQ_BYTES),
                            timeout=HTTP_READ_TIMEOUT_S,
                        )
                    elif cl_int is not None and cl_int > 0:
                        raw_body = await asyncio.wait_for(
                            reader.readexactly(cl_int),
                            timeout=HTTP_READ_TIMEOUT_S,
                        )
                except asyncio.TimeoutError:
                    await self._send_http_response(
                        writer, 408, {"error": {"message": "Request body read timeout"}}
                    )
                    break
                except _PayloadTooLargeError as exc:
                    await self._send_http_response(
                        writer, 413, {"error": {"message": str(exc)}}
                    )
                    break
                except ValueError as exc:
                    await self._send_http_response(
                        writer, 400, {"error": {"message": str(exc)}}
                    )
                    break

                cors_hdrs = self._cors_headers(headers.get("origin", ""), path)

                # Static Control Plane UI & Theme CSS routes
                if method == "GET" and path in ("/", "/ui"):
                    html_doc = render_control_plane_html(
                        default_model=self.config.backend_model,
                        version=__version__,
                    ).encode("utf-8")
                    await self._send_raw_http_response(
                        writer=writer,
                        status_code=200,
                        body=html_doc,
                        content_type="text/html; charset=utf-8",
                        extra_headers={"X-ModelBank-Mode": self.config.notification_mode, **cors_hdrs},
                        keep_alive=keep_alive,
                    )
                    if not keep_alive:
                        break
                    continue

                if method == "GET" and path == "/assets/modelbank_theme.css":
                    css_bytes = load_theme_css().encode("utf-8")
                    await self._send_raw_http_response(
                        writer=writer,
                        status_code=200,
                        body=css_bytes,
                        content_type="text/css; charset=utf-8",
                        extra_headers={"X-ModelBank-Mode": self.config.notification_mode, **cors_hdrs},
                        keep_alive=keep_alive,
                    )
                    if not keep_alive:
                        break
                    continue

                # Parse JSON body ONCE per request
                parsed_body: Optional[Dict[str, Any]] = None
                parse_error: Optional[str] = None
                if method == "POST" and raw_body:
                    try:
                        loaded = json.loads(raw_body.decode("utf-8"))
                        if not isinstance(loaded, dict):
                            parse_error = "JSON body must be an object"
                        else:
                            parsed_body = loaded
                    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                        parse_error = f"Invalid JSON payload: {exc}"

                wants_stream = bool(
                    method == "POST"
                    and path == "/v1/chat/completions"
                    and isinstance(parsed_body, dict)
                    and parsed_body.get("stream")
                )

                self._active_requests += 1
                try:
                    if parse_error is not None:
                        status_code = 400
                        extra_hdrs = {}
                        resp_payload = {"error": {"message": parse_error}}
                    else:
                        status_code, extra_hdrs, resp_payload = await self._dispatch(
                            method, path, query_params, parsed_body or {}, headers
                        )
                except ValueError as exc:
                    status_code = 400
                    extra_hdrs = {}
                    resp_payload = {"error": {"message": str(exc)}}
                except Exception as exc:
                    status_code = 502
                    extra_hdrs = {"X-ModelBank-Mode": self.config.notification_mode}
                    await asyncio.to_thread(
                        self.store.log_audit,
                        "http_upstream_error",
                        {"path": path, "error_type": type(exc).__name__, "detail": str(exc)[:240]},
                    )
                    resp_payload = {
                        "error": {"message": f"Upstream backend error ({type(exc).__name__})"}
                    }
                finally:
                    self._active_requests -= 1

                merged_hdrs = {**cors_hdrs, **extra_hdrs}
                if wants_stream and status_code == 200:
                    await self._send_sse_completion(
                        writer, resp_payload, extra_headers=merged_hdrs
                    )
                    break

                await self._send_http_response(
                    writer,
                    status_code,
                    resp_payload,
                    extra_headers=merged_hdrs,
                    keep_alive=keep_alive,
                )
                if not keep_alive:
                    break
        except (ConnectionResetError, BrokenPipeError, asyncio.IncompleteReadError):
            pass
        finally:
            self._client_writers.discard(writer)
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    async def _dispatch(
        self,
        method: str,
        path: str,
        query_params: Dict[str, List[str]],
        body: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None,
    ) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        hdrs = headers or {}
        if method == "OPTIONS":
            return 200, {}, {"status": "ok"}

        if method == "GET" and path == "/health":
            return (
                200,
                {"X-ModelBank-Mode": self.config.notification_mode},
                {
                    "status": "healthy",
                    "engine": "ModelBank",
                    "version": __version__,
                    "mode": self.config.notification_mode,
                    "circuit_state": self.web_gateway.circuit_state,
                    "kb_version": self.store.get_kb_version(),
                    "healthy_backends": self.backend_pool.get_summary()["healthy_nodes"],
                },
            )

        if method == "GET" and path == "/v1/modelbank/status":
            status_payload = await asyncio.to_thread(self.get_status_payload)
            return (
                200,
                {"X-ModelBank-Mode": self.config.notification_mode},
                status_payload,
            )

        if method == "GET" and path == "/v1/modelbank/collaborator":
            return (
                200,
                {"X-ModelBank-Mode": self.config.notification_mode},
                {
                    "status": "ok",
                    "collaborator": self.collaborator.get_metrics(),
                },
            )

        if method == "POST" and path == "/v1/chat/completions":
            return await self.handle_chat_completions(body)

        if method == "POST" and path == "/v1/images/generations":
            return await self.handle_media_generation("image_gen", body)

        if method == "POST" and path == "/v1/videos/generations":
            return await self.handle_media_generation("video_gen", body)

        if method == "POST" and path == "/v1/modelbank/feedback":
            if not self._check_admin_auth(hdrs):
                return (
                    401,
                    {"WWW-Authenticate": "Bearer"},
                    {"error": {"message": "Unauthorized: valid admin API key required"}},
                )
            return await self.handle_feedback(body)

        if method == "GET" and path == "/v1/modelbank/backends":
            return (
                200,
                {"X-ModelBank-Mode": self.config.notification_mode},
                {
                    "status": "ok",
                    "count": len(self.backend_pool),
                    "backends": self.backend_pool.list_nodes(),
                },
            )

        if method == "POST" and path == "/v1/modelbank/backends":
            if not self._check_admin_auth(hdrs):
                return (
                    401,
                    {"WWW-Authenticate": "Bearer"},
                    {"error": {"message": "Unauthorized: valid admin API key required"}},
                )
            return await self.handle_add_backend(body)

        if method == "DELETE" and path.startswith("/v1/modelbank/backends/"):
            if not self._check_admin_auth(hdrs):
                return (
                    401,
                    {"WWW-Authenticate": "Bearer"},
                    {"error": {"message": "Unauthorized: valid admin API key required"}},
                )
            node_id = urllib.parse.unquote(path[len("/v1/modelbank/backends/") :]).strip("/")
            if not node_id:
                return 400, {}, {"error": {"message": "Missing node_id in URL path"}}
            timeout_override: Optional[float] = None
            if "timeout_s" in query_params and query_params["timeout_s"]:
                timeout_override = _parse_finite_float(query_params["timeout_s"][0], "timeout_s")
                if timeout_override <= 0.0:
                    return 400, {}, {"error": {"message": "'timeout_s' must be finite and > 0"}}
            return await self.handle_remove_backend(node_id, timeout_s=timeout_override)

        if method == "GET" and path == "/v1/modelbank/experts":
            return (
                200,
                {"X-ModelBank-Mode": self.config.notification_mode},
                {
                    "status": "ok",
                    "experts": self.omni_experts.list_experts(),
                    "tool_schemas": self.omni_experts.get_tool_schemas(),
                },
            )

        if method == "POST" and path == "/v1/modelbank/experts":
            if not self._check_admin_auth(hdrs):
                return (
                    401,
                    {"WWW-Authenticate": "Bearer"},
                    {"error": {"message": "Unauthorized: valid admin API key required"}},
                )
            if not body.get("name") or not body.get("modality"):
                return (
                    400,
                    {},
                    {"error": {"message": "Expert requires 'name' and 'modality'"}},
                )
            exp_timeout = _parse_finite_float(body.get("timeout_s", 30.0), "timeout_s", default=30.0)
            if exp_timeout <= 0.0 or exp_timeout > 300.0:
                return 400, {}, {"error": {"message": "Expert 'timeout_s' must be finite in (0, 300]"}}
            exp_conc = max(1, min(64, _parse_int(body.get("max_concurrent", 4), "max_concurrent", default=4)))
            spec = ExpertSpec(
                name=str(body["name"]),
                modality=str(body["modality"]),
                description=str(body.get("description") or "")[:500],
                endpoint_url=str(body.get("endpoint_url") or ""),
                timeout_s=exp_timeout,
                max_concurrent=exp_conc,
                fallback_strategy=str(body.get("fallback_strategy") or "native_programmatic"),
                enabled=bool(body.get("enabled", True)),
                allow_private=self.config.allow_private_backends,
            )
            self.omni_experts.register_expert(spec)
            return (
                200,
                {"X-ModelBank-Mode": self.config.notification_mode},
                {"status": "ok", "experts": self.omni_experts.list_experts()},
            )

        if method == "POST" and path == "/v1/modelbank/kb":
            if not self._check_admin_auth(hdrs):
                return (
                    401,
                    {"WWW-Authenticate": "Bearer"},
                    {"error": {"message": "Unauthorized: valid admin API key required"}},
                )
            return await self.handle_kb_ingest(body)

        return 404, {}, {"error": {"message": f"Not found: {method} {path}"}}


async def run_server(config: ModelBankConfig) -> None:
    """Start ModelBank server and run until interrupted."""
    engine = ModelBankServer(config)
    host, port = await engine.start()
    ram_mode = engine.ram_cache.mode if engine.ram_cache is not None else "disabled"
    print(
        f"[ModelBank Engine v{__version__}] Serving on http://{host}:{port} (UI: http://{host}:{port}/) | "
        f"backend={config.backend_base_url} | mode={config.notification_mode} | "
        f"ram_cache={ram_mode} | data_dir={config.data_dir}",
        flush=True,
    )
    try:
        while True:
            await asyncio.sleep(3600)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        await engine.stop()


def _parse_args() -> ModelBankConfig:
    ap = argparse.ArgumentParser(description="ModelBank High-Concurrency Serving Engine")
    ap.add_argument("--config", default="", help="Path to JSON ModelBankConfig file")
    ap.add_argument("--host", default=None)
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--backend", "--backend-url", dest="backend_url", default=None)
    ap.add_argument("--backend-model", default=None)
    ap.add_argument("--backend-type", default=None)
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--ramdisk-dir", default=None)
    ap.add_argument("--max-ram-cache-mb", type=float, default=None)
    ap.add_argument(
        "--mode",
        choices=("offline_only", "hybrid_badge", "silent_audited"),
        default=None,
    )
    ap.add_argument(
        "--collaboration-mode",
        choices=VALID_COLLABORATION_MODES,
        default=None,
    )
    args = ap.parse_args()

    cfg = ModelBankConfig.load(args.config) if args.config else ModelBankConfig()
    if args.host is not None:
        cfg.host = args.host
    if args.port is not None:
        cfg.port = args.port
    if args.backend_url is not None:
        cfg.backend_base_url = args.backend_url.rstrip("/")
    if args.backend_model is not None:
        cfg.backend_model = args.backend_model
    if args.backend_type is not None:
        cfg.backend_type = args.backend_type
    if args.data_dir is not None:
        cfg.data_dir = args.data_dir
    if args.ramdisk_dir is not None:
        cfg.ramdisk_dir = args.ramdisk_dir
    if args.max_ram_cache_mb is not None:
        cfg.max_ram_cache_mb = args.max_ram_cache_mb
    if args.mode is not None:
        cfg.notification_mode = args.mode
    if args.collaboration_mode is not None:
        cfg.collaboration_mode = args.collaboration_mode
    cfg.__post_init__()
    return cfg


if __name__ == "__main__":
    asyncio.run(run_server(_parse_args()))
