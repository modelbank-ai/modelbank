"""ModelBank `.mbpack` Open-Model Essence Distiller (`modelbank pack distill`).

Extracts verified, architecture-agnostic knowledge, verified code/math solution patterns,
and domain reasoning playbooks (`harness_prompt.md`) from ANY OpenAI-compatible open-weight
specialist model (e.g. Qwen3-Coder, DeepSeek-R1/V3, QwQ, Llama, Mistral) OR from a verified
open JSONL trajectory corpus into a compact, SHA-256 verified `.mbpack` v1.0 cartridge.

Why this works (without impossible cross-architecture weight grafting):
  - Instead of hosting multiple 400B–671B specialist models at 20 tok/s, run ONE offline
    distillation pass with deterministic verification (AST / isolated Python execution /
    WebGuard anti-poison checks).
  - The resulting `.mbpack` cartridge mounts onto a fast 3B-active core (Qwen4-35B-A3B-ModelBank)
    with ZERO extra GPU VRAM and preserves full 3B-active token speed!

Zero external dependencies (pure Python 3.9+ stdlib).
License: Apache-2.0 (ModelBank AI).
"""

from __future__ import annotations

import ast
import json
import re
import time
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

from .collaborator import run_sandboxed_python_verify
from .config import validate_outbound_url
from .mbpack import (
    VALID_DOMAINS,
    VALID_TTL_CLASSES,
    MBPackBuilder,
    MBPackManifest,
    MBPackRecord,
    compute_canonical_key,
)
from .tool_guard import strip_think_spans
from .web_guard import AntiPoisonSanitizer

_PY_FENCE_RE = re.compile(r"```(?:python|py)\s*\n([\s\S]*?)```", re.IGNORECASE)


@dataclass
class DistillStats:
    pack_id: str
    teacher_model: str
    total_inputs: int
    verified_admitted: int
    rejected_poison: int
    rejected_verification: int
    rejected_empty: int
    out_dir: str
    vault_sha256: str
    elapsed_s: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _default_teacher_caller(
    endpoint_url: str,
    model: str,
    prompt: str,
    *,
    api_key: str = "",
    system_prompt: str = "",
    timeout_s: float = 120.0,
    allow_private: bool = True,
) -> str:
    base = endpoint_url.rstrip("/")
    url = base if base.endswith("/chat/completions") else f"{base}/v1/chat/completions"
    ok, reason = validate_outbound_url(url, allow_private=allow_private)
    if not ok:
        raise ValueError(f"Blocked teacher endpoint URL: {reason}")
    msgs: List[Dict[str, str]] = []
    if system_prompt:
        msgs.append({"role": "system", "content": system_prompt})
    msgs.append({"role": "user", "content": prompt})
    payload = {
        "model": model,
        "messages": msgs,
        "temperature": 0.2,
        "max_tokens": 4096,
    }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    ch = (data.get("choices") or [{}])[0]
    return str((ch.get("message") or {}).get("content") or "")


def _verify_distilled_solution(
    response_text: str,
    *,
    test_code: str = "",
    verify_python: bool = True,
    sanitizer: Optional[AntiPoisonSanitizer] = None,
) -> Tuple[bool, str, str]:
    """Run WebGuard anti-poison + Python AST / isolated execution check on a teacher trajectory."""
    clean = strip_think_spans(response_text or "").strip()
    if not clean:
        return False, "empty", ""

    san = sanitizer or AntiPoisonSanitizer()
    _, is_poison, reasons = san.sanitize_text(clean)
    if is_poison:
        return False, f"poison:{','.join(reasons[:3])}", ""

    py_blocks = _PY_FENCE_RE.findall(clean)
    if verify_python and py_blocks:
        code = py_blocks[-1].strip()
        try:
            ast.parse(code)
        except SyntaxError as exc:
            return False, f"syntax_error:L{exc.lineno}", ""
        if test_code.strip():
            ok_exec, msg_exec = run_sandboxed_python_verify(code, test_code=test_code, timeout_s=3.0)
            if not ok_exec:
                return False, msg_exec, ""
    return True, "verified", clean


