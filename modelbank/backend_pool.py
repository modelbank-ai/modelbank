"""Dynamic hot-plug multi-backend inference pool with least-inflight routing,
per-node circuit breaking, and zero-drop graceful drain for ModelBank.

Supports scaling across heterogeneous inference engines (Strata v3, vLLM,
llama.cpp, or custom Chat Completions backends) live with zero downtime.
"""

from __future__ import annotations

import asyncio
import time
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from .config import VALID_BACKEND_TYPES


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
    draining: bool = False
    inflight: int = 0
    circuit_state: str = "CLOSED"  # CLOSED | OPEN | HALF_OPEN
    failure_count: int = 0
    opened_at: float = 0.0
    total_requests: int = 0
    total_errors: int = 0
    last_error: Optional[str] = None
    added_at: float = field(default_factory=time.time)

    def __post_init__(self) -> None:
        self.node_id = str(self.node_id or "").strip()
        if not self.node_id:
            raise ValueError("node_id must be a non-empty string")
        if "/" in self.node_id or " " in self.node_id:
            raise ValueError("node_id must not contain '/' or spaces")
        self.base_url = str(self.base_url or "").strip().rstrip("/")
        parsed = urllib.parse.urlparse(self.base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(
                f"Invalid base_url={self.base_url!r}; expected http:// or https:// URL"
            )
        self.backend_type = str(self.backend_type or "custom").strip().lower()
        if self.backend_type not in VALID_BACKEND_TYPES:
            raise ValueError(
                f"Invalid backend_type={self.backend_type!r}; "
                f"expected one of {VALID_BACKEND_TYPES}"
            )
        self.weight = float(self.weight)
        if self.weight <= 0.0:
            raise ValueError("weight must be > 0")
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
        self._drain_events: Dict[str, asyncio.Event] = {}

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
        if node.node_id in self._nodes and not replace:
            raise ValueError(f"Backend node '{node.node_id}' already exists")
        self._nodes[node.node_id] = node
        self._drain_events.pop(node.node_id, None)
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
        """Select the best healthy node via least-inflight weighted routing."""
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
            if eff_state == "HALF_OPEN" and node.circuit_state == "OPEN":
                node.circuit_state = "HALF_OPEN"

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
        """Atomically pick a node and reserve one in-flight slot."""
        node = self.pick_node(exclude_ids=exclude_ids)
        if node is None:
            return None
        node.inflight += 1
        node.total_requests += 1
        return node

    def release_node(
        self,
        node_id: str,
        success: bool = True,
        error: Optional[str] = None,
    ) -> None:
        """Release an in-flight slot, update per-node circuit breaker, and signal drainers."""
        node = self._nodes.get(node_id)
        if node is None:
            return
        node.inflight = max(0, node.inflight - 1)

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
            ev = self._drain_events.get(node_id)
            if ev is not None:
                ev.set()

    async def drain_and_remove_node(
        self,
        node_id: str,
        timeout_s: float = 30.0,
    ) -> Dict[str, Any]:
        """Mark draining=True, wait for active in-flight requests to hit 0, then remove cleanly."""
        node = self._nodes.get(node_id)
        if node is None:
            raise KeyError(f"Backend node '{node_id}' not found")

        t0 = time.perf_counter()
        node.draining = True
        initial_inflight = node.inflight

        ev = self._drain_events.get(node_id)
        if ev is None:
            ev = asyncio.Event()
            self._drain_events[node_id] = ev

        if node.inflight == 0:
            ev.set()
        else:
            ev.clear()
            if node.inflight == 0:
                ev.set()
            else:
                try:
                    await asyncio.wait_for(ev.wait(), timeout=float(timeout_s))
                except asyncio.TimeoutError:
                    pass

        remaining = node.inflight
        self._nodes.pop(node_id, None)
        self._drain_events.pop(node_id, None)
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
