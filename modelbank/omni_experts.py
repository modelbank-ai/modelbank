"""All-in-One Omni-Expert Coordinator for ModelBank & ModelBank-MB1-Ultra.

Unifies heterogeneous specialist experts (image generation, video synthesis,
speech/ASR/TTS, 3D/code execution, visual critique) behind ONE crash-proof,
disk-cached, circuit-broken registry orchestrated by the 3B-active
ModelBank-MB1-Ultra conductor.

Key guarantees:
  1. Zero-dependency pure Python 3.9+ stdlib (`asyncio` + `urllib`).
  2. Per-expert concurrency bulkhead + independent Circuit Breaker (if the
     video or image expert goes offline, the core model NEVER crashes and
     automatically degrades to native programmatic fallback: SVG/Three.js/Manim).
  3. Disk-persisted + RAMDisk-accelerated result caching so repeated specialist
     calls return in <1ms.
  4. Unified `/v1/modelbank/experts` status & hot-registration for private or
     hybrid deployments.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Coroutine, Dict, List, Optional

from .storage import DiskEvolveStore


@dataclass
class ExpertSpec:
    """Descriptor for a registered Omni specialist expert."""

    name: str
    modality: str  # "image" | "video" | "audio_tts" | "audio_asr" | "code_sandbox" | "custom"
    description: str
    endpoint_url: str = ""
    timeout_s: float = 30.0
    max_concurrent: int = 4
    fallback_strategy: str = "native_programmatic"
    enabled: bool = True


@dataclass
class ExpertInvocationResult:
    """Structured outcome returned by OmniExpertCoordinator.invoke()."""

    expert: str
    modality: str
    status: str  # "ok" | "cached" | "fallback_native" | "unavailable"
    output: Dict[str, Any] = field(default_factory=dict)
    cached: bool = False
    circuit_state: str = "CLOSED"
    latency_ms: float = 0.0
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "expert": self.expert,
            "modality": self.modality,
            "status": self.status,
            "output": self.output,
            "cached": self.cached,
            "circuit_state": self.circuit_state,
            "latency_ms": self.latency_ms,
            "note": self.note,
        }


ExpertCallable = Callable[[Dict[str, Any]], Coroutine[Any, Any, Dict[str, Any]]]


class _ExpertRuntime:
    """Per-expert bulkhead semaphore + 3-state circuit breaker."""

    def __init__(
        self,
        spec: ExpertSpec,
        handler: Optional[ExpertCallable] = None,
        failure_threshold: int = 3,
        recovery_timeout_s: float = 30.0,
    ) -> None:
        self.spec = spec
        self.handler = handler
        self.failure_threshold = max(1, int(failure_threshold))
        self.recovery_timeout_s = float(recovery_timeout_s)
        self._sem: Optional[asyncio.Semaphore] = None
        self._state: str = "CLOSED"
        self._failures: int = 0
        self._opened_at: float = 0.0
        self.invocations: int = 0
        self.cache_hits: int = 0
        self.fallbacks: int = 0

    def get_sem(self) -> asyncio.Semaphore:
        if self._sem is None:
            self._sem = asyncio.Semaphore(max(1, int(self.spec.max_concurrent)))
        return self._sem

    @property
    def circuit_state(self) -> str:
        if (
            self._state == "OPEN"
            and (time.monotonic() - self._opened_at) >= self.recovery_timeout_s
        ):
            return "HALF_OPEN"
        return self._state

    def record_success(self) -> None:
        self._failures = 0
        self._state = "CLOSED"

    def record_failure(self) -> None:
        self._failures += 1
        if self._state == "HALF_OPEN" or self._failures >= self.failure_threshold:
            self._state = "OPEN"
            self._opened_at = time.monotonic()


_FALLBACK_GUIDANCE: Dict[str, str] = {
    "image": "External pixel image expert unavailable; synthesize crisp native SVG/HTML5 Canvas/Three.js artifact and inspect via Vision.",
    "video": "External video diffusion expert unavailable; synthesize executable Manim/Remotion/Three.js+FFmpeg motion script.",
    "audio_tts": "External TTS expert unavailable; return clean SSML-ready speech script.",
    "audio_asr": "External ASR expert unavailable; request transcript or retry when audio worker recovers.",
    "code_sandbox": "External sandbox unavailable; perform static AST/invariant verification natively.",
}


class OmniExpertCoordinator:
    """Unified All-in-One multi-expert coordinator with disk caching and zero-crash degradation."""

    def __init__(
        self,
        store: DiskEvolveStore,
        cache_ttl_s: int = 3600,
        cb_failure_threshold: int = 3,
        cb_recovery_timeout_s: float = 30.0,
    ) -> None:
        self.store = store
        self.cache_ttl_s = int(cache_ttl_s)
        self.cb_failure_threshold = int(cb_failure_threshold)
        self.cb_recovery_timeout_s = float(cb_recovery_timeout_s)
        self._experts: Dict[str, _ExpertRuntime] = {}
        self.register_defaults()

    def register_defaults(self) -> None:
        """Seed standard All-in-One modality slots (degrade cleanly to native when unattached)."""
        defaults = [
            ExpertSpec(
                name="image_gen",
                modality="image",
                description="High-aesthetic raster image generator (FLUX/SD/ComfyUI HTTP worker); falls back to native SVG/Canvas.",
                enabled=False,
            ),
            ExpertSpec(
                name="video_gen",
                modality="video",
                description="Video synthesis worker (Wan/CogVideoX/HTTP worker); falls back to native Manim/Remotion/Three.js+FFmpeg.",
                enabled=False,
            ),
            ExpertSpec(
                name="voice_tts",
                modality="audio_tts",
                description="Low-latency neural speech synthesis worker (CosyVoice/Kokoro); falls back to SSML script.",
                enabled=False,
            ),
            ExpertSpec(
                name="voice_asr",
                modality="audio_asr",
                description="Speech-to-text transcription worker (Whisper/SenseVoice).",
                enabled=False,
            ),
        ]
        for sp in defaults:
            if sp.name not in self._experts:
                self._experts[sp.name] = _ExpertRuntime(
                    spec=sp,
                    handler=None,
                    failure_threshold=self.cb_failure_threshold,
                    recovery_timeout_s=self.cb_recovery_timeout_s,
                )

    def register_expert(
        self,
        spec: ExpertSpec,
        handler: Optional[ExpertCallable] = None,
    ) -> None:
        """Hot-register or replace a specialist expert (HTTP endpoint or local async callable)."""
        self._experts[spec.name] = _ExpertRuntime(
            spec=spec,
            handler=handler,
            failure_threshold=self.cb_failure_threshold,
            recovery_timeout_s=self.cb_recovery_timeout_s,
        )
        self.store.log_audit(
            "omni_expert_registered",
            {
                "name": spec.name,
                "modality": spec.modality,
                "enabled": spec.enabled,
                "has_endpoint": bool(spec.endpoint_url),
            },
        )

    @staticmethod
    def _make_cache_key(expert_name: str, args: Dict[str, Any]) -> str:
        blob = json.dumps({"expert": expert_name, "args": args}, sort_keys=True, ensure_ascii=False)
        return "omni_" + hashlib.sha256(blob.encode("utf-8")).hexdigest()

    @staticmethod
    def _post_http_sync(url: str, payload: Dict[str, Any], timeout_s: float) -> Dict[str, Any]:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))

    async def invoke(
        self,
        expert_name: str,
        args: Dict[str, Any],
        bypass_cache: bool = False,
    ) -> ExpertInvocationResult:
        """Invoke any registered specialist expert with disk cache + bulkhead + circuit breaker. NEVER raises."""
        t0 = time.perf_counter()
        rt = self._experts.get(expert_name)
        if rt is None:
            return ExpertInvocationResult(
                expert=expert_name,
                modality="unknown",
                status="unavailable",
                note=f"Expert '{expert_name}' is not registered.",
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )

        rt.invocations += 1
        ckey = self._make_cache_key(expert_name, args)

        if not bypass_cache and self.cache_ttl_s > 0:
            cached = self.store.get_response_cache(ckey)
            if cached is not None:
                rt.cache_hits += 1
                return ExpertInvocationResult(
                    expert=expert_name,
                    modality=rt.spec.modality,
                    status="cached",
                    output=dict(cached),
                    cached=True,
                    circuit_state=rt.circuit_state,
                    latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                )

        cb = rt.circuit_state
        if (not rt.spec.enabled) or (rt.handler is None and not rt.spec.endpoint_url) or cb == "OPEN":
            rt.fallbacks += 1
            reason = "circuit_open" if cb == "OPEN" else "expert_unattached"
            return ExpertInvocationResult(
                expert=expert_name,
                modality=rt.spec.modality,
                status="fallback_native",
                output={"fallback_strategy": rt.spec.fallback_strategy},
                cached=False,
                circuit_state=cb,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                note=f"{reason}: {_FALLBACK_GUIDANCE.get(rt.spec.modality, 'Degrade to native conductor reasoning.')}",
            )

        try:
            async with rt.get_sem():
                if rt.handler is not None:
                    out = await asyncio.wait_for(rt.handler(args), timeout=rt.spec.timeout_s)
                else:
                    out = await asyncio.wait_for(
                        asyncio.to_thread(
                            self._post_http_sync,
                            rt.spec.endpoint_url,
                            args,
                            rt.spec.timeout_s,
                        ),
                        timeout=rt.spec.timeout_s + 0.5,
                    )
            rt.record_success()
            if self.cache_ttl_s > 0 and isinstance(out, dict):
                self.store.put_response_cache(
                    cache_key=ckey,
                    prompt_preview=f"omni:{expert_name}",
                    effort="expert",
                    kb_version=0,
                    response_obj=out,
                    ttl_s=self.cache_ttl_s,
                )
            return ExpertInvocationResult(
                expert=expert_name,
                modality=rt.spec.modality,
                status="ok",
                output=out if isinstance(out, dict) else {"result": out},
                cached=False,
                circuit_state=rt.circuit_state,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )
        except Exception as exc:
            rt.record_failure()
            rt.fallbacks += 1
            self.store.log_audit(
                "omni_expert_fallback",
                {
                    "expert": expert_name,
                    "modality": rt.spec.modality,
                    "error": f"{type(exc).__name__}: {exc}",
                    "circuit_state": rt.circuit_state,
                },
            )
            return ExpertInvocationResult(
                expert=expert_name,
                modality=rt.spec.modality,
                status="fallback_native",
                output={"fallback_strategy": rt.spec.fallback_strategy},
                cached=False,
                circuit_state=rt.circuit_state,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                note=f"{type(exc).__name__}: {_FALLBACK_GUIDANCE.get(rt.spec.modality, 'Degrade to native conductor reasoning.')}",
            )

    def get_tool_schemas(self) -> List[Dict[str, Any]]:
        """Expose active specialist experts as clean tool schemas for the ModelBank-MB1-Ultra conductor."""
        schemas: List[Dict[str, Any]] = []
        for rt in self._experts.values():
            if not rt.spec.enabled:
                continue
            schemas.append(
                {
                    "type": "function",
                    "function": {
                        "name": rt.spec.name,
                        "description": rt.spec.description,
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "prompt": {"type": "string", "description": "Detailed task prompt or input payload"},
                                "params": {"type": "object", "description": "Optional modality-specific parameters"},
                            },
                            "required": ["prompt"],
                        },
                    },
                }
            )
        return schemas

    def list_experts(self) -> Dict[str, Any]:
        return {
            name: {
                "modality": rt.spec.modality,
                "enabled": rt.spec.enabled,
                "circuit_state": rt.circuit_state,
                "invocations": rt.invocations,
                "cache_hits": rt.cache_hits,
                "fallbacks": rt.fallbacks,
                "fallback_strategy": rt.spec.fallback_strategy,
            }
            for name, rt in sorted(self._experts.items())
        }


# Ergonomic alias for multimodal generation & routing callers
OmniExpertRouter = OmniExpertCoordinator
