"""Crash-proof SQLite WAL + FTS5 persistent NVMe storage with optional Tier-0 RAMDisk acceleration for ModelBank."""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from .ram_cache import RamDiskHotCache

_MAX_CAPSULE_MANIFEST_BYTES = 1 * 1024 * 1024
_DEFAULT_MAX_CAPSULE_DB_BYTES = 512 * 1024 * 1024
_MAX_AUDIT_LOG_ROWS = 10_000
_AUDIT_PRUNE_INTERVAL = 500
_REQUIRED_CAPSULE_TABLES = frozenset(
    {
        "store_meta",
        "response_cache",
        "web_evidence_cache",
        "experience_bank",
        "rpo_preference_queue",
        "bandit_policy",
        "audit_log",
    }
)

_ASCII_TOKEN_RE = re.compile(r"[a-z0-9_]{2,}")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_WHITESPACE_RE = re.compile(r"\s+")

_SOURCE_WEIGHTS: Dict[str, float] = {
    "admin_kb": 1.15,
    "unit_test": 1.12,
    "user_correction": 1.18,
    "user_accepted": 1.00,
}


def normalize_text(text: str) -> str:
    """Canonicalize whitespace and casing for deterministic cache keys."""
    return _WHITESPACE_RE.sub(" ", (text or "").strip()).lower()


def tokenize_multilingual(text: str) -> List[str]:
    """Extract ASCII words plus CJK unigrams and bigrams for EN+ZH retrieval."""
    lowered = (text or "").lower()
    tokens: List[str] = _ASCII_TOKEN_RE.findall(lowered)
    for run in _CJK_RUN_RE.findall(lowered):
        if len(run) == 1:
            tokens.append(run)
        else:
            for ch in run:
                tokens.append(ch)
            for idx in range(len(run) - 1):
                tokens.append(run[idx : idx + 2])
    return tokens


def _build_fts5_or_query(text: str, max_terms: int = 16) -> str:
    """Build a syntax-safe FTS5 OR query from ASCII words and CJK spans."""
    lowered = (text or "").lower()
    terms: List[str] = []
    seen = set()
    for tok in _ASCII_TOKEN_RE.findall(lowered):
        if tok not in seen:
            seen.add(tok)
            terms.append(tok)
    for run in _CJK_RUN_RE.findall(lowered):
        if run not in seen:
            seen.add(run)
            terms.append(run)
        if len(run) >= 2:
            for idx in range(min(len(run) - 1, 8)):
                bg = run[idx : idx + 2]
                if bg not in seen:
                    seen.add(bg)
                    terms.append(bg)
    if not terms:
        return ""
    escaped = ['"' + t.replace('"', '""') + '"' for t in terms[:max_terms]]
    return " OR ".join(escaped)


def _bm25_token_score(
    query_tokens: Sequence[str],
    doc_tokens: Sequence[str],
    avg_doc_len: float,
    idf_map: Dict[str, float],
    k1: float = 1.5,
    b: float = 0.75,
) -> float:
    """Pure-Python BM25 fallback/hybrid scorer supporting EN and CJK tokens."""
    if not query_tokens or not doc_tokens:
        return 0.0
    tf = Counter(doc_tokens)
    doc_len = float(len(doc_tokens))
    norm = max(1.0, avg_doc_len)
    score = 0.0
    for qt in set(query_tokens):
        freq = tf.get(qt, 0)
        if freq <= 0:
            continue
        idf = idf_map.get(qt, 1.0)
        denom = freq + k1 * (1.0 - b + b * (doc_len / norm))
        score += idf * ((freq * (k1 + 1.0)) / max(1e-9, denom))
    return score


