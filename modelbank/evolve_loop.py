"""Adaptive Contextual Bandit Router, Experience Distiller, Speculative Prefetcher,
Visual Critique Helper, and Offline Zero-Regression LoRA Evolver for ModelBank."""

from __future__ import annotations

import ast
import asyncio
import base64
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

from .config import ModelBankConfig
from .storage import DiskEvolveStore, tokenize_multilingual


# ----------------------------------------------------------------------
# 1. Contextual UCB1 Adaptive Bandit Router
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class BanditArm:
    arm_id: str
    effort: str
    kb_top_k: int
    web_allowed: bool


DEFAULT_ARMS: Tuple[BanditArm, ...] = (
    BanditArm(arm_id="fast_offline", effort="low", kb_top_k=2, web_allowed=False),
    BanditArm(arm_id="balanced_kb", effort="medium", kb_top_k=3, web_allowed=False),
    BanditArm(arm_id="deep_offline", effort="high", kb_top_k=3, web_allowed=False),
    BanditArm(arm_id="balanced_web", effort="medium", kb_top_k=3, web_allowed=True),
    BanditArm(arm_id="deep_web", effort="xhigh", kb_top_k=4, web_allowed=True),
)

_CONTEXT_PRIORS: Dict[str, Dict[str, float]] = {
    "code": {
        "deep_offline": 0.95,
        "balanced_kb": 0.85,
        "deep_web": 0.80,
        "balanced_web": 0.70,
        "fast_offline": 0.55,
    },
    "math_logic": {
        "deep_offline": 0.96,
        "balanced_kb": 0.80,
        "deep_web": 0.78,
        "fast_offline": 0.50,
        "balanced_web": 0.45,
    },
    "zh_strict": {
        "balanced_kb": 0.94,
        "deep_offline": 0.88,
        "fast_offline": 0.75,
        "balanced_web": 0.70,
        "deep_web": 0.65,
    },
    "knowledge_qa": {
        "balanced_web": 0.96,
        "deep_web": 0.88,
        "balanced_kb": 0.85,
        "deep_offline": 0.72,
        "fast_offline": 0.60,
    },
    "general": {
        "balanced_kb": 0.92,
        "fast_offline": 0.84,
        "balanced_web": 0.82,
        "deep_offline": 0.76,
        "deep_web": 0.68,
    },
}

_CODE_RE = re.compile(
    r"```|\b(?:def|class|import|async|await|select|insert|update|traceback|exception|"
    r"python|rust|golang|javascript|typescript|sql|regex|algorithm|refactor|unittest|"
    r"pytest|docker|kubernetes|git|compiler|segfault)\b|代码|函数|报错|调试|算法|脚本",
    re.IGNORECASE,
)
_MATH_RE = re.compile(
    r"\\(?:frac|sum|int|sqrt|alpha|beta)|\b(?:prove|proof|theorem|lemma|integral|"
    r"derivative|matrix|eigenvalue|probability|modulo|prime|combinatorics|equation|"
    r"polynomial|inequality|induction)\b|证明|定理|方程|概率|微积分|矩阵|求导|排列组合",
    re.IGNORECASE,
)
_ZH_STRICT_RE = re.compile(
    r"严格|字数|不超过|不少于|必须包含|只能输出|仅输出|禁止使用|按以下格式|格式要求|输出JSON|用中文"
)
_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
_QA_RE = re.compile(
    r"\b(?:what\s+is|who\s+is|when\s+did|where\s+is|latest|current|release|version|"
    r"today|news|price|policy|docs|documentation|cve|benchmark)\b|"
    r"是什么|最新|版本|目前|今天|价格|政策|内部|文档|查询|发布",
    re.IGNORECASE,
)


