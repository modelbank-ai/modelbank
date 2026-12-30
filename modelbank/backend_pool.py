"""Dynamic hot-plug multi-backend inference pool with least-inflight routing,
per-node circuit breaking, and zero-drop graceful drain for ModelBank.

Supports scaling across heterogeneous inference engines (Strata v3, vLLM,
llama.cpp, or custom Chat Completions backends) live with zero downtime.
"""

from __future__ import annotations

import asyncio
import math
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from .config import VALID_BACKEND_TYPES, has_control_chars, validate_outbound_url


@dataclass
class BackendNode:
    """Descriptor and live runtime state for one inference backend node."""

    node_id: str
    base_url: str
    backend_type: str = "custom"  # strata | vllm | llama.cpp | custom
    weight: float = 1.0
    max_concurrent: int = 64
    api_key: str = ""
    model: str = ""
    enabled: bool = True
    allow_private: bool = True
    draining: bool = False
    inflight: int = 0
    circuit_state: str = "CLOSED"  # CLOSED | OPEN | HALF_OPEN
    failure_count: int = 0
    opened_at: float = 0.0
    total_requests: int = 0
    total_errors: int = 0
    last_error: Optional[str] = None
    added_at: float = field(default_factory=time.time)
    discovered_models: List[str] = field(default_factory=list)
    models_probed_at: float = 0.0
    _half_open_probe_active: bool = field(default=False, repr=False)

    def __post_init__(self) -> None:
        self.node_id = str(self.node_id or "").strip()
        if not self.node_id:
            raise ValueError("node_id must be a non-empty string")
        if "/" in self.node_id or " " in self.node_id or ".." in self.node_id or has_control_chars(self.node_id):
            raise ValueError("node_id must not contain '/', '..', spaces, or control characters")
        if has_control_chars(self.api_key):
            raise ValueError("api_key must not contain CR/LF or control characters")
        if has_control_chars(self.model):
            raise ValueError("model must not contain CR/LF or control characters")
        self.base_url = validate_outbound_url(
            str(self.base_url or "").strip().rstrip("/"),
            allow_private=self.allow_private,
            resolve_dns=True,
        ).rstrip("/")
        self.backend_type = str(self.backend_type or "custom").strip().lower()
        if self.backend_type not in VALID_BACKEND_TYPES:
            raise ValueError(
                f"Invalid backend_type={self.backend_type!r}; "
                f"expected one of {VALID_BACKEND_TYPES}"
            )
        self.weight = float(self.weight)
        if not math.isfinite(self.weight) or self.weight <= 0.0:
            raise ValueError("weight must be finite and > 0")
        self.max_concurrent = int(self.max_concurrent)
        if self.max_concurrent < 1:
            raise ValueError("max_concurrent must be >= 1")

    def effective_circuit_state(self, recovery_timeout_s: float) -> str:
        if (
            self.circuit_state == "OPEN"
            and (time.monotonic() - self.opened_at) >= recovery_timeout_s
        ):
            return "HALF_OPEN"
        return self.circuit_state

    def resolve_model_for_request(self, requested_model: str) -> Tuple[str, bool]:
        """Resolve upstream model ID: explicit node.model > discovered match > requested."""
        req = str(requested_model or "").strip()
        if self.model:
            return self.model, (self.model != req)
        if not self.discovered_models:
            return req, False
        if req in self.discovered_models:
            return req, False
        req_low = req.lower()
        req_clean = req_low.rstrip("/")
        req_tail = req_clean.rsplit("/", 1)[-1] if req_clean else ""
        for cand in self.discovered_models:
            cand_low = cand.lower()
            if cand_low == req_low or (req_clean and cand_low.rstrip("/") == req_clean):
                return cand, (cand != req)
        if req_tail:
            for cand in self.discovered_models:
                cand_clean = cand.lower().rstrip("/")
                cand_tail = cand_clean.rsplit("/", 1)[-1] if cand_clean else ""
                if cand_tail and cand_tail == req_tail:
                    return cand, (cand != req)
            for cand in self.discovered_models:
                cand_clean = cand.lower().rstrip("/")
                if req_clean and (req_clean in cand_clean or cand_clean in req_clean or req_tail in cand_clean):
                    return cand, (cand != req)
        fallback = self.discovered_models[0]
        return fallback, (fallback != req)

    def to_dict(self, recovery_timeout_s: float = 15.0) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "base_url": self.base_url,
            "backend_type": self.backend_type,
            "weight": self.weight,
            "max_concurrent": self.max_concurrent,
            "model": self.model,
            "enabled": self.enabled,
            "draining": self.draining,
            "inflight": self.inflight,
            "circuit_state": self.effective_circuit_state(recovery_timeout_s),
            "failure_count": self.failure_count,
            "total_requests": self.total_requests,
            "total_errors": self.total_errors,
            "last_error": self.last_error,
            "added_at": self.added_at,
            "discovered_models": list(self.discovered_models),
            "models_probed_at": self.models_probed_at,
        }