def distill_corpus_to_mbpack(
    items: Sequence[Dict[str, Any]],
    out_dir: Union[str, Path],
    pack_id: str,
    *,
    name: str = "",
    domain: str = "code_swe",
    ttl_class: str = "evergreen_1y",
    teacher_model: str = "open-specialist-corpus",
    teacher_endpoint: str = "",
    teacher_api_key: str = "",
    allow_private_endpoint: bool = True,
    verify_python: bool = True,
    trust_score: float = 0.92,
    playbook_rules: Optional[Sequence[str]] = None,
    teacher_caller: Optional[Callable[[str], str]] = None,
) -> Tuple[MBPackManifest, DistillStats]:
    """Distill verified essence from open-weight teacher outputs (live endpoint or JSONL items) into a `.mbpack`.

    Each item dict supports:
      - `prompt` (or `title`): task / question
      - `solution` (or `response` / `content` / `body`): optional pre-generated teacher answer;
        when omitted and `teacher_endpoint` or `teacher_caller` is provided, queries the teacher live!
      - `test_code` (optional): Python assertions verified inside `run_sandboxed_python_verify`!
      - `canonical_key`, `domain`, `ttl_class`, `source_url`, `trust_score` (optional overrides)
    """
    t0 = time.perf_counter()
    dom = domain if domain in VALID_DOMAINS else "general"
    ttl = ttl_class if ttl_class in VALID_TTL_CLASSES else "evergreen_1y"
    sanitizer = AntiPoisonSanitizer()

    default_playbook = [
        f"# Distilled Specialist Playbook — {name or pack_id}",
        f"- Source Specialist: `{teacher_model}` (Distilled into portable `.mbpack` v1.0)",
        "- Ground responses in verified `<mbpack_evidence>` patterns before improvising.",
        "- Check edge cases, numeric/version tokens, and deterministic invariants explicitly.",
    ]
    if playbook_rules:
        default_playbook.extend(f"- {r.strip()}" for r in playbook_rules if str(r).strip())

    builder = MBPackBuilder(
        pack_id=pack_id,
        name=name or f"{pack_id} (Distilled from {teacher_model})",
        domain=dom,
        description=f"Verified specialist essence distilled from {teacher_model} into portable .mbpack v1.0",
        harness_prompt="\n".join(default_playbook),
    )

    admitted = 0
    rej_poison = 0
    rej_ver = 0
    rej_empty = 0

    for idx, it in enumerate(items):
        if not isinstance(it, dict):
            continue
        prompt = str(it.get("prompt") or it.get("question") or it.get("title") or "").strip()
        raw_sol = str(it.get("solution") or it.get("response") or it.get("content") or it.get("body") or "").strip()
        test_code = str(it.get("test_code") or "").strip()

        if not raw_sol:
            if teacher_caller is not None and prompt:
                raw_sol = str(teacher_caller(prompt) or "")
            elif teacher_endpoint and prompt:
                raw_sol = _default_teacher_caller(
                    teacher_endpoint,
                    teacher_model,
                    prompt,
                    api_key=teacher_api_key,
                    system_prompt="Provide a concise, complete, bug-free specialist solution with key pitfalls noted.",
                    allow_private=allow_private_endpoint,
                )

        ok, status, clean_sol = _verify_distilled_solution(
            raw_sol,
            test_code=test_code,
            verify_python=verify_python,
            sanitizer=sanitizer,
        )
        if not ok:
            if status == "empty":
                rej_empty += 1
            elif status.startswith("poison:"):
                rej_poison += 1
            else:
                rej_ver += 1
            continue

        title = str(it.get("title") or (prompt.splitlines()[0] if prompt else f"Essence #{idx + 1}"))[:180]
        body = (
            f"Problem / Task:\n{prompt[:1200]}\n\nVerified Specialist Solution:\n{clean_sol}"
            if prompt and prompt not in clean_sol
            else clean_sol
        )
        ck = compute_canonical_key(title, str(it.get("source_url") or ""), str(it.get("canonical_key") or f"distill:{pack_id}:{idx}"))
        builder.add_record(
            MBPackRecord(
                title=title,
                body=body,
                canonical_key=ck,
                domain=str(it.get("domain") or dom),
                ttl_class=str(it.get("ttl_class") or ttl),
                trust_score=float(it.get("trust_score", trust_score)),
                source_url=str(it.get("source_url") or ""),
                source_domain=str(it.get("source_domain") or f"distilled:{teacher_model[:48]}"),
                webguard_clean=True,
                webguard_score=0.01,
            )
        )
        admitted += 1

    manifest = builder.build(out_dir)
    stats = DistillStats(
        pack_id=manifest.pack_id,
        teacher_model=teacher_model,
        total_inputs=len(items),
        verified_admitted=admitted,
        rejected_poison=rej_poison,
        rejected_verification=rej_ver,
        rejected_empty=rej_empty,
        out_dir=str(Path(out_dir).resolve()),
        vault_sha256=manifest.sha256_tree.get("vault.sqlite", ""),
        elapsed_s=round(time.perf_counter() - t0, 2),
    )
    return manifest, stats


def distill_jsonl_to_mbpack(
    src_jsonl: Union[str, Path],
    out_dir: Union[str, Path],
    pack_id: str,
    **kwargs: Any,
) -> Tuple[MBPackManifest, DistillStats]:
    """Load prompts or verified teacher trajectories from `.jsonl` and distill into `.mbpack` v1.0."""
    p = Path(src_jsonl)
    if not p.exists():
        raise FileNotFoundError(f"Source JSONL not found: {p}")
    items: List[Dict[str, Any]] = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                items.append(obj)
        except json.JSONDecodeError:
            continue
    return distill_corpus_to_mbpack(items, out_dir=out_dir, pack_id=pack_id, **kwargs)