class AdaptiveBanditRouter:
    """Disk-persisted contextual UCB1 router choosing (effort, kb_top_k, web_allowed)."""

    def __init__(
        self,
        store: DiskEvolveStore,
        arms: Sequence[BanditArm] = DEFAULT_ARMS,
        exploration_c: float = 1.15,
    ) -> None:
        self.store = store
        self.arms: Tuple[BanditArm, ...] = tuple(arms)
        self.arm_map: Dict[str, BanditArm] = {a.arm_id: a for a in self.arms}
        self.exploration_c = float(exploration_c)

    @staticmethod
    def classify_context(prompt: str) -> str:
        text = prompt or ""
        if _CODE_RE.search(text):
            return "code"
        if _MATH_RE.search(text):
            return "math_logic"
        cjk_count = len(_CJK_CHAR_RE.findall(text))
        if cjk_count >= 4 and _ZH_STRICT_RE.search(text):
            return "zh_strict"
        if _QA_RE.search(text):
            return "knowledge_qa"
        if cjk_count >= 12 and (cjk_count / float(max(1, len(text)))) > 0.35:
            return "zh_strict"
        return "general"

    def select_arm(
        self, prompt: str, offline_only: bool = False
    ) -> Tuple[str, BanditArm]:
        bucket = self.classify_context(prompt)
        candidates = [a for a in self.arms if (not offline_only) or (not a.web_allowed)]
        if not candidates:
            candidates = list(self.arms)

        stats = self.store.get_bandit_arms(bucket)
        priors = _CONTEXT_PRIORS.get(bucket, _CONTEXT_PRIORS["general"])

        unpulled = [
            a for a in candidates if int(stats.get(a.arm_id, {}).get("pulls", 0)) <= 0
        ]
        if unpulled:
            unpulled.sort(key=lambda a: priors.get(a.arm_id, 0.5), reverse=True)
            return bucket, unpulled[0]

        total_pulls = sum(
            max(1, int(stats[a.arm_id]["pulls"]))
            for a in candidates
            if a.arm_id in stats
        )
        log_total = math.log(max(2, total_pulls))

        best_arm = candidates[0]
        best_ucb = float("-inf")
        for arm in candidates:
            st = stats[arm.arm_id]
            pulls = max(1, int(st["pulls"]))
            mean_reward = float(st["reward_sum"]) / float(pulls)
            ucb = mean_reward + self.exploration_c * math.sqrt(log_total / float(pulls))
            if ucb > best_ucb:
                best_ucb = ucb
                best_arm = arm
        return bucket, best_arm

    def record_outcome(
        self,
        context_bucket: str,
        arm_id: str,
        outcome_score: float,
        latency_ms: float = 0.0,
    ) -> float:
        """Update persisted bandit arm with verified outcome score and latency penalty."""
        score_f = float(outcome_score)
        lat_f = float(latency_ms)
        if not math.isfinite(score_f) or not math.isfinite(lat_f):
            raise ValueError("outcome_score and latency_ms must be finite")
        latency_penalty = min(0.25, max(0.0, lat_f / 20000.0))
        reward = round(score_f - latency_penalty, 6)
        self.store.update_bandit_arm(
            context_bucket=context_bucket,
            arm_id=arm_id,
            reward=reward,
            latency_ms=lat_f,
        )
        return reward

    def get_rankings(self) -> Dict[str, List[Dict[str, Any]]]:
        rows = self.store.get_all_bandit_stats()
        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for r in rows:
            pulls = max(1, int(r["pulls"]))
            entry = {
                "arm_id": r["arm_id"],
                "pulls": int(r["pulls"]),
                "mean_reward": round(float(r["reward_sum"]) / float(pulls), 4),
                "avg_latency_ms": round(float(r["avg_latency_ms"]), 2),
            }
            grouped.setdefault(str(r["context_bucket"]), []).append(entry)
        for bucket in grouped:
            grouped[bucket].sort(key=lambda x: x["mean_reward"], reverse=True)
        return grouped