class DiskEvolveStore:
    """SQLite WAL-backed NVMe disk cache, FTS5 memory bank, RPO queue, bandit state, and audit log."""

    def __init__(
        self,
        db_path: Union[str, Path],
        max_disk_cache_mb: float = 2048.0,
        default_response_ttl_s: int = 3600,
        default_web_ttl_s: int = 21600,
        force_disable_fts5: bool = False,
        max_disk_cache_bytes_override: Optional[int] = None,
        min_free_disk_pct: float = 15.0,
        min_free_disk_gb: float = 10.0,
        min_free_ram_pct: float = 20.0,
        disk_usage_probe: Optional[Any] = None,
        ram_usage_probe: Optional[Any] = None,
        ram_cache: Optional[RamDiskHotCache] = None,
        max_capsule_db_bytes: int = _DEFAULT_MAX_CAPSULE_DB_BYTES,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.max_disk_cache_bytes = (
            int(max_disk_cache_bytes_override)
            if max_disk_cache_bytes_override is not None
            else max(1024, int(max_disk_cache_mb * 1024 * 1024))
        )
        self.max_capsule_db_bytes = max(1024, int(max_capsule_db_bytes))
        self.default_response_ttl_s = int(default_response_ttl_s)
        self.default_web_ttl_s = int(default_web_ttl_s)
        self.min_free_disk_pct = max(0.0, min(95.0, float(min_free_disk_pct)))
        self.min_free_disk_gb = max(0.0, float(min_free_disk_gb))
        self.min_free_ram_pct = max(0.0, min(95.0, float(min_free_ram_pct)))
        self._disk_usage_probe = disk_usage_probe
        self._ram_usage_probe = ram_usage_probe
        self._probe_lock = threading.Lock()
        self._probe_disk_ts: float = 0.0
        self._probe_ram_ts: float = 0.0
        self._probe_cache_disk: Tuple[float, float] = (100.0, 1000.0)
        self._probe_cache_ram: float = 100.0
        self._audit_inserts_since_prune: int = 0
        self.ram_cache: Optional[RamDiskHotCache] = ram_cache
        self.disk_growth_frozen: bool = False
        self.ram_pressure_active: bool = False
        self._lock = threading.RLock()
        self._closed = False
        self.fts5_enabled = False

        self._conn = sqlite3.connect(
            str(self.db_path),
            timeout=30.0,
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        self._configure_pragmas()
        self._init_schema(force_disable_fts5=force_disable_fts5)

    def attach_ram_cache(self, ram_cache: Optional[RamDiskHotCache]) -> None:
        """Attach or replace the Tier-0 RAM/tmpfs hot cache."""
        with self._lock:
            self.ram_cache = ram_cache

    def _configure_pragmas(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            # Set busy_timeout FIRST so journal_mode=WAL never fails immediately under contention
            cur.execute("PRAGMA busy_timeout=30000;")
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA journal_size_limit=67108864;")
            cur.execute("PRAGMA synchronous=NORMAL;")
            cur.execute("PRAGMA cache_size=-64000;")
            cur.execute("PRAGMA temp_store=MEMORY;")
            cur.execute("PRAGMA foreign_keys=ON;")
            self._conn.commit()

    def _init_schema(self, force_disable_fts5: bool = False) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS store_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS response_cache (
                    cache_key TEXT PRIMARY KEY,
                    prompt_preview TEXT NOT NULL,
                    effort TEXT NOT NULL,
                    kb_version INTEGER NOT NULL,
                    response_json TEXT NOT NULL,
                    hits INTEGER NOT NULL DEFAULT 0,
                    bytes INTEGER NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    last_accessed REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_response_cache_lru
                    ON response_cache(last_accessed ASC);
                CREATE INDEX IF NOT EXISTS idx_response_cache_exp
                    ON response_cache(expires_at ASC);

                CREATE TABLE IF NOT EXISTS web_evidence_cache (
                    query_hash TEXT PRIMARY KEY,
                    normalized_query TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    evidence_text TEXT NOT NULL DEFAULT '',
                    trust_score REAL NOT NULL,
                    bytes INTEGER NOT NULL,
                    fetched_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    hits INTEGER NOT NULL DEFAULT 0,
                    last_accessed REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_web_cache_lru
                    ON web_evidence_cache(last_accessed ASC);
                CREATE INDEX IF NOT EXISTS idx_web_cache_exp
                    ON web_evidence_cache(expires_at ASC);

                CREATE TABLE IF NOT EXISTS experience_bank (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    keywords TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT 'admin_kb',
                    confidence REAL NOT NULL DEFAULT 0.85,
                    version INTEGER NOT NULL DEFAULT 1,
                    superseded_by INTEGER DEFAULT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    hit_count INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_exp_active
                    ON experience_bank(superseded_by, category);
                CREATE INDEX IF NOT EXISTS idx_exp_cat_title
                    ON experience_bank(category, title);

                CREATE TABLE IF NOT EXISTS rpo_preference_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    prompt TEXT NOT NULL,
                    chosen_reasoning TEXT NOT NULL DEFAULT '',
                    chosen_content TEXT NOT NULL,
                    rejected_reasoning TEXT NOT NULL DEFAULT '',
                    rejected_content TEXT NOT NULL,
                    domain TEXT NOT NULL DEFAULT 'general',
                    effort TEXT NOT NULL DEFAULT 'high',
                    verifier_tag TEXT NOT NULL DEFAULT 'user_feedback',
                    consumed INTEGER NOT NULL DEFAULT 0,
                    consumed_by_generation TEXT DEFAULT NULL,
                    created_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rpo_consumed
                    ON rpo_preference_queue(consumed, id);

                CREATE TABLE IF NOT EXISTS bandit_policy (
                    context_bucket TEXT NOT NULL,
                    arm_id TEXT NOT NULL,
                    pulls INTEGER NOT NULL DEFAULT 0,
                    reward_sum REAL NOT NULL DEFAULT 0.0,
                    avg_latency_ms REAL NOT NULL DEFAULT 0.0,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (context_bucket, arm_id)
                );

                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_audit_type_time
                    ON audit_log(event_type, created_at DESC);
                """
            )
            cur.execute(
                "INSERT OR IGNORE INTO store_meta(key, value) VALUES ('kb_version', '1')"
            )
            cur.execute(
                "INSERT OR IGNORE INTO store_meta(key, value) VALUES ('active_lora_generation', 'gen-0-base')"
            )
            cur.execute(
                "INSERT OR IGNORE INTO store_meta(key, value) VALUES ('active_lora_path', '')"
            )
            self._conn.commit()

            if not force_disable_fts5:
                try:
                    cur.execute(
                        """
                        CREATE VIRTUAL TABLE IF NOT EXISTS web_evidence_fts USING fts5(
                            query_hash UNINDEXED,
                            normalized_query,
                            evidence_text
                        );
                        """
                    )
                    cur.execute(
                        """
                        CREATE VIRTUAL TABLE IF NOT EXISTS experience_bank_fts USING fts5(
                            exp_id UNINDEXED,
                            category,
                            title,
                            content,
                            keywords
                        );
                        """
                    )
                    self._conn.commit()
                    self.fts5_enabled = True
                except sqlite3.OperationalError:
                    self.fts5_enabled = False

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                try:
                    self._conn.execute("PRAGMA wal_checkpoint(PASSIVE);")
                except sqlite3.Error:
                    pass
                self._conn.close()
                self._closed = True

    def __enter__(self) -> "DiskEvolveStore":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Metadata helpers
    # ------------------------------------------------------------------
    def get_meta(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM store_meta WHERE key = ?", (key,)
            ).fetchone()
            return str(row["value"]) if row is not None else default

    def set_meta(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO store_meta(key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )
            self._conn.commit()

    def increment_meta_counter(self, key: str) -> int:
        """Atomically increment an integer store_meta counter under self._lock."""
        with self._lock:
            try:
                row = self._conn.execute(
                    "SELECT value FROM store_meta WHERE key = ?", (key,)
                ).fetchone()
                try:
                    nxt = (int(row["value"]) if row is not None else 0) + 1
                except ValueError:
                    nxt = 1
                self._conn.execute(
                    "INSERT INTO store_meta(key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, str(nxt)),
                )
                self._conn.commit()
                return nxt
            except Exception:
                self._conn.rollback()
                raise

    def get_kb_version(self) -> int:
        try:
            return int(self.get_meta("kb_version", "1"))
        except ValueError:
            return 1

    def _bump_kb_version_locked(self) -> int:
        row = self._conn.execute(
            "SELECT value FROM store_meta WHERE key = 'kb_version'"
        ).fetchone()
        next_v = (int(row["value"]) if row is not None else 0) + 1
        self._conn.execute(
            "INSERT INTO store_meta(key, value) VALUES ('kb_version', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (str(next_v),),
        )
        return next_v

    # ------------------------------------------------------------------
    # Tier-0 RAMDisk + Tier-1 NVMe Disk Response Cache (write-through)
    # ------------------------------------------------------------------
    @staticmethod
    def make_response_cache_key(
        normalized_prompt: str,
        effort: str,
        kb_version: int,
        model: str = "",
        extra_salt: str = "",
    ) -> str:
        payload = f"{normalize_text(normalized_prompt)}||{effort.strip().lower()}||{int(kb_version)}||{model.strip()}"
        if extra_salt:
            payload += f"||{extra_salt}"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def get_response_cache_with_tier(
        self, cache_key: str
    ) -> Tuple[Optional[Dict[str, Any]], str]:
        """Lookup response cache across Tier-0 RAMDisk -> Tier-1 NVMe SQLite WAL."""
        if self.ram_cache is not None:
            ram_hit = self.ram_cache.get("response", cache_key)
            if ram_hit is not None:
                return ram_hit, "ram_response"

        now = time.time()
        with self._lock:
            row = self._conn.execute(
                "SELECT response_json, expires_at FROM response_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if row is None:
                return None, "miss"
            expires_at = float(row["expires_at"])
            if expires_at <= now:
                self._conn.execute(
                    "DELETE FROM response_cache WHERE cache_key = ?", (cache_key,)
                )
                self._conn.commit()
                return None, "miss"
            self._conn.execute(
                "UPDATE response_cache SET hits = hits + 1, last_accessed = ? WHERE cache_key = ?",
                (now, cache_key),
            )
            self._conn.commit()
            obj = json.loads(row["response_json"])

        if self.ram_cache is not None:
            rem_ttl = max(1, int(expires_at - now))
            self.ram_cache.put("response", cache_key, obj, ttl_s=rem_ttl)
        return obj, "disk_response"

    def get_response_cache(self, cache_key: str) -> Optional[Dict[str, Any]]:
        obj, _ = self.get_response_cache_with_tier(cache_key)
        return obj

    def put_response_cache(
        self,
        cache_key: str,
        prompt_preview: str,
        effort: str,
        kb_version: int,
        response_obj: Dict[str, Any],
        ttl_s: Optional[int] = None,
    ) -> int:
        now = time.time()
        ttl = self.default_response_ttl_s if ttl_s is None else int(ttl_s)
        expires_at = now + max(1, ttl)
        raw_json = json.dumps(response_obj, ensure_ascii=False, separators=(",", ":"))
        size_bytes = len(raw_json.encode("utf-8"))
        preview = (prompt_preview or "")[:240]

        headroom = self.check_resource_watermarks()
        do_wal_truncate = False
        with self._lock:
            try:
                if headroom["disk_growth_frozen"]:
                    self._emergency_evict_locked(now, target_ratio=0.75)
                    self._conn.commit()
                    do_wal_truncate = True
                    size_bytes = 0
                else:
                    self._conn.execute(
                        """
                        INSERT INTO response_cache(
                            cache_key, prompt_preview, effort, kb_version,
                            response_json, hits, bytes, created_at, expires_at, last_accessed
                        ) VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
                        ON CONFLICT(cache_key) DO UPDATE SET
                            prompt_preview = excluded.prompt_preview,
                            effort = excluded.effort,
                            kb_version = excluded.kb_version,
                            response_json = excluded.response_json,
                            bytes = excluded.bytes,
                            created_at = excluded.created_at,
                            expires_at = excluded.expires_at,
                            last_accessed = excluded.last_accessed
                        """,
                        (
                            cache_key,
                            preview,
                            effort,
                            int(kb_version),
                            raw_json,
                            size_bytes,
                            now,
                            expires_at,
                            now,
                        ),
                    )
                    self._evict_disk_cache_locked(now)
                    self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

        if do_wal_truncate:
            self._checkpoint_wal_truncate()
            return 0

        # Populate Tier-0 RAMDisk hot cache (write-through AFTER durable NVMe commit; respects pressure cap)
        if self.ram_cache is not None:
            self.ram_cache.put("response", cache_key, response_obj, ttl_s=ttl)
        return size_bytes

    def _evict_disk_cache_locked(self, now: float) -> int:
        """Enforce max_disk_cache_bytes across response_cache and web_evidence_cache via LRU."""
        evicted = 0
        cur = self._conn.execute(
            "DELETE FROM response_cache WHERE expires_at <= ?", (now,)
        )
        evicted += max(0, cur.rowcount)

        resp_bytes = int(
            self._conn.execute(
                "SELECT COALESCE(SUM(bytes), 0) AS s FROM response_cache"
            ).fetchone()["s"]
        )
        web_bytes = int(
            self._conn.execute(
                "SELECT COALESCE(SUM(bytes), 0) AS s FROM web_evidence_cache"
            ).fetchone()["s"]
        )
        total = resp_bytes + web_bytes
        if total <= self.max_disk_cache_bytes:
            return evicted

        rows = self._conn.execute(
            "SELECT cache_key, bytes FROM response_cache ORDER BY last_accessed ASC"
        ).fetchall()
        for r in rows:
            if total <= self.max_disk_cache_bytes:
                break
            self._conn.execute(
                "DELETE FROM response_cache WHERE cache_key = ?", (r["cache_key"],)
            )
            total -= int(r["bytes"])
            evicted += 1

        if total > self.max_disk_cache_bytes:
            wrows = self._conn.execute(
                "SELECT query_hash, bytes FROM web_evidence_cache ORDER BY last_accessed ASC"
            ).fetchall()
            for r in wrows:
                if total <= self.max_disk_cache_bytes:
                    break
                qh = r["query_hash"]
                self._conn.execute(
                    "DELETE FROM web_evidence_cache WHERE query_hash = ?", (qh,)
                )
                if self.fts5_enabled:
                    self._conn.execute(
                        "DELETE FROM web_evidence_fts WHERE query_hash = ?", (qh,)
                    )
                total -= int(r["bytes"])
                evicted += 1

        return evicted

    # ------------------------------------------------------------------
    # Tier-0 RAMDisk + Tier-1 NVMe Web Evidence Cache (exact + FTS5/BM25)
    # ------------------------------------------------------------------
    @staticmethod
    def make_web_query_hash(query: str) -> Tuple[str, str]:
        norm = normalize_text(query)
        return hashlib.sha256(norm.encode("utf-8")).hexdigest(), norm

    def put_web_evidence(
        self,
        query: str,
        evidence_obj: Dict[str, Any],
        trust_score: float,
        ttl_s: Optional[int] = None,
    ) -> str:
        qh, norm = self.make_web_query_hash(query)
        now = time.time()
        ttl = self.default_web_ttl_s if ttl_s is None else int(ttl_s)
        expires_at = now + max(1, ttl)
        raw_json = json.dumps(evidence_obj, ensure_ascii=False, separators=(",", ":"))
        size_bytes = len(raw_json.encode("utf-8"))

        snippets = evidence_obj.get("snippets") or []
        parts = [norm]
        for s in snippets:
            if isinstance(s, dict):
                parts.append(str(s.get("title") or ""))
                parts.append(str(s.get("content") or ""))
        evidence_text = " ".join(p for p in parts if p)[:8000]

        headroom = self.check_resource_watermarks()
        do_wal_truncate = False
        with self._lock:
            try:
                if headroom["disk_growth_frozen"]:
                    self._emergency_evict_locked(now, target_ratio=0.75)
                    self._conn.commit()
                    do_wal_truncate = True
                else:
                    self._conn.execute(
                        """
                        INSERT INTO web_evidence_cache(
                            query_hash, normalized_query, evidence_json, evidence_text,
                            trust_score, bytes, fetched_at, expires_at, hits, last_accessed
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                        ON CONFLICT(query_hash) DO UPDATE SET
                            normalized_query = excluded.normalized_query,
                            evidence_json = excluded.evidence_json,
                            evidence_text = excluded.evidence_text,
                            trust_score = excluded.trust_score,
                            bytes = excluded.bytes,
                            fetched_at = excluded.fetched_at,
                            expires_at = excluded.expires_at,
                            last_accessed = excluded.last_accessed
                        """,
                        (
                            qh,
                            norm,
                            raw_json,
                            evidence_text,
                            float(trust_score),
                            size_bytes,
                            now,
                            expires_at,
                            now,
                        ),
                    )
                    if self.fts5_enabled:
                        self._conn.execute(
                            "DELETE FROM web_evidence_fts WHERE query_hash = ?", (qh,)
                        )
                        self._conn.execute(
                            "INSERT INTO web_evidence_fts(query_hash, normalized_query, evidence_text) "
                            "VALUES (?, ?, ?)",
                            (qh, norm, evidence_text),
                        )
                    self._evict_disk_cache_locked(now)
                    self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

        if do_wal_truncate:
            self._checkpoint_wal_truncate()
            return ""

        # Populate Tier-0 RAMDisk hot cache after durable NVMe write (respects pressure cap)
        if self.ram_cache is not None:
            self.ram_cache.put(
                "web",
                qh,
                {
                    "query_hash": qh,
                    "normalized_query": norm,
                    "evidence": evidence_obj,
                    "trust_score": float(trust_score),
                    "fetched_at": now,
                    "expires_at": expires_at,
                    "stale": False,
                    "hits": 0,
                },
                ttl_s=ttl,
            )
        return qh

    def get_web_evidence_exact(
        self, query: str, allow_stale: bool = False
    ) -> Optional[Dict[str, Any]]:
        qh, _ = self.make_web_query_hash(query)
        now = time.time()

        # Tier-0 RAMDisk fast path
        if self.ram_cache is not None:
            ram_hit = self.ram_cache.get("web", qh)
            if ram_hit is not None:
                is_stale = float(ram_hit.get("expires_at", 0.0)) <= now
                if not is_stale or allow_stale:
                    ram_hit["stale"] = is_stale
                    ram_hit["hits"] = int(ram_hit.get("hits", 0)) + 1
                    return ram_hit

        with self._lock:
            row = self._conn.execute(
                """
                SELECT query_hash, normalized_query, evidence_json, trust_score,
                       fetched_at, expires_at, hits
                FROM web_evidence_cache
                WHERE query_hash = ?
                """,
                (qh,),
            ).fetchone()
            if row is None:
                return None
            expires_at = float(row["expires_at"])
            is_stale = expires_at <= now
            if is_stale and not allow_stale:
                return None
            self._conn.execute(
                "UPDATE web_evidence_cache SET hits = hits + 1, last_accessed = ? "
                "WHERE query_hash = ?",
                (now, qh),
            )
            self._conn.commit()
            result = {
                "query_hash": row["query_hash"],
                "normalized_query": row["normalized_query"],
                "evidence": json.loads(row["evidence_json"]),
                "trust_score": float(row["trust_score"]),
                "fetched_at": float(row["fetched_at"]),
                "expires_at": expires_at,
                "stale": is_stale,
                "hits": int(row["hits"]) + 1,
            }

        if not is_stale and self.ram_cache is not None:
            rem_ttl = max(1, int(expires_at - now))
            self.ram_cache.put("web", qh, result, ttl_s=rem_ttl)
        return result

    def search_web_evidence_fuzzy(
        self, query: str, top_k: int = 3, allow_stale: bool = True
    ) -> List[Dict[str, Any]]:
        now = time.time()
        q_tokens = tokenize_multilingual(query)
        if not q_tokens:
            return []

        with self._lock:
            candidate_rows: Dict[str, sqlite3.Row] = {}
            fts_scores: Dict[str, float] = {}

            if self.fts5_enabled:
                fts_q = _build_fts5_or_query(query)
                if fts_q:
                    try:
                        rows = self._conn.execute(
                            """
                            SELECT w.*, bm25(web_evidence_fts) AS fts_rank
                            FROM web_evidence_fts f
                            JOIN web_evidence_cache w ON w.query_hash = f.query_hash
                            WHERE web_evidence_fts MATCH ?
                            ORDER BY fts_rank ASC
                            LIMIT ?
                            """,
                            (fts_q, max(top_k * 4, 12)),
                        ).fetchall()
                        for r in rows:
                            if not allow_stale and float(r["expires_at"]) <= now:
                                continue
                            qh = r["query_hash"]
                            candidate_rows[qh] = r
                            fts_scores[qh] = max(0.1, -float(r["fts_rank"]) + 1.0)
                    except sqlite3.OperationalError:
                        pass

            if len(candidate_rows) < top_k:
                all_rows = self._conn.execute(
                    "SELECT * FROM web_evidence_cache ORDER BY last_accessed DESC LIMIT 200"
                ).fetchall()
                for r in all_rows:
                    if not allow_stale and float(r["expires_at"]) <= now:
                        continue
                    candidate_rows.setdefault(r["query_hash"], r)

            if not candidate_rows:
                return []

            docs_tokens: Dict[str, List[str]] = {}
            df: Counter = Counter()
            for qh, r in candidate_rows.items():
                toks = tokenize_multilingual(
                    f"{r['normalized_query']} {r['evidence_text']}"
                )
                docs_tokens[qh] = toks
                for t in set(toks):
                    df[t] += 1

            n_docs = max(1, len(docs_tokens))
            avg_len = sum(len(v) for v in docs_tokens.values()) / float(n_docs)
            idf_map = {
                t: math.log(1.0 + (n_docs - freq + 0.5) / (freq + 0.5))
                for t, freq in df.items()
            }

            scored: List[Tuple[float, sqlite3.Row]] = []
            for qh, r in candidate_rows.items():
                py_bm25 = _bm25_token_score(
                    q_tokens, docs_tokens[qh], avg_len, idf_map
                )
                fts_s = fts_scores.get(qh, 0.0)
                combined = py_bm25 + 0.5 * fts_s
                if combined <= 0.0:
                    continue
                trust = float(r["trust_score"])
                final_score = combined * (0.5 + 0.5 * max(0.0, min(1.0, trust)))
                scored.append((final_score, r))

            scored.sort(key=lambda x: x[0], reverse=True)
            results: List[Dict[str, Any]] = []
            for score, r in scored[:top_k]:
                qh = r["query_hash"]
                self._conn.execute(
                    "UPDATE web_evidence_cache SET hits = hits + 1, last_accessed = ? "
                    "WHERE query_hash = ?",
                    (now, qh),
                )
                results.append(
                    {
                        "query_hash": qh,
                        "normalized_query": r["normalized_query"],
                        "evidence": json.loads(r["evidence_json"]),
                        "trust_score": float(r["trust_score"]),
                        "fetched_at": float(r["fetched_at"]),
                        "expires_at": float(r["expires_at"]),
                        "stale": float(r["expires_at"]) <= now,
                        "score": round(score, 4),
                    }
                )
            if results:
                self._conn.commit()
            return results

    # ------------------------------------------------------------------
    # L3 Private NVMe Disk KB & Verified Experience Bank (ALWAYS durable!)
    # ------------------------------------------------------------------
    def upsert_experience(
        self,
        category: str,
        title: str,
        content: str,
        keywords: str = "",
        source: str = "admin_kb",
        confidence: float = 0.85,
        supersede_existing: bool = True,
    ) -> int:
        now = time.time()
        cat = (category or "general").strip()
        ttl = (title or "untitled").strip()
        cnt = (content or "").strip()
        kw = (keywords or "").strip()
        src = (source or "admin_kb").strip()
        raw_conf = float(confidence)
        if not math.isfinite(raw_conf):
            raise ValueError("confidence must be finite")
        conf = max(0.0, min(1.0, raw_conf))

        with self._lock:
            try:
                existing = self._conn.execute(
                    """
                    SELECT id, version FROM experience_bank
                    WHERE category = ? AND title = ? AND superseded_by IS NULL
                    ORDER BY id DESC LIMIT 1
                    """,
                    (cat, ttl),
                ).fetchone()

                if existing is not None and not supersede_existing:
                    exp_id = int(existing["id"])
                    self._conn.execute(
                        """
                        UPDATE experience_bank
                        SET content = ?, keywords = ?, source = ?, confidence = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (cnt, kw, src, conf, now, exp_id),
                    )
                    if self.fts5_enabled:
                        self._conn.execute(
                            "DELETE FROM experience_bank_fts WHERE exp_id = ?", (exp_id,)
                        )
                        self._conn.execute(
                            "INSERT INTO experience_bank_fts(exp_id, category, title, content, keywords) "
                            "VALUES (?, ?, ?, ?, ?)",
                            (exp_id, cat, ttl, cnt, kw),
                        )
                    self._bump_kb_version_locked()
                    self._conn.commit()
                    return exp_id

                next_version = (int(existing["version"]) + 1) if existing is not None else 1
                cur = self._conn.execute(
                    """
                    INSERT INTO experience_bank(
                        category, title, content, keywords, source,
                        confidence, version, superseded_by, created_at, updated_at, hit_count
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, 0)
                    """,
                    (cat, ttl, cnt, kw, src, conf, next_version, now, now),
                )
                new_id = int(cur.lastrowid)

                if existing is not None:
                    old_id = int(existing["id"])
                    self._conn.execute(
                        "UPDATE experience_bank SET superseded_by = ?, updated_at = ? WHERE id = ?",
                        (new_id, now, old_id),
                    )
                    if self.fts5_enabled:
                        self._conn.execute(
                            "DELETE FROM experience_bank_fts WHERE exp_id = ?", (old_id,)
                        )

                if self.fts5_enabled:
                    self._conn.execute(
                        "INSERT INTO experience_bank_fts(exp_id, category, title, content, keywords) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (new_id, cat, ttl, cnt, kw),
                    )

                self._bump_kb_version_locked()
                self._conn.commit()
                return new_id
            except Exception:
                self._conn.rollback()
                raise

    def supersede_experience(
        self,
        old_id: int,
        new_content: str,
        title: Optional[str] = None,
        keywords: Optional[str] = None,
        source: Optional[str] = None,
        confidence: Optional[float] = None,
    ) -> int:
        now = time.time()
        with self._lock:
            try:
                row = self._conn.execute(
                    "SELECT * FROM experience_bank WHERE id = ?", (int(old_id),)
                ).fetchone()
                if row is None:
                    raise KeyError(f"Experience id={old_id} not found")
                new_title = title if title is not None else str(row["title"])
                new_kw = keywords if keywords is not None else str(row["keywords"])
                new_src = source if source is not None else str(row["source"])
                new_conf = (
                    float(confidence) if confidence is not None else float(row["confidence"])
                )
                if not math.isfinite(new_conf):
                    raise ValueError("confidence must be finite")
                next_ver = int(row["version"]) + 1
                cur = self._conn.execute(
                    """
                    INSERT INTO experience_bank(
                        category, title, content, keywords, source,
                        confidence, version, superseded_by, created_at, updated_at, hit_count
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, 0)
                    """,
                    (
                        row["category"],
                        new_title,
                        new_content.strip(),
                        new_kw,
                        new_src,
                        max(0.0, min(1.0, new_conf)),
                        next_ver,
                        now,
                        now,
                    ),
                )
                new_id = int(cur.lastrowid)
                self._conn.execute(
                    "UPDATE experience_bank SET superseded_by = ?, updated_at = ? WHERE id = ?",
                    (new_id, now, int(old_id)),
                )
                if self.fts5_enabled:
                    self._conn.execute(
                        "DELETE FROM experience_bank_fts WHERE exp_id = ?", (int(old_id),)
                    )
                    self._conn.execute(
                        "INSERT INTO experience_bank_fts(exp_id, category, title, content, keywords) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (new_id, row["category"], new_title, new_content.strip(), new_kw),
                    )
                self._bump_kb_version_locked()
                self._conn.commit()
                return new_id
            except Exception:
                self._conn.rollback()
                raise

    def get_experience(self, exp_id: int) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM experience_bank WHERE id = ?", (int(exp_id),)
            ).fetchone()
            return dict(row) if row is not None else None

    def list_experiences(self, limit: int = 50) -> List[Dict[str, Any]]:
        lim = max(1, min(200, int(limit)))
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, category, title, content, keywords, source, confidence, created_at, updated_at "
                "FROM experience_bank WHERE superseded_by IS NULL "
                "ORDER BY updated_at DESC, id DESC LIMIT ?",
                (lim,),
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_experience(self, exp_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE experience_bank SET superseded_by = -1, updated_at = ? "
                "WHERE id = ? AND superseded_by IS NULL",
                (time.time(), int(exp_id)),
            )
            changed = cur.rowcount > 0
            if changed:
                if self.fts5_enabled:
                    self._conn.execute(
                        "DELETE FROM experience_bank_fts WHERE exp_id = ?",
                        (int(exp_id),),
                    )
                self._bump_kb_version_locked()
            self._conn.commit()
            return changed

    def search_experiences(
        self,
        query: str,
        top_k: int = 3,
        category: Optional[str] = None,
        min_confidence: float = 0.0,
        min_overlap: float = 0.0,
    ) -> List[Dict[str, Any]]:
        if top_k <= 0:
            return []
        q_tokens = tokenize_multilingual(query)
        if not q_tokens:
            return []

        with self._lock:
            candidates: Dict[int, sqlite3.Row] = {}
            fts_scores: Dict[int, float] = {}

            if self.fts5_enabled:
                fts_q = _build_fts5_or_query(query)
                if fts_q:
                    try:
                        sql = """
                            SELECT e.*, bm25(experience_bank_fts) AS fts_rank
                            FROM experience_bank_fts f
                            JOIN experience_bank e ON e.id = f.exp_id
                            WHERE experience_bank_fts MATCH ?
                              AND e.superseded_by IS NULL
                              AND e.confidence >= ?
                        """
                        params: List[Any] = [fts_q, float(min_confidence)]
                        if category:
                            sql += " AND e.category = ?"
                            params.append(category)
                        sql += " ORDER BY fts_rank ASC LIMIT ?"
                        params.append(max(top_k * 5, 20))
                        rows = self._conn.execute(sql, params).fetchall()
                        for r in rows:
                            eid = int(r["id"])
                            candidates[eid] = r
                            fts_scores[eid] = max(0.1, -float(r["fts_rank"]) + 1.0)
                    except sqlite3.OperationalError:
                        pass

            sql_fb = (
                "SELECT * FROM experience_bank "
                "WHERE superseded_by IS NULL AND confidence >= ?"
            )
            fb_params: List[Any] = [float(min_confidence)]
            if category:
                sql_fb += " AND category = ?"
                fb_params.append(category)
            sql_fb += " ORDER BY updated_at DESC LIMIT 500"
            for r in self._conn.execute(sql_fb, fb_params).fetchall():
                candidates.setdefault(int(r["id"]), r)

            if not candidates:
                return []

            docs_tokens: Dict[int, List[str]] = {}
            df: Counter = Counter()
            for eid, r in candidates.items():
                text = f"{r['title']} {r['keywords']} {r['content']} {r['category']}"
                toks = tokenize_multilingual(text)
                docs_tokens[eid] = toks
                for t in set(toks):
                    df[t] += 1

            n_docs = max(1, len(docs_tokens))
            avg_len = sum(len(v) for v in docs_tokens.values()) / float(n_docs)
            idf_map = {
                t: math.log(1.0 + (n_docs - freq + 0.5) / (freq + 0.5))
                for t, freq in df.items()
            }

            q_set = set(q_tokens)
            scored: List[Tuple[float, sqlite3.Row]] = []
            for eid, r in candidates.items():
                py_bm25 = _bm25_token_score(
                    q_tokens, docs_tokens[eid], avg_len, idf_map
                )
                overlap = len(q_set.intersection(docs_tokens[eid])) / float(
                    max(1, len(q_set))
                )
                if overlap < float(min_overlap):
                    continue
                fts_s = fts_scores.get(eid, 0.0)
                text_score = py_bm25 + 1.5 * overlap + 0.5 * fts_s
                if text_score <= 0.0:
                    continue
                conf = float(r["confidence"])
                src_w = _SOURCE_WEIGHTS.get(str(r["source"]), 1.0)
                final_score = text_score * (0.5 + 0.5 * conf) * src_w
                scored.append((final_score, r))

            scored.sort(key=lambda x: x[0], reverse=True)
            out: List[Dict[str, Any]] = []
            for score, r in scored[:top_k]:
                eid = int(r["id"])
                self._conn.execute(
                    "UPDATE experience_bank SET hit_count = hit_count + 1 WHERE id = ?",
                    (eid,),
                )
                item = dict(r)
                item["hit_count"] = int(item["hit_count"]) + 1
                item["score"] = round(score, 4)
                out.append(item)
            if out:
                self._conn.commit()
            return out

    # ------------------------------------------------------------------
    # RPO Preference Queue (Offline Nightly KL-Anchored RPO)
    # ------------------------------------------------------------------
    def enqueue_rpo_pair(
        self,
        prompt: str,
        chosen_content: str,
        rejected_content: str,
        chosen_reasoning: str = "",
        rejected_reasoning: str = "",
        domain: str = "general",
        effort: str = "high",
        verifier_tag: str = "user_feedback",
    ) -> int:
        now = time.time()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO rpo_preference_queue(
                    prompt, chosen_reasoning, chosen_content,
                    rejected_reasoning, rejected_content,
                    domain, effort, verifier_tag, consumed, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    prompt,
                    chosen_reasoning or "",
                    chosen_content,
                    rejected_reasoning or "",
                    rejected_content,
                    domain or "general",
                    effort or "high",
                    verifier_tag or "user_feedback",
                    now,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def get_unconsumed_rpo_pairs(
        self, limit: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        with self._lock:
            sql = "SELECT * FROM rpo_preference_queue WHERE consumed = 0 ORDER BY id ASC"
            params: Tuple[Any, ...] = ()
            if limit is not None:
                sql += " LIMIT ?"
                params = (int(limit),)
            return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    def mark_rpo_pairs_consumed(
        self, pair_ids: Sequence[int], generation: str
    ) -> int:
        if not pair_ids:
            return 0
        ids = [int(pid) for pid in pair_ids]
        total_updated = 0
        batch_size = 500
        with self._lock:
            try:
                for start in range(0, len(ids), batch_size):
                    chunk = ids[start : start + batch_size]
                    placeholders = ",".join("?" for _ in chunk)
                    cur = self._conn.execute(
                        f"UPDATE rpo_preference_queue SET consumed = 1, consumed_by_generation = ? "
                        f"WHERE id IN ({placeholders})",
                        [generation] + chunk,
                    )
                    total_updated += max(0, cur.rowcount)
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise
        return total_updated

    def count_rpo_pairs(self, consumed: Optional[int] = 0) -> int:
        with self._lock:
            if consumed is None:
                row = self._conn.execute(
                    "SELECT COUNT(*) AS c FROM rpo_preference_queue"
                ).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT COUNT(*) AS c FROM rpo_preference_queue WHERE consumed = ?",
                    (int(consumed),),
                ).fetchone()
            return int(row["c"])

    # ------------------------------------------------------------------
    # Contextual UCB1 Bandit Policy State
    # ------------------------------------------------------------------
    def get_bandit_arms(self, context_bucket: str) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM bandit_policy WHERE context_bucket = ?",
                (context_bucket,),
            ).fetchall()
            return {str(r["arm_id"]): dict(r) for r in rows}

    def get_all_bandit_stats(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM bandit_policy ORDER BY context_bucket ASC, reward_sum DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def update_bandit_arm(
        self,
        context_bucket: str,
        arm_id: str,
        reward: float,
        latency_ms: float = 0.0,
    ) -> Dict[str, Any]:
        rew_f = float(reward)
        lat_f = float(latency_ms)
        if not math.isfinite(rew_f) or not math.isfinite(lat_f):
            raise ValueError("reward and latency_ms must be finite")
        now = time.time()
        with self._lock:
            try:
                row = self._conn.execute(
                    "SELECT pulls, reward_sum, avg_latency_ms FROM bandit_policy "
                    "WHERE context_bucket = ? AND arm_id = ?",
                    (context_bucket, arm_id),
                ).fetchone()
                if row is None:
                    pulls = 1
                    reward_sum = rew_f
                    avg_lat = max(0.0, lat_f)
                else:
                    pulls = int(row["pulls"]) + 1
                    reward_sum = float(row["reward_sum"]) + rew_f
                    prev_avg = float(row["avg_latency_ms"])
                    avg_lat = prev_avg + (max(0.0, lat_f) - prev_avg) / float(pulls)
                self._conn.execute(
                    """
                    INSERT INTO bandit_policy(context_bucket, arm_id, pulls, reward_sum, avg_latency_ms, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(context_bucket, arm_id) DO UPDATE SET
                        pulls = excluded.pulls,
                        reward_sum = excluded.reward_sum,
                        avg_latency_ms = excluded.avg_latency_ms,
                        updated_at = excluded.updated_at
                    """,
                    (context_bucket, arm_id, pulls, reward_sum, avg_lat, now),
                )
                self._conn.commit()
                return {
                    "context_bucket": context_bucket,
                    "arm_id": arm_id,
                    "pulls": pulls,
                    "reward_sum": reward_sum,
                    "mean_reward": reward_sum / float(pulls),
                    "avg_latency_ms": avg_lat,
                }
            except Exception:
                self._conn.rollback()
                raise

    # ------------------------------------------------------------------
    # Compliance & Evolution Audit Log
    # ------------------------------------------------------------------
    def log_audit(self, event_type: str, details: Dict[str, Any]) -> int:
        now = time.time()
        payload = json.dumps(details or {}, ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            try:
                cur = self._conn.execute(
                    "INSERT INTO audit_log(event_type, details_json, created_at) VALUES (?, ?, ?)",
                    (event_type, payload, now),
                )
                self._audit_inserts_since_prune += 1
                if self._audit_inserts_since_prune >= _AUDIT_PRUNE_INTERVAL:
                    self._audit_inserts_since_prune = 0
                    self._conn.execute(
                        "DELETE FROM audit_log WHERE id NOT IN ("
                        "SELECT id FROM audit_log ORDER BY id DESC LIMIT ?"
                        ")",
                        (_MAX_AUDIT_LOG_ROWS,),
                    )
                self._conn.commit()
                return int(cur.lastrowid)
            except Exception:
                self._conn.rollback()
                raise

    def get_audit_logs(
        self, event_type: Optional[str] = None, limit: int = 100
    ) -> List[Dict[str, Any]]:
        with self._lock:
            if event_type:
                rows = self._conn.execute(
                    "SELECT * FROM audit_log WHERE event_type = ? ORDER BY id DESC LIMIT ?",
                    (event_type, int(limit)),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                try:
                    d["details"] = json.loads(d.pop("details_json"))
                except json.JSONDecodeError:
                    d["details"] = {}
                out.append(d)
            return out

    # ------------------------------------------------------------------
    # Telemetry Summary
    # ------------------------------------------------------------------
    def get_storage_stats(self) -> Dict[str, Any]:
        # Evaluate host probes OUTSIDE self._lock so sysctl/vm_stat never block DB queries
        watermarks = self.check_resource_watermarks()
        with self._lock:
            rc = self._conn.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(bytes), 0) AS b, COALESCE(SUM(hits), 0) AS h "
                "FROM response_cache"
            ).fetchone()
            wc = self._conn.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(bytes), 0) AS b, COALESCE(SUM(hits), 0) AS h "
                "FROM web_evidence_cache"
            ).fetchone()
            exp_active = self._conn.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(hit_count), 0) AS h "
                "FROM experience_bank WHERE superseded_by IS NULL"
            ).fetchone()
            exp_superseded = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM experience_bank WHERE superseded_by IS NOT NULL"
            ).fetchone()
            rpo_pending = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM rpo_preference_queue WHERE consumed = 0"
            ).fetchone()
            rpo_total = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM rpo_preference_queue"
            ).fetchone()
            aud = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM audit_log"
            ).fetchone()
            return {
                "db_path": str(self.db_path),
                "fts5_enabled": self.fts5_enabled,
                "kb_version": self.get_kb_version(),
                "active_lora_generation": self.get_meta(
                    "active_lora_generation", "gen-0-base"
                ),
                "active_lora_path": self.get_meta("active_lora_path", ""),
                "response_cache_entries": int(rc["cnt"]),
                "response_cache_bytes": int(rc["b"]),
                "response_cache_hits": int(rc["h"]),
                "web_cache_entries": int(wc["cnt"]),
                "web_cache_bytes": int(wc["b"]),
                "web_cache_hits": int(wc["h"]),
                "total_disk_cache_bytes": int(rc["b"]) + int(wc["b"]),
                "max_disk_cache_bytes": self.max_disk_cache_bytes,
                "active_experiences": int(exp_active["cnt"]),
                "superseded_experiences": int(exp_superseded["cnt"]),
                "experience_hits": int(exp_active["h"]),
                "rpo_pending_pairs": int(rpo_pending["cnt"]),
                "rpo_total_pairs": int(rpo_total["cnt"]),
                "audit_log_entries": int(aud["cnt"]),
                "ram_cache": self.ram_cache.get_stats() if self.ram_cache is not None else None,
                "watermarks": watermarks,
            }

    # ------------------------------------------------------------------
    # Dynamic Host SSD & RAM Auto-Reservation Guard (Never Fill / Never OOM)
    # ------------------------------------------------------------------
    def _checkpoint_wal_truncate(self) -> None:
        with self._lock:
            try:
                self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            except sqlite3.Error:
                pass

    def _probe_disk_headroom(self) -> Tuple[float, float]:
        """Return (free_pct, free_gb) with 5s TTL outside DB lock."""
        if self._disk_usage_probe is not None:
            v = self._disk_usage_probe()
            if isinstance(v, tuple):
                return float(v[0]), float(v[1])
            return float(v), float(v) * 0.5
        now_m = time.monotonic()
        if (now_m - self._probe_disk_ts) < 5.0 and self._probe_disk_ts > 0.0:
            return self._probe_cache_disk
        with self._probe_lock:
            now_m = time.monotonic()
            if (now_m - self._probe_disk_ts) < 5.0 and self._probe_disk_ts > 0.0:
                return self._probe_cache_disk
            try:
                u = shutil.disk_usage(str(self.db_path.parent))
                self._probe_cache_disk = (
                    round(100.0 * float(u.free) / max(1.0, float(u.total)), 2),
                    round(float(u.free) / 1e9, 2),
                )
            except Exception:
                self._probe_cache_disk = (100.0, 1000.0)
            self._probe_disk_ts = now_m
            return self._probe_cache_disk

    def _probe_ram_free_pct(self) -> float:
        """Return host RAM free % with 5s TTL, executing sysctl/vm_stat strictly outside self._lock."""
        if self._ram_usage_probe is not None:
            return float(self._ram_usage_probe())
        now_m = time.monotonic()
        if (now_m - self._probe_ram_ts) < 5.0 and self._probe_ram_ts > 0.0:
            return self._probe_cache_ram
        with self._probe_lock:
            now_m = time.monotonic()
            if (now_m - self._probe_ram_ts) < 5.0 and self._probe_ram_ts > 0.0:
                return self._probe_cache_ram
            result = 100.0
            if os.path.exists("/proc/meminfo"):
                try:
                    info: Dict[str, float] = {}
                    with open("/proc/meminfo", "r", encoding="utf-8") as f:
                        for ln in f:
                            parts = ln.split()
                            if len(parts) >= 2 and parts[0].rstrip(":") in ("MemTotal", "MemAvailable"):
                                info[parts[0].rstrip(":")] = float(parts[1])
                    if info.get("MemTotal", 0.0) > 0:
                        result = round(100.0 * info.get("MemAvailable", 0.0) / info["MemTotal"], 2)
                        self._probe_cache_ram = result
                        self._probe_ram_ts = now_m
                        return result
                except Exception:
                    pass
            elif sys.platform == "win32":
                try:
                    import ctypes

                    class _MemoryStatusEx(ctypes.Structure):
                        _fields_ = [
                            ("dwLength", ctypes.c_ulong),
                            ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                        ]

                    stat = _MemoryStatusEx()
                    stat.dwLength = ctypes.sizeof(_MemoryStatusEx)
                    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)) and stat.ullTotalPhys > 0:
                        result = round(100.0 * float(stat.ullAvailPhys) / float(stat.ullTotalPhys), 2)
                except Exception:
                    pass
            elif sys.platform == "darwin":
                try:
                    tot = int(
                        subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=2.0).strip()
                    )
                    vm = subprocess.check_output(["vm_stat"], text=True, timeout=2.0)
                    ps_m = re.search(r"page size of (\d+) bytes", vm)
                    page_sz = int(ps_m.group(1)) if ps_m else 4096
                    avail_pages = 0
                    for label in ("Pages free", "Pages inactive", "Pages speculative", "Pages purgeable"):
                        m = re.search(rf"{label}:\s+(\d+)", vm)
                        if m:
                            avail_pages += int(m.group(1))
                    if tot > 0 and avail_pages > 0:
                        result = round(100.0 * float(avail_pages * page_sz) / float(tot), 2)
                except Exception:
                    pass
            self._probe_cache_ram = result
            self._probe_ram_ts = now_m
            return result

    def check_resource_watermarks(self) -> Dict[str, Any]:
        """Evaluate host SSD & RAM headroom; auto-freeze growth or shrink caches under pressure."""
        disk_free_pct, disk_free_gb = self._probe_disk_headroom()
        ram_free_pct = self._probe_ram_free_pct()

        with self._lock:
            was_ram_high = self.ram_pressure_active
            self.disk_growth_frozen = (
                (disk_free_pct < self.min_free_disk_pct and disk_free_gb < self.min_free_disk_gb)
                or (disk_free_gb < min(2.0, self.min_free_disk_gb))
            )
            self.ram_pressure_active = ram_free_pct < self.min_free_ram_pct

            # Dynamically shrink SQLite RAM page cache under memory pressure (64 MB -> 8 MB)
            if self.ram_pressure_active and not was_ram_high:
                try:
                    self._conn.execute("PRAGMA cache_size=-8000;")
                    self._conn.execute("PRAGMA shrink_memory;")
                except sqlite3.OperationalError:
                    pass
            elif (not self.ram_pressure_active) and was_ram_high:
                try:
                    self._conn.execute("PRAGMA cache_size=-64000;")
                except sqlite3.OperationalError:
                    pass
            ram_now_high = self.ram_pressure_active
            disk_frozen = self.disk_growth_frozen

        # Automatically shrink Tier-0 RAMDisk hot cache under RAM pressure, restore when healthy
        if ram_now_high and self.ram_cache is not None:
            ram_stats = self.ram_cache.get_stats()
            if (not was_ram_high) or (
                ram_stats["current_bytes"] > int(self.ram_cache.max_bytes * 0.25)
            ):
                self.ram_cache.shrink_under_pressure(target_ratio=0.25)
        elif (not ram_now_high) and was_ram_high and self.ram_cache is not None:
            self.ram_cache.restore_normal_cap()

        return {
            "disk_free_pct": disk_free_pct,
            "disk_free_gb": disk_free_gb,
            "min_free_disk_pct": self.min_free_disk_pct,
            "min_free_disk_gb": self.min_free_disk_gb,
            "disk_growth_frozen": disk_frozen,
            "ram_free_pct": ram_free_pct,
            "min_free_ram_pct": self.min_free_ram_pct,
            "ram_pressure_active": ram_now_high,
        }

    def _emergency_evict_locked(self, now: float, target_ratio: float = 0.75) -> int:
        """Aggressively reclaim response/web caches & oldest audit logs while protecting experience_bank."""
        evicted = 0
        cur = self._conn.execute("DELETE FROM response_cache WHERE expires_at <= ?", (now,))
        evicted += max(0, cur.rowcount)
        target_bytes = int(self.max_disk_cache_bytes * max(0.1, min(0.95, target_ratio)))
        resp_bytes = int(self._conn.execute("SELECT COALESCE(SUM(bytes), 0) AS s FROM response_cache").fetchone()["s"])
        web_bytes = int(self._conn.execute("SELECT COALESCE(SUM(bytes), 0) AS s FROM web_evidence_cache").fetchone()["s"])
        total = resp_bytes + web_bytes
        if total > target_bytes:
            for r in self._conn.execute("SELECT cache_key, bytes FROM response_cache ORDER BY last_accessed ASC").fetchall():
                if total <= target_bytes:
                    break
                self._conn.execute("DELETE FROM response_cache WHERE cache_key = ?", (r["cache_key"],))
                total -= int(r["bytes"])
                evicted += 1
        if total > target_bytes:
            for r in self._conn.execute("SELECT query_hash, bytes FROM web_evidence_cache ORDER BY last_accessed ASC").fetchall():
                if total <= target_bytes:
                    break
                self._conn.execute("DELETE FROM web_evidence_cache WHERE query_hash = ?", (r["query_hash"],))
                if self.fts5_enabled:
                    self._conn.execute("DELETE FROM web_evidence_fts WHERE query_hash = ?", (r["query_hash"],))
                total -= int(r["bytes"])
                evicted += 1
        self._conn.execute(
            "DELETE FROM audit_log WHERE id NOT IN (SELECT id FROM audit_log ORDER BY id DESC LIMIT 2000)"
        )
        return evicted

    # ------------------------------------------------------------------
    # Portable Decoupled Knowledge Capsule (Zero-Amnesia Redeploy & Upgrade)
    # ------------------------------------------------------------------
    @staticmethod
    def _stream_file_sha256_and_size(path: Path) -> Tuple[str, int]:
        hasher = hashlib.sha256()
        total = 0
        with path.open("rb") as fh:
            while True:
                chunk = fh.read(1024 * 1024)
                if not chunk:
                    break
                hasher.update(chunk)
                total += len(chunk)
        return hasher.hexdigest(), total

    @staticmethod
    def _read_tar_member_bounded(
        tf: tarfile.TarFile,
        member: tarfile.TarInfo,
        max_bytes: int,
        dest_path: Optional[Path] = None,
    ) -> Tuple[bytes, str, int]:
        fh = tf.extractfile(member)
        if fh is None:
            raise ValueError(f"Unreadable capsule member: {member.name}")
        hasher = hashlib.sha256()
        total = 0
        buf: List[bytes] = []
        out_fh = dest_path.open("wb") if dest_path is not None else None
        try:
            while True:
                chunk = fh.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError(
                        f"Capsule member '{member.name}' exceeds {max_bytes} byte limit"
                    )
                hasher.update(chunk)
                if out_fh is not None:
                    out_fh.write(chunk)
                else:
                    buf.append(chunk)
        finally:
            if out_fh is not None:
                out_fh.close()
            fh.close()
        return (b"".join(buf) if out_fh is None else b""), hasher.hexdigest(), total

    def export_capsule(
        self,
        capsule_path: Union[str, Path],
        base_model_fingerprint: str = "",
    ) -> Dict[str, Any]:
        """Export a consistent, SHA256-verified portable .tar.gz Knowledge Capsule live under WAL."""
        target = Path(capsule_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_tar = target.with_suffix(target.suffix + ".tmp")
        with tempfile.TemporaryDirectory(prefix="modelbank_capsule_exp_") as td:
            snap_db = Path(td) / "modelbank_store.sqlite3"
            with self._lock:
                dst_conn = sqlite3.connect(str(snap_db))
                try:
                    self._conn.backup(dst_conn)
                finally:
                    dst_conn.close()
                stats_kb_ver = self.get_kb_version()
                active_gen = self.get_meta("active_lora_generation", "gen-0-base")
                base_fp = base_model_fingerprint or self.get_meta("base_model_fingerprint", "")
                exp_active = int(
                    self._conn.execute(
                        "SELECT COUNT(*) AS cnt FROM experience_bank WHERE superseded_by IS NULL"
                    ).fetchone()["cnt"]
                )
                web_entries = int(
                    self._conn.execute(
                        "SELECT COUNT(*) AS cnt FROM web_evidence_cache"
                    ).fetchone()["cnt"]
                )
                rpo_pending = int(
                    self._conn.execute(
                        "SELECT COUNT(*) AS cnt FROM rpo_preference_queue WHERE consumed = 0"
                    ).fetchone()["cnt"]
                )

            db_sha, db_size = self._stream_file_sha256_and_size(snap_db)
            manifest = {
                "format": "modelbank_knowledge_capsule_v1",
                "exported_at": time.time(),
                "base_model_fingerprint": base_fp,
                "kb_version": stats_kb_ver,
                "active_lora_generation": active_gen,
                "active_experiences": exp_active,
                "web_cache_entries": web_entries,
                "rpo_pending_pairs": rpo_pending,
                "db_sha256": db_sha,
                "db_bytes": db_size,
            }
            man_path = Path(td) / "manifest.json"
            man_path.write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            try:
                with tarfile.open(str(tmp_tar), "w:gz") as tf:
                    tf.add(str(man_path), arcname="manifest.json")
                    tf.add(str(snap_db), arcname="modelbank_store.sqlite3")
                try:
                    os.chmod(str(tmp_tar), 0o600)
                except OSError:
                    pass
                os.replace(str(tmp_tar), str(target))
            except Exception:
                try:
                    if tmp_tar.exists():
                        tmp_tar.unlink()
                except OSError:
                    pass
                raise

            self.log_audit(
                "capsule_exported",
                {
                    "capsule_path": str(target),
                    "db_sha256": db_sha,
                    "kb_version": stats_kb_ver,
                },
            )
            return manifest

    def import_capsule(
        self,
        capsule_path: Union[str, Path],
        new_base_model_fingerprint: str = "",
        expected_sha256: str = "",
        trust_lora_path: bool = False,
        max_db_bytes: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Safely validate & restore/migrate a Knowledge Capsule with strict tar/SQLite integrity checks."""
        src = Path(capsule_path)
        if not src.exists():
            raise FileNotFoundError(f"Capsule not found: {src}")
        db_cap = int(max_db_bytes) if max_db_bytes is not None else self.max_capsule_db_bytes
        if db_cap < 1024:
            raise ValueError("max_db_bytes must be >= 1024")

        with tempfile.TemporaryDirectory(prefix="modelbank_capsule_imp_") as td:
            snap_db = Path(td) / "modelbank_store.sqlite3"
            with tarfile.open(str(src), "r:gz") as tf:
                members = tf.getmembers()
                seen_names = set()
                member_map: Dict[str, tarfile.TarInfo] = {}
                for m in members:
                    name = m.name
                    if name in seen_names:
                        raise ValueError(f"Duplicate capsule archive member: {name!r}")
                    seen_names.add(name)
                    if not m.isfile():
                        raise ValueError(f"Unsafe non-regular member in capsule: {name!r}")
                    if "/" in name or "\\" in name or ".." in name or os.path.isabs(name):
                        raise ValueError(f"Unsafe member path in capsule: {name!r}")
                    if name not in ("manifest.json", "modelbank_store.sqlite3", "evolve_store.sqlite3"):
                        raise ValueError(f"Unexpected member in capsule: {name!r}")
                    member_map[name] = m

                db_member_name = (
                    "modelbank_store.sqlite3"
                    if "modelbank_store.sqlite3" in member_map
                    else ("evolve_store.sqlite3" if "evolve_store.sqlite3" in member_map else "")
                )
                if "manifest.json" not in member_map or not db_member_name:
                    raise ValueError("Invalid capsule archive: missing manifest or db")

                man_bytes, _, _ = self._read_tar_member_bounded(
                    tf, member_map["manifest.json"], _MAX_CAPSULE_MANIFEST_BYTES
                )
                _, got_sha, got_size = self._read_tar_member_bounded(
                    tf, member_map[db_member_name], db_cap, dest_path=snap_db
                )

            manifest = json.loads(man_bytes.decode("utf-8"))
            if not isinstance(manifest, dict):
                raise ValueError("Capsule manifest must be a JSON object")
            man_sha = str(manifest.get("db_sha256") or "").strip().lower()
            if not man_sha or not hmac.compare_digest(got_sha.lower(), man_sha):
                raise ValueError(
                    f"Capsule SHA256 mismatch: expected {man_sha}, got {got_sha}"
                )
            if expected_sha256 and not hmac.compare_digest(
                got_sha.lower(), expected_sha256.strip().lower()
            ):
                raise ValueError(
                    f"Capsule expected_sha256 mismatch: expected {expected_sha256}, got {got_sha}"
                )
            if "db_bytes" in manifest and int(manifest["db_bytes"]) != got_size:
                raise ValueError(
                    f"Capsule db_bytes mismatch: expected {manifest['db_bytes']}, got {got_size}"
                )

            # Validate candidate SQLite DB strictly BEFORE modifying live DB
            val_conn = sqlite3.connect(str(snap_db))
            try:
                integ_rows = val_conn.execute("PRAGMA integrity_check;").fetchall()
                if len(integ_rows) != 1 or str(integ_rows[0][0]).lower() != "ok":
                    raise ValueError(f"Capsule SQLite integrity_check failed: {integ_rows[:3]}")
                tables = {
                    str(r[0])
                    for r in val_conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
                missing = _REQUIRED_CAPSULE_TABLES - tables
                if missing:
                    raise ValueError(f"Capsule DB missing required tables: {sorted(missing)}")
                unsafe_objs = val_conn.execute(
                    "SELECT type, name FROM sqlite_master WHERE type IN ('trigger', 'view')"
                ).fetchall()
                if unsafe_objs:
                    raise ValueError(
                        f"Capsule DB contains unexpected triggers/views: {[tuple(r) for r in unsafe_objs]}"
                    )
            finally:
                val_conn.close()

            backup_db = Path(td) / "live_backup.sqlite3"
            with self._lock:
                # 1. Backup current live DB first; abort without modifying live DB if backup fails
                bkp_conn = sqlite3.connect(str(backup_db))
                try:
                    self._conn.backup(bkp_conn)
                finally:
                    bkp_conn.close()

                # 2. Restore validated capsule DB atomically; rollback from backup on any failure
                src_conn = sqlite3.connect(str(snap_db))
                try:
                    src_conn.backup(self._conn)
                except Exception:
                    rb_conn = sqlite3.connect(str(backup_db))
                    try:
                        rb_conn.backup(self._conn)
                    finally:
                        rb_conn.close()
                    raise
                finally:
                    src_conn.close()

                self._configure_pragmas()
                self._init_schema(force_disable_fts5=not self.fts5_enabled)
                if self.fts5_enabled:
                    exp_fts_cnt = int(
                        self._conn.execute("SELECT COUNT(*) AS c FROM experience_bank_fts").fetchone()["c"]
                    )
                    exp_act_cnt = int(
                        self._conn.execute(
                            "SELECT COUNT(*) AS c FROM experience_bank WHERE superseded_by IS NULL"
                        ).fetchone()["c"]
                    )
                    if exp_fts_cnt == 0 and exp_act_cnt > 0:
                        for r in self._conn.execute(
                            "SELECT id, category, title, content, keywords FROM experience_bank WHERE superseded_by IS NULL"
                        ).fetchall():
                            self._conn.execute(
                                "INSERT INTO experience_bank_fts(exp_id, category, title, content, keywords) "
                                "VALUES (?, ?, ?, ?, ?)",
                                (int(r["id"]), r["category"], r["title"], r["content"], r["keywords"]),
                            )
                    web_fts_cnt = int(
                        self._conn.execute("SELECT COUNT(*) AS c FROM web_evidence_fts").fetchone()["c"]
                    )
                    web_act_cnt = int(
                        self._conn.execute("SELECT COUNT(*) AS c FROM web_evidence_cache").fetchone()["c"]
                    )
                    if web_fts_cnt == 0 and web_act_cnt > 0:
                        for r in self._conn.execute(
                            "SELECT query_hash, normalized_query, evidence_text FROM web_evidence_cache"
                        ).fetchall():
                            self._conn.execute(
                                "INSERT INTO web_evidence_fts(query_hash, normalized_query, evidence_text) "
                                "VALUES (?, ?, ?)",
                                (r["query_hash"], r["normalized_query"], r["evidence_text"]),
                            )
                    self._conn.commit()
                if self.ram_cache is not None:
                    self.ram_cache.clear()
                old_fp = str(manifest.get("base_model_fingerprint") or "")
                base_changed = bool(
                    new_base_model_fingerprint
                    and old_fp
                    and new_base_model_fingerprint != old_fp
                )
                if new_base_model_fingerprint:
                    self.set_meta("base_model_fingerprint", new_base_model_fingerprint)
                # Always clear untrusted filesystem LoRA path from imported capsule unless explicitly trusted
                if not trust_lora_path or base_changed:
                    self.set_meta("active_lora_path", "")
                if base_changed:
                    # Never load mismatched LoRA weights onto an upgraded base model; keep 100% of knowledge & RPO queue!
                    self.set_meta("active_lora_generation", "gen-0-base-upgraded")
                    self.set_meta("lora_needs_retrain", "true")
                self.log_audit(
                    "capsule_imported",
                    {
                        "capsule_path": str(src),
                        "old_base_fingerprint": old_fp,
                        "new_base_fingerprint": new_base_model_fingerprint,
                        "base_model_changed": base_changed,
                        "restored_kb_version": self.get_kb_version(),
                        "trust_lora_path": bool(trust_lora_path and not base_changed),
                    },
                )
            return {
                "restored": True,
                "db_sha256": got_sha,
                "base_model_changed": base_changed,
                "lora_needs_retrain": base_changed,
                "stats": self.get_storage_stats(),
            }