class HotPlugBackendPool:
    """Manages a live pool of heterogeneous LLM backend nodes with zero-drop draining."""

    def __init__(
        self,
        cb_failure_threshold: int = 3,
        cb_recovery_timeout_s: float = 15.0,
        audit_callback: Optional[Callable[[str, Dict[str, Any]], Any]] = None,
    ) -> None:
        self.cb_failure_threshold = max(1, int(cb_failure_threshold))
        self.cb_recovery_timeout_s = max(0.05, float(cb_recovery_timeout_s))
        self._audit_callback = audit_callback
        self._nodes: Dict[str, BackendNode] = {}
        self._drain_events: Dict[int, asyncio.Event] = {}

    def _audit(self, event_type: str, details: Dict[str, Any]) -> None:
        if self._audit_callback is not None:
            try:
                self._audit_callback(event_type, details)
            except Exception:
                pass

    def __len__(self) -> int:
        return len(self._nodes)

    def add_node(self, node: BackendNode, replace: bool = False) -> BackendNode:
        """Hot-add a backend node into the live routing pool."""
        existing = self._nodes.get(node.node_id)
        if existing is not None and not replace:
            raise ValueError(f"Backend node '{node.node_id}' already exists")
        if existing is not None and existing is not node:
            old_ev = self._drain_events.pop(id(existing), None)
            if old_ev is not None:
                old_ev.set()
        self._nodes[node.node_id] = node
        self._audit(
            "backend_node_added",
            {
                "node_id": node.node_id,
                "base_url": node.base_url,
                "backend_type": node.backend_type,
                "weight": node.weight,
                "max_concurrent": node.max_concurrent,
            },
        )
        return node

    def get_node(self, node_id: str) -> Optional[BackendNode]:
        return self._nodes.get(node_id)

    def list_nodes(self) -> List[Dict[str, Any]]:
        return [
            node.to_dict(self.cb_recovery_timeout_s)
            for node in self._nodes.values()
        ]

    def pick_node(
        self, exclude_ids: Optional[Set[str]] = None
    ) -> Optional[BackendNode]:
        """Select the best healthy node via least-inflight weighted routing (single-probe HALF_OPEN gate)."""
        excluded = exclude_ids or set()
        candidates: List[Tuple[Tuple[float, float, str], BackendNode]] = []
        saturated_fallback: List[Tuple[Tuple[float, float, str], BackendNode]] = []

        for node in self._nodes.values():
            if node.node_id in excluded:
                continue
            if not node.enabled or node.draining:
                continue
            eff_state = node.effective_circuit_state(self.cb_recovery_timeout_s)
            if eff_state == "OPEN":
                continue
            if eff_state == "HALF_OPEN":
                if node._half_open_probe_active:
                    continue

            # Weighted least-inflight primary score, weighted request balance tie-breaker
            score = (
                float(node.inflight) / node.weight,
                float(node.total_requests) / node.weight,
                node.node_id,
            )
            if node.inflight < node.max_concurrent:
                candidates.append((score, node))
            else:
                saturated_fallback.append((score, node))

        if candidates:
            candidates.sort(key=lambda item: item[0])
            return candidates[0][1]
        if saturated_fallback:
            saturated_fallback.sort(key=lambda item: item[0])
            return saturated_fallback[0][1]
        return None

    def acquire_node(
        self, exclude_ids: Optional[Set[str]] = None
    ) -> Optional[BackendNode]:
        """Atomically pick a node and reserve one in-flight slot (and single HALF_OPEN probe lock)."""
        node = self.pick_node(exclude_ids=exclude_ids)
        if node is None:
            return None
        eff_state = node.effective_circuit_state(self.cb_recovery_timeout_s)
        if eff_state == "HALF_OPEN":
            node.circuit_state = "HALF_OPEN"
            node._half_open_probe_active = True
        node.inflight += 1
        node.total_requests += 1
        return node

    def release_node_cancelled(
        self,
        node_id: str,
        node_ref: Optional[BackendNode] = None,
    ) -> None:
        """Release an in-flight slot on client cancellation WITHOUT tripping the circuit breaker."""
        node = node_ref if node_ref is not None else self._nodes.get(node_id)
        if node is None:
            return
        node.inflight = max(0, node.inflight - 1)
        node._half_open_probe_active = False
        if node.inflight == 0:
            ev = self._drain_events.get(id(node))
            if ev is not None:
                ev.set()

    def release_node(
        self,
        node_id: str,
        success: bool = True,
        error: Optional[str] = None,
        node_ref: Optional[BackendNode] = None,
    ) -> None:
        """Release an in-flight slot, update per-node circuit breaker, and signal drainers."""
        node = node_ref if node_ref is not None else self._nodes.get(node_id)
        if node is None:
            return
        node.inflight = max(0, node.inflight - 1)
        was_half_open_probe = node._half_open_probe_active
        node._half_open_probe_active = False

        if success:
            old_state = node.circuit_state
            node.failure_count = 0
            node.last_error = None
            node.circuit_state = "CLOSED"
            if old_state != "CLOSED":
                self._audit(
                    "backend_circuit_recovered",
                    {"node_id": node_id, "from": old_state, "to": "CLOSED"},
                )
        else:
            node.total_errors += 1
            node.failure_count += 1
            node.last_error = error or "backend_error"
            if (
                node.circuit_state == "HALF_OPEN"
                or was_half_open_probe
                or node.failure_count >= self.cb_failure_threshold
            ):
                was = node.circuit_state
                node.circuit_state = "OPEN"
                node.opened_at = time.monotonic()
                if was != "OPEN":
                    self._audit(
                        "backend_circuit_opened",
                        {
                            "node_id": node_id,
                            "failure_count": node.failure_count,
                            "error": node.last_error,
                        },
                    )

        if node.inflight == 0:
            ev = self._drain_events.get(id(node))
            if ev is not None:
                ev.set()

    async def drain_and_remove_node(
        self,
        node_id: str,
        timeout_s: float = 30.0,
    ) -> Dict[str, Any]:
        """Mark draining=True, wait for active in-flight requests to hit 0, then remove cleanly (identity-safe)."""
        target_node = self._nodes.get(node_id)
        if target_node is None:
            raise KeyError(f"Backend node '{node_id}' not found")
        wait_timeout = float(timeout_s)
        if not math.isfinite(wait_timeout) or wait_timeout <= 0.0:
            raise ValueError("drain timeout_s must be finite and > 0")

        t0 = time.perf_counter()
        target_node.draining = True
        initial_inflight = target_node.inflight
        node_key = id(target_node)

        ev = self._drain_events.get(node_key)
        if ev is None:
            ev = asyncio.Event()
            self._drain_events[node_key] = ev

        if target_node.inflight == 0:
            ev.set()
        else:
            try:
                await asyncio.wait_for(ev.wait(), timeout=wait_timeout)
            except asyncio.TimeoutError:
                pass

        remaining = target_node.inflight
        if self._nodes.get(node_id) is target_node:
            self._nodes.pop(node_id, None)
        if self._drain_events.get(node_key) is ev:
            self._drain_events.pop(node_key, None)
        wait_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        report = {
            "removed": True,
            "node_id": node_id,
            "initial_inflight": initial_inflight,
            "remaining_inflight": remaining,
            "drained_cleanly": remaining == 0,
            "drain_wait_ms": wait_ms,
        }
        self._audit("backend_node_removed", report)
        return report

    def get_summary(self) -> Dict[str, Any]:
        nodes = self.list_nodes()
        healthy = sum(
            1
            for n in nodes
            if n["enabled"] and not n["draining"] and n["circuit_state"] != "OPEN"
        )
        draining = sum(1 for n in nodes if n["draining"])
        total_inflight = sum(int(n["inflight"]) for n in nodes)
        return {
            "total_nodes": len(nodes),
            "healthy_nodes": healthy,
            "draining_nodes": draining,
            "total_inflight": total_inflight,
            "nodes": nodes,
        }