# ----------------------------------------------------------------------
# 2. Experience Distiller (Immediate Zero-Training Memory Evolution)
# ----------------------------------------------------------------------
class ExperienceDistiller:
    """Distills compact verified rules and corrections into the disk experience_bank."""

    def __init__(self, store: DiskEvolveStore) -> None:
        self.store = store

    @staticmethod
    def _derive_title(prompt: str, max_len: int = 96) -> str:
        clean = re.sub(r"\s+", " ", (prompt or "").strip())
        if not clean:
            return "learned_experience"
        if len(clean) <= max_len:
            return clean
        return clean[: max_len - 3].rstrip() + "..."

    @staticmethod
    def _extract_keywords(prompt: str, answer: str, max_kw: int = 24) -> str:
        tokens = tokenize_multilingual(f"{prompt} {answer}")
        seen = set()
        ordered: List[str] = []
        for tok in tokens:
            if tok not in seen and len(tok) >= 2:
                seen.add(tok)
                ordered.append(tok)
            if len(ordered) >= max_kw:
                break
        return ", ".join(ordered)

    @staticmethod
    def validate_content(text: str) -> Tuple[bool, str]:
        """Syntax/schema admission guard preventing broken code or JSON from poisoning memory."""
        s = (text or "").strip()
        if not s:
            return False, "empty_content"
        for py_block in re.findall(r"```(?:python|py)\s*\n([\s\S]*?)```", s, re.I):
            try:
                ast.parse(py_block)
            except SyntaxError as exc:
                return False, f"invalid_python_syntax:L{exc.lineno}:{exc.msg}"
        for js_block in re.findall(r"```json\s*\n([\s\S]*?)```", s, re.I):
            try:
                json.loads(js_block)
            except json.JSONDecodeError as exc:
                return False, f"invalid_json_syntax:{exc.msg}"
        low = s.lower()
        if "<svg" in low and "</svg>" not in low:
            return False, "unclosed_svg_tag"
        if "<html" in low and "</html>" not in low:
            return False, "unclosed_html_tag"
        return True, "ok"

    def distill_and_store(
        self,
        prompt: str,
        response: str,
        rating: int,
        correction: str = "",
        domain: str = "general",
        source: Optional[str] = None,
    ) -> Optional[int]:
        """Persist a syntax-verified correction or accepted solution into experience_bank."""
        clean_prompt = (prompt or "").strip()
        clean_corr = (correction or "").strip()
        clean_resp = (response or "").strip()

        if clean_corr:
            ok, reason = self.validate_content(clean_corr)
            if not ok:
                self.store.log_audit(
                    "kb_admission_rejected",
                    {"source": source or "user_correction", "reason": reason},
                )
                return None
            chosen_src = source or "user_correction"
            confidence = 0.96
            title = self._derive_title(clean_prompt)
            lesson = (
                f"Context: {clean_prompt[:320]}\n"
                f"Verified Correction: {clean_corr[:1200]}"
            )
            keywords = self._extract_keywords(clean_prompt, clean_corr)
            exp_id = self.store.upsert_experience(
                category=domain or "general",
                title=title,
                content=lesson,
                keywords=keywords,
                source=chosen_src,
                confidence=confidence,
                supersede_existing=True,
            )
            self.store.log_audit(
                "kb_upsert",
                {
                    "experience_id": exp_id,
                    "source": chosen_src,
                    "category": domain or "general",
                    "title": title[:80],
                },
            )
            return exp_id

        if int(rating) > 0 and len(clean_resp) >= 8:
            ok, reason = self.validate_content(clean_resp)
            if not ok:
                self.store.log_audit(
                    "kb_admission_rejected",
                    {"source": source or "user_accepted", "reason": reason},
                )
                return None
            chosen_src = source or "user_accepted"
            confidence = 0.84
            title = self._derive_title(clean_prompt)
            lesson = (
                f"Context: {clean_prompt[:320]}\n"
                f"Verified Answer: {clean_resp[:1200]}"
            )
            keywords = self._extract_keywords(clean_prompt, clean_resp)
            exp_id = self.store.upsert_experience(
                category=domain or "general",
                title=title,
                content=lesson,
                keywords=keywords,
                source=chosen_src,
                confidence=confidence,
                supersede_existing=True,
            )
            self.store.log_audit(
                "kb_upsert",
                {
                    "experience_id": exp_id,
                    "source": chosen_src,
                    "category": domain or "general",
                    "title": title[:80],
                },
            )
            return exp_id

        return None


