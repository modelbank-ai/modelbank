"""High-Concurrency Pure-Stdlib Asyncio HTTP/1.1 Serving Engine for ModelBank."""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import re
import ssl
import time
import urllib.parse
from http import HTTPStatus
from typing import Any, Callable, Coroutine, Dict, List, Optional, Set, Tuple

from .backend_pool import BackendNode, HotPlugBackendPool
from .collaborator import CollaborationReport, MultiExpertCollaborator
from .config import VALID_COLLABORATION_MODES, ModelBankConfig
from .evolve_loop import (
    AdaptiveBanditRouter,
    ExperienceDistiller,
    OfflineLoRAEvolver,
    SpeculativePrefetcher,
)
from .omni_experts import ExpertSpec, OmniExpertCoordinator
from .ram_cache import RamDiskHotCache
from .storage import DiskEvolveStore, normalize_text
from .tool_guard import normalize_and_guard_tool_calls
from .ui import load_theme_css, render_control_plane_html
from .web_guard import BaseSearchProvider, CrashProofWebGateway, WebEvidenceResult

__version__ = "1.0.0"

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


def _extract_web_search_query(message: Dict[str, Any]) -> Optional[str]:
    """Detect XML or JSON structured web_search tool calls in an assistant message."""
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
                    return q

    content = str(message.get("content") or "")
    if "<tool_call>" not in content:
        return None

    m = _XML_WEB_SEARCH_RE.search(content)
    if m:
        inner = m.group(1)
        params = {
            k.strip().lower(): v.strip() for k, v in _XML_PARAM_RE.findall(inner)
        }
        q = params.get("query") or params.get("q") or ""
        if q:
            return q

    jm = _JSON_TOOL_CALL_RE.search(content)
    if jm:
        try:
            obj = json.loads(jm.group(1))
            if str(obj.get("name") or "").strip().lower() == "web_search":
                args = obj.get("arguments") or {}
                if isinstance(args, str):
                    args = json.loads(args)
                q = str(args.get("query") or args.get("q") or "").strip()
                if q:
                    return q
        except Exception:
            pass
    return None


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
    """Deterministic serialization of conversation messages for cache keying."""
    normalized = []
    for m in messages:
        role = str(m.get("role") or "")
        content = m.get("content")
        if isinstance(content, str):
            c_norm = normalize_text(content)
        else:
            c_norm = json.dumps(content, sort_keys=True, ensure_ascii=False)
        normalized.append(f"{role}:{c_norm}")
    return "\n".join(normalized)


async def _read_chunked_body(reader: asyncio.StreamReader) -> bytes:
    chunks: List[bytes] = []
    while True:
        line = await reader.readline()
        if not line:
            break
        size_token = line.split(b";", 1)[0].strip()
        if not size_token:
            continue
        chunk_size = int(size_token, 16)
        if chunk_size == 0:
            while True:
                trailer = await reader.readline()
                if not trailer or trailer in (b"\r\n", b"\n"):
                    break
            break
        data = await reader.readexactly(chunk_size)
        chunks.append(data)
        await reader.readexactly(2)
    return b"".join(chunks)