# ----------------------------------------------------------------------
# 3. Offline KL-Anchored RPO LoRA Evolver + Zero-Regression Canary Gate
# ----------------------------------------------------------------------
@dataclass
class EvolutionResult:
    status: str  # SKIPPED_INSUFFICIENT_PAIRS | PROMOTED | ROLLED_BACK_REGRESSION | FAILED_TRAINER
    generation: str
    pairs_used: int
    baseline_scores: Dict[str, float] = field(default_factory=dict)
    candidate_scores: Dict[str, float] = field(default_factory=dict)
    regressions: Dict[str, float] = field(default_factory=dict)
    adapter_path: Optional[str] = None
    quarantine_path: Optional[str] = None
    pairs_jsonl: Optional[str] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class OfflineLoRAEvolver:
    """Exports RPO pairs, trains candidate LoRA adapters, and enforces a Zero-Regression Canary Gate."""

    def __init__(self, config: ModelBankConfig, store: DiskEvolveStore) -> None:
        self.config = config
        self.store = store

    def _next_generation_name(self) -> str:
        nxt = self.store.increment_meta_counter("lora_generation_counter")
        return f"gen-{nxt}"

    @staticmethod
    def _prompt_to_messages(prompt: str) -> List[Dict[str, str]]:
        trimmed = (prompt or "").strip()
        if trimmed.startswith("["):
            try:
                parsed = json.loads(trimmed)
                if isinstance(parsed, list) and all(
                    isinstance(m, dict) and "role" in m and "content" in m
                    for m in parsed
                ):
                    return parsed
            except json.JSONDecodeError:
                pass
        return [{"role": "user", "content": prompt or ""}]

    def export_rpo_jsonl(
        self,
        output_path: Union[str, Path],
        limit: Optional[int] = None,
    ) -> Tuple[Path, List[int]]:
        """Export unconsumed RPO preference pairs to TRL/PEFT-compatible JSONL."""
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        rows = self.store.get_unconsumed_rpo_pairs(limit=limit)
        pair_ids: List[int] = []
        tmp = target.with_suffix(target.suffix + ".tmp")

        with tmp.open("w", encoding="utf-8") as fh:
            for r in rows:
                pair_ids.append(int(r["id"]))
                record = {
                    "id": int(r["id"]),
                    "messages": self._prompt_to_messages(str(r["prompt"])),
                    "prompt": str(r["prompt"]),
                    "chosen_reasoning": str(r["chosen_reasoning"] or ""),
                    "chosen_content": str(r["chosen_content"] or ""),
                    "rejected_reasoning": str(r["rejected_reasoning"] or ""),
                    "rejected_content": str(r["rejected_content"] or ""),
                    "domain": str(r["domain"] or "general"),
                    "effort": str(r["effort"] or "high"),
                    "verifier_tag": str(r["verifier_tag"] or "user_feedback"),
                }
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")

        tmp.replace(target)
        return target, pair_ids

    def default_subprocess_trainer(self, pairs_jsonl: Path, output_dir: Path) -> Path:
        """Invoke configured offline RPO LoRA trainer as an isolated subprocess."""
        script = self.config.rpo_trainer_script
        base_model = self.config.base_model_path
        if not script or not Path(script).exists():
            raise FileNotFoundError(
                f"Configured rpo_trainer_script not found: {script!r}"
            )
        if not base_model:
            raise ValueError("config.base_model_path must be set for default trainer")
        output_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            sys.executable,
            str(script),
            "--base-model",
            str(base_model),
            "--pairs",
            str(pairs_jsonl),
            "--out",
            str(output_dir),
        ]
        subprocess.run(cmd, check=True)
        adapter_sub = output_dir / "adapter"
        return adapter_sub if adapter_sub.exists() else output_dir

    @staticmethod
    def _atomic_write_json(path: Path, data: Dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        os.replace(str(tmp), str(path))

    def run_evolution_cycle(
        self,
        trainer_fn: Optional[Callable[[Path, Path], Any]] = None,
        canary_eval_fn: Optional[Callable[[Path], Any]] = None,
        baseline_scores: Optional[Dict[str, float]] = None,
        min_pairs: int = 16,
    ) -> EvolutionResult:
        """Run one complete offline LoRA RPO cycle guarded by a strict Zero-Regression Canary Gate."""
        pending = self.store.get_unconsumed_rpo_pairs()
        if len(pending) < int(min_pairs):
            return EvolutionResult(
                status="SKIPPED_INSUFFICIENT_PAIRS",
                generation=self.store.get_meta("active_lora_generation", "gen-0-base"),
                pairs_used=len(pending),
            )

        gen = self._next_generation_name()
        pairs_jsonl = self.config.exports_dir / f"rpo_{gen}.jsonl"
        exported_path, pair_ids = self.export_rpo_jsonl(pairs_jsonl)

        candidate_dir = self.config.adapters_dir / "candidates" / gen
        candidate_dir.mkdir(parents=True, exist_ok=True)

        trainer = trainer_fn or self.default_subprocess_trainer
        try:
            trained_ret = trainer(exported_path, candidate_dir)
            candidate_path = (
                Path(trained_ret) if trained_ret is not None else candidate_dir
            )
            if not candidate_path.exists():
                candidate_path.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            err = f"{type(exc).__name__}: {exc}"
            self.store.log_audit(
                "lora_trainer_failed",
                {"generation": gen, "error": err, "pairs_count": len(pair_ids)},
            )
            return EvolutionResult(
                status="FAILED_TRAINER",
                generation=gen,
                pairs_used=len(pair_ids),
                pairs_jsonl=str(exported_path),
                error=err,
            )

        if canary_eval_fn is None:
            raise ValueError("canary_eval_fn is required to enforce Zero-Regression gate")

        eval_out = canary_eval_fn(candidate_path)
        base_map: Dict[str, float]
        cand_map: Dict[str, float]

        if isinstance(eval_out, tuple) and len(eval_out) == 2:
            base_map = {str(k): float(v) for k, v in eval_out[0].items()}
            cand_map = {str(k): float(v) for k, v in eval_out[1].items()}
        elif (
            isinstance(eval_out, dict)
            and "baseline" in eval_out
            and "candidate" in eval_out
        ):
            base_map = {str(k): float(v) for k, v in eval_out["baseline"].items()}
            cand_map = {str(k): float(v) for k, v in eval_out["candidate"].items()}
        elif isinstance(eval_out, dict):
            cand_map = {str(k): float(v) for k, v in eval_out.items()}
            if baseline_scores is not None:
                base_map = {str(k): float(v) for k, v in baseline_scores.items()}
            else:
                saved = self.store.get_meta("canary_baseline_scores", "{}")
                base_map = {str(k): float(v) for k, v in json.loads(saved).items()}
        else:
            raise ValueError("Unexpected return value from canary_eval_fn")

        if not base_map:
            raise ValueError("Baseline canary scores cannot be empty")

        regressions: Dict[str, float] = {}
        for suite, base_val in base_map.items():
            cand_val = cand_map.get(suite, float("-inf"))
            if (
                not math.isfinite(base_val)
                or not math.isfinite(cand_val)
                or cand_val < base_val
            ):
                diff = (cand_val - base_val) if (math.isfinite(cand_val) and math.isfinite(base_val)) else -1.0
                regressions[suite] = round(diff, 6)

        if not regressions:
            active_root = self.config.adapters_dir / "active"
            active_target = active_root / gen
            active_root.mkdir(parents=True, exist_ok=True)
            if active_target.exists():
                shutil.rmtree(active_target)
            if candidate_path.is_dir():
                shutil.copytree(candidate_path, active_target)
            else:
                active_target.mkdir(parents=True, exist_ok=True)
                shutil.copy2(candidate_path, active_target / candidate_path.name)

            manifest = {
                "active_generation": gen,
                "adapter_path": str(active_target),
                "promoted_at": time.time(),
                "pairs_used": len(pair_ids),
                "baseline_scores": base_map,
                "candidate_scores": cand_map,
            }
            self._atomic_write_json(
                self.config.adapters_dir / "active_manifest.json", manifest
            )

            self.store.set_meta("active_lora_generation", gen)
            self.store.set_meta("active_lora_path", str(active_target))
            self.store.set_meta(
                "canary_baseline_scores",
                json.dumps(cand_map, separators=(",", ":")),
            )
            self.store.set_meta("last_evolution_at", str(time.time()))
            self.store.mark_rpo_pairs_consumed(pair_ids, gen)
            self.store.log_audit(
                "PROMOTED",
                {
                    "generation": gen,
                    "pairs_used": len(pair_ids),
                    "baseline_scores": base_map,
                    "candidate_scores": cand_map,
                    "adapter_path": str(active_target),
                },
            )
            return EvolutionResult(
                status="PROMOTED",
                generation=gen,
                pairs_used=len(pair_ids),
                baseline_scores=base_map,
                candidate_scores=cand_map,
                regressions={},
                adapter_path=str(active_target),
                pairs_jsonl=str(exported_path),
            )

        quarantine_root = self.config.adapters_dir / "quarantine"
        quarantine_target = quarantine_root / gen
        quarantine_root.mkdir(parents=True, exist_ok=True)
        if quarantine_target.exists():
            shutil.rmtree(quarantine_target)
        if candidate_path.is_dir():
            shutil.move(str(candidate_path), str(quarantine_target))
        else:
            quarantine_target.mkdir(parents=True, exist_ok=True)
            shutil.move(
                str(candidate_path), str(quarantine_target / candidate_path.name)
            )

        self._atomic_write_json(
            quarantine_target / "quarantine_report.json",
            {
                "generation": gen,
                "status": "ROLLED_BACK_REGRESSION",
                "rolled_back_at": time.time(),
                "pairs_used": len(pair_ids),
                "baseline_scores": base_map,
                "candidate_scores": cand_map,
                "regressions": regressions,
                "retained_active_generation": self.store.get_meta(
                    "active_lora_generation", "gen-0-base"
                ),
            },
        )

        self.store.log_audit(
            "ROLLED_BACK_REGRESSION",
            {
                "generation": gen,
                "pairs_used": len(pair_ids),
                "baseline_scores": base_map,
                "candidate_scores": cand_map,
                "regressions": regressions,
                "quarantine_path": str(quarantine_target),
            },
        )
        return EvolutionResult(
            status="ROLLED_BACK_REGRESSION",
            generation=gen,
            pairs_used=len(pair_ids),
            baseline_scores=base_map,
            candidate_scores=cand_map,
            regressions=regressions,
            adapter_path=self.store.get_meta("active_lora_path", "") or None,
            quarantine_path=str(quarantine_target),
            pairs_jsonl=str(exported_path),
        )


# ----------------------------------------------------------------------
# 4. Speculative Background Prefetcher
# ----------------------------------------------------------------------
class SpeculativePrefetcher:
    """Low-priority anticipatory knowledge prefetcher warming cache from turn context."""

    _TOPIC_FOLLOWUPS: Sequence[Tuple[re.Pattern, str]] = (
        (
            re.compile(r"\b(postgresql|postgres)\s*(1[4-9])?\b", re.I),
            "{entity} failover replication monitoring best practices",
        ),
        (
            re.compile(r"\b(openssl|tls|cve-\d{4}-\d+)\b", re.I),
            "{entity} patch version remediation advisory",
        ),
        (
            re.compile(r"\b(vllm|cuda|gguf|llama\.cpp|strata)\b", re.I),
            "{entity} throughput tuning kv cache quantization",
        ),
        (
            re.compile(r"\b(kubernetes|k8s|docker|nginx|redis|kafka)\b", re.I),
            "{entity} high concurrency production tuning troubleshooting",
        ),
    )

    def __init__(
        self,
        config: ModelBankConfig,
        store: DiskEvolveStore,
        web_gateway: Any,
        max_inflight: int = 2,
    ) -> None:
        self.config = config
        self.store = store
        self.web_gateway = web_gateway
        self._max_inflight = max(1, int(max_inflight))
        self._sem: Optional[asyncio.Semaphore] = None
        self._recent_keys: Dict[str, float] = {}
        self._bg_tasks: set = set()
        self.prefetches_scheduled: int = 0
        self.prefetches_completed: int = 0
        self.prefetches_skipped_load: int = 0

    def _get_sem(self) -> asyncio.Semaphore:
        if self._sem is None:
            self._sem = asyncio.Semaphore(self._max_inflight)
        return self._sem

    def predict_followup_queries(
        self, user_prompt: str, assistant_answer: str, max_queries: int = 2
    ) -> List[str]:
        """Predict compact, PII-free follow-up queries with zero extra LLM calls."""
        combined = f"{user_prompt}\n{assistant_answer}"
        out: List[str] = []
        seen = set()
        for pat, tmpl in self._TOPIC_FOLLOWUPS:
            m = pat.search(combined)
            if m:
                entity = " ".join(m.group(0).split())
                q = tmpl.format(entity=entity)
                k = q.lower()
                if k not in seen:
                    seen.add(k)
                    out.append(q)
                if len(out) >= max_queries:
                    break
        return out

    async def _run_prefetch(self, query: str) -> None:
        try:
            async with self._get_sem():
                if self.store.get_web_evidence_exact(query, allow_stale=False) is not None:
                    return
                res = await self.web_gateway.search(query, max_results=3)
                if res.snippets:
                    self.prefetches_completed += 1
                    self.store.log_audit(
                        "speculative_prefetch",
                        {"query": query[:120], "status": res.status, "sources": len(res.snippets)},
                    )
        except Exception:
            pass

    def maybe_schedule(
        self,
        user_prompt: str,
        assistant_answer: str,
        active_requests: int,
    ) -> List[asyncio.Task]:
        """Schedule non-blocking background prefetch ONLY under spare load & healthy network."""
        if not self.config.enable_speculative_prefetch:
            return []
        if self.config.notification_mode == "offline_only":
            return []
        if self.web_gateway.circuit_state != "CLOSED":
            return []
        max_load = max(1, int(self.config.max_concurrent_llm * self.config.prefetch_max_load_ratio))
        if active_requests >= max_load:
            self.prefetches_skipped_load += 1
            return []

        now = time.monotonic()
        tasks: List[asyncio.Task] = []
        for q in self.predict_followup_queries(user_prompt, assistant_answer):
            key = q.lower()
            if key in self._recent_keys and (now - self._recent_keys[key]) < 300.0:
                continue
            self._recent_keys[key] = now
            self.prefetches_scheduled += 1
            task = asyncio.create_task(self._run_prefetch(q))
            self._bg_tasks.add(task)
            task.add_done_callback(self._bg_tasks.discard)
            tasks.append(task)
        return tasks

    def get_metrics(self) -> Dict[str, Any]:
        return {
            "enabled": self.config.enable_speculative_prefetch,
            "prefetches_scheduled": self.prefetches_scheduled,
            "prefetches_completed": self.prefetches_completed,
            "prefetches_skipped_load": self.prefetches_skipped_load,
        }


# ----------------------------------------------------------------------
# 5. Multimodal Visual Self-Critique Helper
# ----------------------------------------------------------------------
class VisualCritiqueHelper:
    """Multimodal render-inspect-refine payload builder for Qwen4-35B-A3B-ModelBank Vision.

    Feeds a rendered PNG/JPEG frame (from HTML/Three.js/WebGL2/SVG/Manim/OpenSCAD) back
    into the model's Vision encoder to self-critique composition, typography,
    lighting, contrast, and clipping before returning the final polished artifact.
    """

    @staticmethod
    def get_aesthetic_rubric() -> str:
        """Return the canonical visual & aesthetic critique checklist for 3D/Shader/UI/SVG verification."""
        return (
            "1) Composition & hierarchy (clean whitespace, clear focal point, zero clipped labels); "
            "2) Lighting, materials & depth (coherent color palette, crisp contrast, non-flat shading); "
            "3) Structural completeness (valid HTML/SVG/GLSL tags, balanced braces, responsive resize, zero TODO stubs); "
            "4) Typography & readability (legible scale, alignment, dark/light contrast compliance)."
        )

    @staticmethod
    def build_critique_messages(
        original_prompt: str,
        artifact_summary: str,
        image_bytes: bytes,
        mime_type: str = "image/png",
    ) -> List[Dict[str, Any]]:
        b64 = base64.b64encode(image_bytes).decode("ascii")
        data_uri = f"data:{mime_type};base64,{b64}"
        return [
            {
                "role": "system",
                "content": (
                    "You are a senior visual & engineering reviewer inspecting a rendered preview. "
                    "Audit composition, spacing, contrast, label overlap, lighting/material realism, "
                    "and alignment against the specification. Return crisp, actionable fixes or PASS."
                ),
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            f"Specification:\n{original_prompt[:1200]}\n\n"
                            f"Current artifact summary:\n{artifact_summary[:800]}\n\n"
                            "Inspect this rendered frame critically and list concrete defects "
                            "(or reply PASS if publication-ready)."
                        ),
                    },
                    {"type": "image_url", "image_url": {"url": data_uri}},
                ],
            },
        ]