async def async_http_post_json(
    url: str,
    payload: Dict[str, Any],
    headers: Optional[Dict[str, str]] = None,
    timeout_s: float = 120.0,
) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
    """Pure-stdlib non-blocking asyncio HTTP/1.1 POST JSON client (zero thread-pool limits)."""
    parsed = urllib.parse.urlparse(url)
    scheme = (parsed.scheme or "http").lower()
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if scheme == "https" else 80)
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"

    body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req_headers = {
        "Host": f"{host}:{port}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Content-Length": str(len(body_bytes)),
        "Connection": "close",
    }
    if headers:
        req_headers.update(headers)

    header_lines = [f"POST {path} HTTP/1.1"] + [
        f"{k}: {v}" for k, v in req_headers.items()
    ]
    raw_req = ("\r\n".join(header_lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    async def _exchange() -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        ssl_ctx = ssl.create_default_context() if scheme == "https" else None
        reader, writer = await asyncio.open_connection(host, port, ssl=ssl_ctx)
        try:
            writer.write(raw_req)
            await writer.drain()

            status_line = await reader.readline()
            if not status_line:
                raise ConnectionError("Empty HTTP response from backend")
            parts = status_line.decode("latin-1").strip().split(" ", 2)
            status_code = int(parts[1]) if len(parts) >= 2 else 502

            resp_headers: Dict[str, str] = {}
            while True:
                hline = await reader.readline()
                if not hline or hline in (b"\r\n", b"\n"):
                    break
                decoded = hline.decode("latin-1").strip()
                if ":" in decoded:
                    k, v = decoded.split(":", 1)
                    resp_headers[k.strip().lower()] = v.strip()

            te = resp_headers.get("transfer-encoding", "").lower()
            if "chunked" in te:
                resp_body = await _read_chunked_body(reader)
            elif "content-length" in resp_headers:
                cl = int(resp_headers["content-length"])
                resp_body = await reader.readexactly(cl) if cl > 0 else b""
            else:
                resp_body = await reader.read()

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

    async def start(self) -> Tuple[str, int]:
        self._started_at = time.monotonic()
        self._llm_semaphore = asyncio.Semaphore(self.config.max_concurrent_llm)
        self._server = await asyncio.start_server(
            self._handle_connection,
            host=self.config.host,
            port=self.config.port,
            backlog=256,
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
            asyncio.create_task(self.web_gateway.probe_startup_connectivity())
        return self.bound_host, self.bound_port

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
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

            try:
                status, _, data = await async_http_post_json(
                    url=url,
                    payload=req_payload,
                    headers=headers,
                    timeout_s=self.config.backend_timeout_s,
                )
                if status >= 500:
                    raise RuntimeError(f"Backend[{node.node_id}] HTTP {status}: {data}")
                if status >= 400:
                    self.backend_pool.release_node(node.node_id, success=True)
                    raise ValueError(f"Backend client error HTTP {status}: {data}")
                self.backend_pool.release_node(node.node_id, success=True)
                return data, node.node_id
            except ValueError:
                raise
            except Exception as exc:
                self.backend_pool.release_node(
                    node.node_id, success=False, error=f"{type(exc).__name__}: {exc}"
                )
                tried.add(node.node_id)
                last_exc = exc
                if attempt + 1 < max_attempts:
                    await asyncio.sleep(0.03 * (attempt + 1))

        raise RuntimeError(
            f"All backend pool nodes unavailable after {max_attempts} attempts: {last_exc}"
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
            f"- [source={e['source']}, conf={float(e['confidence']):.2f}, title={e['title']}] {e['content']}"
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
    ) -> Tuple[Dict[str, Any], Dict[str, str]]:
        mode = self.config.notification_mode
        search_used = len(web_results) > 0 and mode != "offline_only"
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
    ) -> Tuple[Dict[str, Any], Dict[str, str]]:
        t0 = time.perf_counter()
        messages = req_body.get("messages") or []
        effective_kb_k = kb_top_k if self.config.kb_top_k > 0 else 0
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
            if k not in ("bypass_cache", "effort", "stream", "modelbank_options", "collaboration_mode")
        }
        backend_payload["stream"] = False
        backend_payload["model"] = str(
            req_body.get("model") or self.config.backend_model
        )
        backend_payload["messages"] = working_messages
        backend_payload.setdefault("reasoning_effort", effort)

        web_results: List[WebEvidenceResult] = []
        seen_turn_queries: Set[str] = set()
        force_offline = self.config.notification_mode == "offline_only"

        async with self._get_llm_semaphore():
            resp_obj, served_node, collab_web, collab_report = await self.collaborator.run(
                req_body=req_body,
                working_messages=working_messages,
                base_payload=backend_payload,
                user_prompt=user_prompt,
                invoke_backend=self._call_backend_chat,
                force_offline=force_offline,
            )
            if collab_web:
                web_results.extend(collab_web)

            for _ in range(max(0, int(self.config.max_tool_rounds))):
                choices = resp_obj.get("choices") or []
                if not choices or not isinstance(choices[0], dict):
                    break
                assistant_msg = choices[0].get("message") or {}
                search_query = _extract_web_search_query(assistant_msg)
                if not search_query:
                    break
                norm_sq = " ".join(search_query.lower().split())
                if norm_sq in seen_turn_queries:
                    break
                seen_turn_queries.add(norm_sq)

                web_res = await self.web_gateway.search(
                    search_query, force_offline=force_offline
                )
                web_results.append(web_res)

                working_messages.append(
                    {
                        "role": "assistant",
                        "content": str(assistant_msg.get("content") or ""),
                    }
                )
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
                working_messages.append(
                    {
                        "role": "tool",
                        "name": "web_search",
                        "content": tool_payload,
                    }
                )
                backend_payload["messages"] = working_messages
                resp_obj, served_node = await self._call_backend_chat(backend_payload)

        resp_obj, tool_guard_meta, tool_guard_hdr = normalize_and_guard_tool_calls(
            resp_obj, req_body
        )
        if tool_guard_meta.get("flagged_destructive"):
            self.store.log_audit(
                "tool_guard_destructive_flagged",
                {
                    "flagged": tool_guard_meta["flagged_destructive"],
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
        )

        self.bandit.record_outcome(
            context_bucket=context_bucket,
            arm_id=arm_id,
            outcome_score=0.25,
            latency_ms=elapsed_ms,
        )

        if cache_eligible and self.config.response_cache_ttl_s > 0:
            self.store.put_response_cache(
                cache_key=cache_key,
                prompt_preview=user_prompt,
                effort=effort,
                kb_version=kb_version,
                response_obj={"body": final_obj, "headers": resp_headers},
                ttl_s=self.config.response_cache_ttl_s,
            )

        wm = self.store.check_resource_watermarks()
        if not wm["ram_pressure_active"] and not wm["disk_growth_frozen"]:
            ans_text = ""
            ch0 = (final_obj.get("choices") or [{}])[0]
            if isinstance(ch0, dict):
                ans_text = str((ch0.get("message") or {}).get("content") or "")
            self.prefetcher.maybe_schedule(
                user_prompt=user_prompt,
                assistant_answer=ans_text,
                active_requests=self._active_requests,
            )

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
        temperature = float(req_body.get("temperature", 0.0) or 0.0)
        bypass_cache = bool(req_body.get("bypass_cache", False))
        offline_only = self.config.notification_mode == "offline_only"

        context_bucket, arm = self.bandit.select_arm(
            user_prompt, offline_only=offline_only
        )
        explicit_effort = req_body.get("reasoning_effort") or req_body.get("effort")
        effort = str(explicit_effort or arm.effort)
        collab_mode = self.collaborator.resolve_mode(req_body)
        cache_effort = f"{explicit_effort or 'auto'}|collab={collab_mode}"
        kb_top_k = max(self.config.kb_top_k, arm.kb_top_k) if self.config.kb_top_k > 0 else 0
        kb_version = self.store.get_kb_version()
        cache_key = self.store.make_response_cache_key(
            canonical_prompt, cache_effort, kb_version, model=model_name
        )
        cache_eligible = (temperature <= 0.3) and (not bypass_cache)

        # 1) Tier-0 RAMDisk -> Tier-1 NVMe Disk Response Cache Lookup
        if cache_eligible:
            cached, tier = self.store.get_response_cache_with_tier(cache_key)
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
                )
                if not leader_fut.done():
                    leader_fut.set_result((body, hdrs))
                out_hdrs = dict(hdrs)
                out_hdrs["X-ModelBank-Single-Flight"] = "leader"
                return 200, out_hdrs, copy.deepcopy(body)
            except Exception as exc:
                if not leader_fut.done():
                    leader_fut.set_exception(exc)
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
        rating = int(req_body.get("rating", 0))
        correction = str(req_body.get("correction") or "").strip()
        domain = str(req_body.get("domain") or "general").strip()
        context_bucket = str(
            req_body.get("context_bucket")
            or self.bandit.classify_context(prompt)
        )
        arm_id = str(req_body.get("arm_id") or "balanced_kb")
        latency_ms = float(req_body.get("latency_ms", 0.0) or 0.0)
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

        ingested_ids: List[int] = []
        for item in items:
            if not isinstance(item, dict) or not item.get("content"):
                return (
                    400,
                    {},
                    {"error": {"message": "Each KB item must include 'content'"}},
                )
            exp_id = self.store.upsert_experience(
                category=str(item.get("category") or "enterprise_kb"),
                title=str(item.get("title") or "private_fact"),
                content=str(item.get("content") or ""),
                keywords=str(item.get("keywords") or ""),
                source=str(item.get("source") or "admin_kb"),
                confidence=float(item.get("confidence", 0.95)),
                supersede_existing=bool(item.get("supersede_existing", True)),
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
        node = BackendNode(
            node_id=node_id,
            base_url=base_url,
            backend_type=str(req_body.get("backend_type") or "custom"),
            weight=float(req_body.get("weight", 1.0)),
            max_concurrent=int(req_body.get("max_concurrent", self.config.max_concurrent_llm)),
            api_key=str(req_body.get("api_key") or ""),
            model=str(req_body.get("model") or ""),
            enabled=bool(req_body.get("enabled", True)),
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
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type, Authorization",
            "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
        }
        if extra_headers:
            headers.update(extra_headers)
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
        """Emit standard /v1/chat/completions Server-Sent Events stream for IDE/WebUI clients."""
        headers = {
            "Content-Type": "text/event-stream; charset=utf-8",
            "Cache-Control": "no-cache",
            "Connection": "close",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type, Authorization",
            "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
        }
        if extra_headers:
            headers.update(extra_headers)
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
        content = str(msg.get("content") or "")
        reasoning = str(msg.get("reasoning_content") or msg.get("reasoning") or "")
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
        if reasoning:
            for i in range(0, len(reasoning), 96):
                writer.write(_chunk({"reasoning_content": reasoning[i : i + 96]}))
        for i in range(0, len(content), 96):
            writer.write(_chunk({"content": content[i : i + 96]}))
        writer.write(_chunk({}, fin=finish_reason, meta=payload.get("modelbank_meta")))
        writer.write(b"data: [DONE]\n\n")
        await writer.drain()

    async def _handle_connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        MAX_REQ_BYTES = 4 * 1024 * 1024  # 4 MB DoS guard
        try:
            while True:
                try:
                    req_line = await asyncio.wait_for(reader.readline(), timeout=15.0)
                except asyncio.TimeoutError:
                    break
                if not req_line:
                    break

                line_str = req_line.decode("latin-1").strip()
                if not line_str:
                    continue
                parts = line_str.split(" ")
                if len(parts) < 2:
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
                while True:
                    hline = await reader.readline()
                    if not hline or hline in (b"\r\n", b"\n"):
                        break
                    decoded = hline.decode("latin-1").strip()
                    if ":" in decoded:
                        k, v = decoded.split(":", 1)
                        headers[k.strip().lower()] = v.strip()

                conn_hdr = headers.get("connection", "").lower()
                keep_alive = (
                    (version == "HTTP/1.1" and conn_hdr != "close")
                    or (version == "HTTP/1.0" and conn_hdr == "keep-alive")
                )

                raw_body = b""
                te = headers.get("transfer-encoding", "").lower()
                if "chunked" in te:
                    raw_body = await _read_chunked_body(reader)
                elif "content-length" in headers:
                    cl = int(headers["content-length"])
                    if cl > MAX_REQ_BYTES:
                        await self._send_http_response(
                            writer,
                            413,
                            {"error": {"message": f"Request exceeds {MAX_REQ_BYTES} byte limit"}},
                        )
                        break
                    if cl > 0:
                        raw_body = await reader.readexactly(cl)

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
                        extra_headers={"X-ModelBank-Mode": self.config.notification_mode},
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
                        extra_headers={"X-ModelBank-Mode": self.config.notification_mode},
                        keep_alive=keep_alive,
                    )
                    if not keep_alive:
                        break
                    continue

                wants_stream = False
                if method == "POST" and path == "/v1/chat/completions" and raw_body:
                    try:
                        wants_stream = bool(json.loads(raw_body.decode("utf-8")).get("stream"))
                    except Exception:
                        wants_stream = False

                self._active_requests += 1
                try:
                    status_code, extra_hdrs, resp_payload = await self._dispatch(
                        method, path, query_params, raw_body
                    )
                except json.JSONDecodeError as exc:
                    status_code = 400
                    extra_hdrs = {}
                    resp_payload = {
                        "error": {"message": f"Invalid JSON payload: {exc}"}
                    }
                except ValueError as exc:
                    status_code = 400
                    extra_hdrs = {}
                    resp_payload = {"error": {"message": str(exc)}}
                except Exception as exc:
                    status_code = 502
                    extra_hdrs = {"X-ModelBank-Mode": self.config.notification_mode}
                    resp_payload = {
                        "error": {"message": f"Upstream error: {type(exc).__name__}: {exc}"}
                    }
                finally:
                    self._active_requests -= 1

                if wants_stream and status_code == 200:
                    await self._send_sse_completion(
                        writer, resp_payload, extra_headers=extra_hdrs
                    )
                    break

                await self._send_http_response(
                    writer,
                    status_code,
                    resp_payload,
                    extra_headers=extra_hdrs,
                    keep_alive=keep_alive,
                )
                if not keep_alive:
                    break
        except (ConnectionResetError, BrokenPipeError, asyncio.IncompleteReadError):
            pass
        finally:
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
        raw_body: bytes,
    ) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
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
            return (
                200,
                {"X-ModelBank-Mode": self.config.notification_mode},
                self.get_status_payload(),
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
            body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            return await self.handle_chat_completions(body)

        if method == "POST" and path == "/v1/images/generations":
            body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            return await self.handle_media_generation("image_gen", body)

        if method == "POST" and path == "/v1/videos/generations":
            body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            return await self.handle_media_generation("video_gen", body)

        if method == "POST" and path == "/v1/modelbank/feedback":
            body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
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
            body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            return await self.handle_add_backend(body)

        if method == "DELETE" and path.startswith("/v1/modelbank/backends/"):
            node_id = urllib.parse.unquote(path[len("/v1/modelbank/backends/") :]).strip("/")
            if not node_id:
                return 400, {}, {"error": {"message": "Missing node_id in URL path"}}
            timeout_override: Optional[float] = None
            if "timeout_s" in query_params and query_params["timeout_s"]:
                timeout_override = float(query_params["timeout_s"][0])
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
            body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            if not body.get("name") or not body.get("modality"):
                return (
                    400,
                    {},
                    {"error": {"message": "Expert requires 'name' and 'modality'"}},
                )
            spec = ExpertSpec(
                name=str(body["name"]),
                modality=str(body["modality"]),
                description=str(body.get("description") or ""),
                endpoint_url=str(body.get("endpoint_url") or ""),
                timeout_s=float(body.get("timeout_s", 30.0)),
                max_concurrent=int(body.get("max_concurrent", 4)),
                fallback_strategy=str(body.get("fallback_strategy") or "native_programmatic"),
                enabled=bool(body.get("enabled", True)),
            )
            self.omni_experts.register_expert(spec)
            return (
                200,
                {"X-ModelBank-Mode": self.config.notification_mode},
                {"status": "ok", "experts": self.omni_experts.list_experts()},
            )

        if method == "POST" and path == "/v1/modelbank/kb":
            body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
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
