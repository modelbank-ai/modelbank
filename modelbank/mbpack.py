"""ModelBank `.mbpack` v1.0 — Open, Portable, Temporal, Cluster-Sharded Knowledge & Skill Cartridge Engine.

Zero-dependency (pure Python 3.9+ stdlib; optional NumPy / ONNX Runtime acceleration).

Security & Reliability Invariants (Dual-Audited):
  1. Portable 1-byte codec tag per chunk (`0x00=raw`, `0x01=zlib`, `0x02=zstd`; default `zlib`)
     with a hard 1 MiB decompressed zip-bomb cap enforced via streaming bounded decompression.
  2. SQLite finalization runs `VACUUM`, `PRAGMA wal_checkpoint(TRUNCATE)`, and
     `PRAGMA journal_mode=DELETE` so zero `-wal`/`-shm` sidecars break SHA-256 or read-only mounts.
  3. Mounted packs verify `manifest.json <= 1 MiB`, reject symlinks (`O_NOFOLLOW`) / `..` / UNC paths,
     and verify every hash in `sha256_tree` BEFORE opening SQLite, `vectors.sq8`, or adapters.
  4. Mounted SQLite opens strictly via `uri=True` (`?mode=ro&immutable=1`) with
     `PRAGMA trusted_schema=OFF` and audits `sqlite_master` rejecting triggers and non-FTS5 virtual tables.
  5. `SIGBUS`-safe atomic compaction never mutates a mounted pack in place: writes a sibling `.tmp`
     pack, verifies `PRAGMA integrity_check`, recomputes `sha256_tree`, `fsync()`s, swaps atomically,
     and swaps refcounted reader handles cleanly.
  6. `vectors.sq8` (`MBSQ` v1) enforces a 32-byte header with `encoder_id_hash` and exact file-size
     contract `32 + count * (dim + 4)`.
  7. Temporal compaction enforces version-guarded SimHash deduplication (never merges differing
     version/numeric tokens) and trust-monotonic superseding (`new.trust >= old.trust - 0.08` or
     >=2 corroborating domains, else stored as `disputed_variant`).
  8. Multilingual FTS5 uses CJK unigram + bigram tokenization (`tokenize_multilingual`) and re-checks
     `webguard_clean`, `webguard_score`, and `valid_until > now` at query time.
  9. Cluster sharding uses deterministic `blake2s(canonical_key) % shard_count` with per-shard circuit
     breakers and partial-hit Reciprocal Rank Fusion (RRF).
"""

from __future__ import annotations

import hashlib
import hmac
import html
import json
import logging
import math
import mmap
import os
import re
import secrets
import shutil
import sqlite3
import struct
import threading
import time
import urllib.parse
import zlib
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple, Union

try:
    import fcntl as _fcntl  # type: ignore
except Exception:  # pragma: no cover
    _fcntl = None

from .storage import _bm25_token_score, _build_fts5_or_query, normalize_text, tokenize_multilingual

logger = logging.getLogger("modelbank.mbpack")

try:
    import numpy as _np  # type: ignore
except Exception:  # pragma: no cover
    _np = None

try:
    import zstandard as _zstd  # type: ignore
except Exception:  # pragma: no cover
    _zstd = None


# ----------------------------------------------------------------------
# Format Constants & Temporal Taxonomy
# ----------------------------------------------------------------------
MBPACK_SPEC_VERSION = "1.0"
MAX_MANIFEST_BYTES = 1 * 1024 * 1024          # 1 MiB
MAX_CHUNK_DECOMPRESSED_BYTES = 1 * 1024 * 1024  # 1 MiB zip-bomb hard cap
MAX_PURE_PYTHON_VECTORS_WARN = 50_000
TRUST_SUPERSEDE_TOLERANCE = 0.08

CODEC_RAW = 0x00
CODEC_ZLIB = 0x01
CODEC_ZSTD = 0x02

CODEC_NAME_TO_TAG: Dict[str, int] = {
    "raw": CODEC_RAW,
    "zlib": CODEC_ZLIB,
    "zstd": CODEC_ZSTD,
}

# Fixed 32-byte little-endian header: magic(4s) version(H) scale_mode(H) dim(I) count(I) encoder_id_hash(16s)
MBSQ_MAGIC = b"MBSQ"
MBSQ_VERSION = 1
MBSQ_SCALE_PER_VEC_FP32 = 1
MBSQ_HEADER_STRUCT = struct.Struct("<4sHHII16s")
MBSQ_HEADER_SIZE = MBSQ_HEADER_STRUCT.size  # 32 bytes

# Fixed 16-byte Bloom header (`route.bloom`): magic(4s) version(H) k_hashes(H) n_bits(I) reserved(4x)
MBBF_MAGIC = b"MBBF"
MBBF_VERSION = 1
MBBF_DEFAULT_BITS = 65536  # 8 KiB bitset per pack -> 100 packs = 800 KiB RAM!
MBBF_DEFAULT_K = 3
MBBF_HEADER_STRUCT = struct.Struct("<4sHHI4x")
MBBF_HEADER_SIZE = MBBF_HEADER_STRUCT.size  # 16 bytes

# Fixed 32-byte 1-bit binary vector header (`vectors.bq1`, 32x smaller than FP32!)
MBBQ_MAGIC = b"MBBQ"
MBBQ_VERSION = 1
MBBQ_HEADER_STRUCT = struct.Struct("<4sHHII16s")
MBBQ_HEADER_SIZE = MBBQ_HEADER_STRUCT.size  # 32 bytes

SHARDING_SCHEME = "blake2s_canonical_key_mod_n"

TTL_PROFILES: Dict[str, Dict[str, float]] = {
    "volatile_5m": {"ttl_s": 300.0, "half_life_h": 0.08},
    "breaking_6h": {"ttl_s": 21600.0, "half_life_h": 6.0},
    "daily_24h": {"ttl_s": 86400.0, "half_life_h": 24.0},
    "monthly_30d": {"ttl_s": 2592000.0, "half_life_h": 360.0},
    "evergreen_1y": {"ttl_s": 31536000.0, "half_life_h": 4380.0},
    "immutable_perm": {"ttl_s": 0.0, "half_life_h": 0.0},
}
VALID_TTL_CLASSES = tuple(TTL_PROFILES.keys())
EPHEMERAL_TTL_CLASSES = frozenset({"volatile_5m", "breaking_6h", "daily_24h"})

VALID_DOMAINS = (
    "general",
    "ai_ml",
    "code_swe",
    "math_science",
    "finance_news",
    "docs_specs",
    "security",
    "multilingual",
)
VALID_PACK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")

_VERSION_TOKEN_RE = re.compile(
    r"(?:"
    r"\bv?\d+\.\d+(?:\.\d+)*(?:-[a-z0-9.]+)?\b|"
    r"\b(?:rfc|cve|pep|iso|ieee|cuda|cudnn|rocm|python|py|cuda|torch|jax|vllm|qwen|llama|deepseek|gpt|claude)[\s_-]*\d+(?:[.-]\d+)*\b|"
    r"\b(?:19|20)\d{2}\b|"
    r"\b\d+(?:\.\d+)?\s*(?:gb|tb|mb|kb|gib|mib|ghz|mhz|nm|b|m|k)\b|"
    r"\b(?:rtx|gtx|rx|a|h|b|l|v)\d{2,4}[a-z]?\b"
    r")",
    re.IGNORECASE,
)

_VOLATILE_CUE_RE = re.compile(
    r"\b(?:stock\s+price|share\s+price|ticker|exchange\s+rate|weather\s+now|live\s+score|"
    r"current\s+price|btc\s+price|eth\s+price|outage\s+status)\b|"
    r"实时股价|当前股价|今日天气|汇率|实时比分|最新价格",
    re.IGNORECASE,
)
_BREAKING_CUE_RE = re.compile(
    r"\b(?:breaking|just\s+announced|cve-\d{4}-\d+|zero-day|security\s+advisory|outage|"
    r"released\s+today|earnings\s+today)\b|"
    r"突发|刚刚发布|安全公告|漏洞预警|今日发布",
    re.IGNORECASE,
)
_DAILY_CUE_RE = re.compile(
    r"\b(?:trending|daily|this\s+week|leaderboard|news|headline)\b|热榜|今日|本周|排行榜|快讯",
    re.IGNORECASE,
)
_MONTHLY_CUE_RE = re.compile(
    r"\b(?:changelog|release\s+notes|benchmark|v\d+\.\d+|version\s+\d|roadmap|pricing)\b|"
    r"更新日志|版本说明|跑分|基准测试|路线图|价格表",
    re.IGNORECASE,
)
_IMMUTABLE_CUE_RE = re.compile(
    r"\b(?:theorem|lemma|proof|axiom|euler|pythagorean|definition\s+of|big-o\s+complexity|"
    r"rfc\s+\d+|ascii\s+table|periodic\s+table)\b|"
    r"定理|引理|公理|证明|定义|时间复杂度",
    re.IGNORECASE,
)

_DOMAIN_CUES: Tuple[Tuple[str, re.Pattern], ...] = (
    ("security", re.compile(r"\b(?:cve-|xss|csrf|ssrf|prompt\s+injection|jailbreak|owasp|sandbox|tls|cryptograph)\b|漏洞|注入|安全审计|加密", re.I)),
    ("ai_ml", re.compile(r"\b(?:llm|moe|transformer|lora|gguf|fp8|bf16|vllm|tpu|jax|pytorch|qwen|deepseek|rlvr|grpo|embedding|rag|onnx)\b|大模型|微调|量化|推理引擎|模型", re.I)),
    ("code_swe", re.compile(r"\b(?:python|rust|golang|typescript|sqlite|docker|kubernetes|git|pytest|compiler|kernel|api|sdk|asyncio)\b|代码|编程|数据库|接口|调试|单元测试", re.I)),
    ("math_science", re.compile(r"\b(?:theorem|integral|matrix|eigenvalue|quantum|thermodynamic|chemistry|biology|physics|aime|gpqa|algebra)\b|数学|物理|化学|矩阵|微积分|定理", re.I)),
    ("finance_news", re.compile(r"\b(?:stock|nasdaq|nyse|earnings|revenue|gdp|inflation|fed|market\s+cap|crypto|bitcoin)\b|股价|财报|营收|央行|宏观|市值", re.I)),
    ("docs_specs", re.compile(r"\b(?:rfc\s+\d+|specification|standard|protocol|schema|manifest|manual|reference)\b|规范|标准|协议|手册|文档", re.I)),
)


# ----------------------------------------------------------------------
# Portable Codec, Version Tokens, SimHash & Sharding Helpers
# ----------------------------------------------------------------------
def encode_chunk_blob(text: str, codec: str = "zlib") -> bytes:
    """Encode UTF-8 chunk body with 1-byte portable codec prefix (`0x00=raw`, `0x01=zlib`, `0x02=zstd`)."""
    raw = (text or "").encode("utf-8")
    if len(raw) > MAX_CHUNK_DECOMPRESSED_BYTES:
        raise ValueError(
            f"MBPack chunk body ({len(raw)} bytes) exceeds {MAX_CHUNK_DECOMPRESSED_BYTES}-byte limit"
        )
    c = (codec or "zlib").strip().lower()
    if c == "raw":
        return bytes([CODEC_RAW]) + raw
    if c == "zstd":
        if _zstd is not None:
            cctx = _zstd.ZstdCompressor(level=3)
            return bytes([CODEC_ZSTD]) + cctx.compress(raw)
        # Portable fallback to zlib when zstandard package is unavailable
        return bytes([CODEC_ZLIB]) + zlib.compress(raw, level=6)
    if c == "zlib":
        return bytes([CODEC_ZLIB]) + zlib.compress(raw, level=6)
    raise ValueError(f"Unsupported MBPack codec: {codec!r}")


def decode_chunk_blob(blob: bytes, max_bytes: int = MAX_CHUNK_DECOMPRESSED_BYTES) -> str:
    """Decode codec-tagged chunk blob with strict zip-bomb decompressed-size cap."""
    if not isinstance(blob, (bytes, bytearray, memoryview)):
        raise ValueError("MBPack chunk body must be bytes")
    data = bytes(blob)
    if not data:
        return ""
    tag = data[0]
    payload = data[1:]
    limit = max(1, min(int(max_bytes), MAX_CHUNK_DECOMPRESSED_BYTES))

    if tag == CODEC_RAW:
        if len(payload) > limit:
            raise ValueError(f"MBPack raw chunk exceeds {limit}-byte cap")
        return payload.decode("utf-8", errors="replace")

    if tag == CODEC_ZLIB:
        decomp = zlib.decompressobj()
        out = decomp.decompress(payload, limit + 1)
        if len(out) > limit or decomp.unconsumed_tail:
            raise ValueError(f"MBPack zlib chunk exceeds {limit}-byte cap (zip-bomb blocked)")
        tail = decomp.flush(max(1, limit + 1 - len(out)))
        if len(out) + len(tail) > limit or not decomp.eof:
            raise ValueError(f"MBPack zlib chunk exceeds {limit}-byte cap (zip-bomb blocked)")
        return (out + tail).decode("utf-8", errors="replace")

    if tag == CODEC_ZSTD:
        if _zstd is None:
            raise RuntimeError("Chunk requires zstd codec but optional 'zstandard' package is not installed")
        dctx = _zstd.ZstdDecompressor()
        with dctx.stream_reader(payload) as reader:
            out = reader.read(limit + 1)
        if len(out) > limit:
            raise ValueError(f"MBPack zstd chunk exceeds {limit}-byte cap (zip-bomb blocked)")
        return out.decode("utf-8", errors="replace")

    raise ValueError(f"Unknown MBPack chunk codec tag: 0x{tag:02x}")


def extract_version_tokens(text: str) -> Tuple[str, ...]:
    """Extract normalized version, RFC/CVE, year, and numeric SKU tokens to prevent SimHash version collisions."""
    if not text:
        return ()
    found = set()
    for m in _VERSION_TOKEN_RE.findall(text):
        tok = re.sub(r"\s+", "", m.strip().lower())
        if tok:
            found.add(tok)
    return tuple(sorted(found))


def compute_simhash64(text: str) -> int:
    """Compute a deterministic multilingual 64-bit SimHash over ASCII + CJK unigram/bigram tokens."""
    toks = tokenize_multilingual(text)
    if not toks:
        return 0
    weights = [0] * 64
    for tok, freq in Counter(toks).items():
        digest = hashlib.blake2s(tok.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest, "little", signed=False)
        for bit in range(64):
            if (h >> bit) & 1:
                weights[bit] += freq
            else:
                weights[bit] -= freq
    fp = 0
    for bit in range(64):
        if weights[bit] > 0:
            fp |= 1 << bit
    return fp


def hamming_distance64(a: int, b: int) -> int:
    return bin((int(a) ^ int(b)) & 0xFFFFFFFFFFFFFFFF).count("1")


def compute_canonical_key(title: str, source_url: str = "", explicit_key: str = "") -> str:
    """Build a deterministic canonical entity/fact key for superseding & cluster sharding."""
    if explicit_key and explicit_key.strip():
        return normalize_text(explicit_key)[:160]
    url = (source_url or "").strip()
    if url:
        parsed = urllib.parse.urlsplit(url)
        host = (parsed.hostname or "").lower()
        path = re.sub(r"/+", "/", (parsed.path or "").rstrip("/")).lower()
        if host and path:
            return f"url:{host}{path}"[:160]
    norm_t = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "_", normalize_text(title)).strip("_")
    if norm_t:
        return f"topic:{norm_t[:120]}"
    return "rec:" + hashlib.blake2s((title + "|" + url).encode("utf-8"), digest_size=12).hexdigest()


def shard_for_canonical_key(canonical_key: str, shard_count: int) -> int:
    """Deterministic cluster shard assignment via blake2s(canonical_key) % shard_count."""
    n = max(1, int(shard_count))
    if n == 1:
        return 0
    digest = hashlib.blake2s((canonical_key or "").encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "little", signed=False) % n


def encoder_id_digest(encoder_id: str) -> bytes:
    """16-byte SHA-256 prefix uniquely identifying an embedding encoder."""
    if not encoder_id:
        return b"\x00" * 16
    return hashlib.sha256(encoder_id.encode("utf-8")).digest()[:16]


def infer_ttl_class(text: str, domain: str = "") -> str:
    """Heuristic TTL classifier (fallback when PackExpert-Global ONNX is not attached)."""
    s = text or ""
    if _VOLATILE_CUE_RE.search(s):
        return "volatile_5m"
    if _BREAKING_CUE_RE.search(s):
        return "breaking_6h"
    if _IMMUTABLE_CUE_RE.search(s):
        return "immutable_perm"
    if _DAILY_CUE_RE.search(s):
        return "daily_24h"
    if _MONTHLY_CUE_RE.search(s) or domain == "finance_news":
        return "monthly_30d"
    return "evergreen_1y"


def infer_domain(text: str) -> str:
    """Heuristic domain shard router (fallback when PackExpert-Global ONNX is not attached)."""
    s = text or ""
    for dom, pat in _DOMAIN_CUES:
        if pat.search(s):
            return dom
    return "general"


def compute_temporal_freshness(
    observed_at: int,
    half_life_hours: float,
    ttl_class: str,
    now_ts: Optional[int] = None,
) -> float:
    """Smooth exponential freshness factor in [0.35, 1.0]; immutable records stay at 1.0."""
    if ttl_class == "immutable_perm" or half_life_hours <= 0.0:
        return 1.0
    now = int(time.time()) if now_ts is None else int(now_ts)
    age_hours = max(0.0, (now - int(observed_at)) / 3600.0)
    decay = math.pow(2.0, -age_hours / max(1e-4, float(half_life_hours)))
    return round(0.35 + 0.65 * decay, 6)


# ----------------------------------------------------------------------
# Filesystem Security & Crypto Helpers
# ----------------------------------------------------------------------
def _validate_safe_pack_path(pack_dir: Union[str, Path]) -> Path:
    raw = str(pack_dir)
    if not raw or "\x00" in raw:
        raise ValueError("Invalid MBPack path: empty or contains NUL byte")
    if raw.startswith("\\\\") or raw.startswith("//"):
        raise ValueError("Invalid MBPack path: UNC/network paths are blocked")
    p = Path(raw)
    if ".." in p.parts:
        raise ValueError(f"Invalid MBPack path: parent traversal ('..') blocked in {raw!r}")
    if p.is_symlink():
        raise ValueError(f"Invalid MBPack path: symlink directory blocked ({raw!r})")
    resolved = p.resolve()
    if not resolved.exists() or not resolved.is_dir():
        raise FileNotFoundError(f"MBPack directory not found: {resolved}")
    # Walk without following symlinks and reject any symlink inside the cartridge
    for root, dirs, files in os.walk(str(resolved), followlinks=False):
        root_p = Path(root)
        for name in list(dirs) + list(files):
            child = root_p / name
            if child.is_symlink():
                raise ValueError(f"Security violation: symlink inside MBPack blocked ({child.name})")
    return resolved


_OPEN_RDONLY_FLAGS = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)


def _pread_exact(fd: int, size: int, offset: int) -> bytes:
    """Cross-platform positioned read (uses os.pread on POSIX and lseek+read on Windows)."""
    if size <= 0:
        return b""
    chunks: List[bytes] = []
    remaining = int(size)
    if hasattr(os, "pread"):
        pos = int(offset)
        while remaining > 0:
            buf = os.pread(fd, remaining, pos)
            if not buf:
                break
            chunks.append(buf)
            pos += len(buf)
            remaining -= len(buf)
        return b"".join(chunks)
    os.lseek(fd, int(offset), os.SEEK_SET)
    while remaining > 0:
        buf = os.read(fd, remaining)
        if not buf:
            break
        chunks.append(buf)
        remaining -= len(buf)
    return b"".join(chunks)


def _read_file_bounded_nofollow(path: Path, max_bytes: int) -> bytes:
    fd = os.open(str(path), _OPEN_RDONLY_FLAGS)
    try:
        st = os.fstat(fd)
        if st.st_size > max_bytes:
            raise ValueError(f"File {path.name} ({st.st_size} bytes) exceeds {max_bytes}-byte cap")
        chunks: List[bytes] = []
        total = 0
        while True:
            buf = os.read(fd, 65536)
            if not buf:
                break
            total += len(buf)
            if total > max_bytes:
                raise ValueError(f"File {path.name} exceeded {max_bytes}-byte cap during read")
            chunks.append(buf)
        return b"".join(chunks)
    finally:
        os.close(fd)


def _sha256_file_nofollow_with_stat(path: Path) -> Tuple[str, Tuple[int, int, int, int]]:
    fd = os.open(str(path), _OPEN_RDONLY_FLAGS)
    h = hashlib.sha256()
    try:
        st_before = os.fstat(fd)
        while True:
            buf = os.read(fd, 262144)
            if not buf:
                break
            h.update(buf)
        st_after = os.fstat(fd)
        sig_b = (st_before.st_dev, st_before.st_ino, st_before.st_size, st_before.st_mtime_ns)
        sig_a = (st_after.st_dev, st_after.st_ino, st_after.st_size, st_after.st_mtime_ns)
        if sig_b != sig_a:
            raise ValueError(f"TOCTOU violation: {path.name} modified while hashing")
        return h.hexdigest(), sig_a
    finally:
        os.close(fd)


def _sha256_file_nofollow(path: Path) -> str:
    digest, _ = _sha256_file_nofollow_with_stat(path)
    return digest


@contextmanager
def _pack_write_lock(lock_path: Path) -> Iterator[None]:
    """Cross-process exclusive advisory lock preventing lost updates between concurrent CLI & server writes."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        if _fcntl is not None:
            _fcntl.flock(fd, _fcntl.LOCK_EX)
        yield
    finally:
        if _fcntl is not None:
            try:
                _fcntl.flock(fd, _fcntl.LOCK_UN)
            except OSError:
                pass
        os.close(fd)


_SQL_BLOCK_COMMENT_RE = re.compile(r"/\*[\s\S]*?\*/")
_SQL_LINE_COMMENT_RE = re.compile(r"--[^\n]*")
_ALLOWED_MBPACK_TABLES = frozenset({"pack_meta", "records", "chunks_fts"})
_ALLOWED_MBPACK_PRAGMAS = frozenset({"trusted_schema", "query_only", "quick_check", "table_info", "database_list", "data_version"})


def _normalize_sql_for_audit(sql: str) -> str:
    s = _SQL_BLOCK_COMMENT_RE.sub(" ", sql or "")
    s = _SQL_LINE_COMMENT_RE.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def _readonly_mbpack_authorizer(
    action: int,
    arg1: Optional[str],
    arg2: Optional[str],
    dbname: Optional[str],
    source: Optional[str],
) -> int:
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION:
        fn = (arg2 or "").strip().lower()
        if fn in ("load_extension", "fts3_tokenizer"):
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_PRAGMA:
        pname = (arg1 or "").strip().lower()
        if pname in _ALLOWED_MBPACK_PRAGMAS:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_DENY


def _fsync_path(path: Path) -> None:
    try:
        fd = os.open(str(path), os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def _finalize_sqlite_file(conn: sqlite3.Connection, db_path: Path) -> None:
    """Finalize SQLite into a deterministic read-only DELETE-journal single file with zero sidecars."""
    conn.commit()
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
    conn.execute("PRAGMA journal_mode=DELETE;")
    conn.execute("VACUUM;")
    chk = conn.execute("PRAGMA integrity_check;").fetchone()
    if not chk or str(chk[0]).lower() != "ok":
        raise RuntimeError(f"SQLite integrity_check failed during MBPack finalization: {chk}")
    conn.commit()
    conn.close()
    for suf in ("-wal", "-shm", "-journal"):
        sidecar = Path(str(db_path) + suf)
        if sidecar.exists():
            try:
                sidecar.unlink()
            except OSError as exc:
                raise RuntimeError(f"Failed to remove SQLite sidecar {sidecar.name}: {exc}") from exc
    _fsync_path(db_path)


def _open_readonly_immutable_sqlite(
    db_path: Path,
    expected_stat: Optional[Tuple[int, int, int, int]] = None,
) -> sqlite3.Connection:
    """Open finalized vault.sqlite with ?mode=ro&immutable=1, strict authorizer, TOCTOU stat check, and sqlite_master audit."""
    if db_path.is_symlink():
        raise ValueError("Refusing to open symlink vault.sqlite")
    st_pre = os.lstat(str(db_path))
    pre_sig = (st_pre.st_dev, st_pre.st_ino, st_pre.st_size, st_pre.st_mtime_ns)
    if expected_stat is not None and pre_sig != expected_stat:
        raise ValueError("TOCTOU violation: vault.sqlite changed between SHA-256 audit and mount")
    quoted = urllib.parse.quote(str(db_path))
    uri = f"file:{quoted}?mode=ro&immutable=1"
    conn = sqlite3.connect(uri, uri=True, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA trusted_schema=OFF;")
        conn.execute("PRAGMA query_only=ON;")
        conn.set_authorizer(_readonly_mbpack_authorizer)
        st_post = os.lstat(str(db_path))
        post_sig = (st_post.st_dev, st_post.st_ino, st_post.st_size, st_post.st_mtime_ns)
        if post_sig != pre_sig or (expected_stat is not None and post_sig != expected_stat):
            raise ValueError("TOCTOU violation: vault.sqlite swapped during open")
        rows = conn.execute("SELECT type, name, sql FROM sqlite_master").fetchall()
        has_records = False
        for r in rows:
            rtype = str(r["type"] or "").lower()
            rname = str(r["name"] or "")
            norm_sql = _normalize_sql_for_audit(str(r["sql"] or ""))
            if rtype in ("trigger", "view"):
                raise ValueError(f"Security violation: forbidden SQLite {rtype} '{rname}' inside MBPack")
            if rtype == "table":
                if rname == "records":
                    has_records = True
                is_allowed_table = (rname in _ALLOWED_MBPACK_TABLES) or rname.startswith("chunks_fts_")
                if not is_allowed_table:
                    raise ValueError(f"Security violation: unexpected SQLite table '{rname}' inside MBPack")
                if re.search(r"\bvirtual\b", norm_sql):
                    if rname != "chunks_fts" or not re.search(r"\busing\s+fts5\b", norm_sql):
                        raise ValueError(
                            f"Security violation: unexpected virtual table '{rname}' inside MBPack"
                        )
        if not has_records:
            raise ValueError("Invalid MBPack vault.sqlite: missing required 'records' table")
        return conn
    except Exception:
        conn.close()
        raise


# ----------------------------------------------------------------------
# MBSQ v1 (`vectors.sq8`) Scalar-Quantized Vector Store
# ----------------------------------------------------------------------
class VectorsSQ8Writer:
    """Writes `vectors.sq8` using the MBSQ v1 32-byte header + per-vector FP32 scale contract."""

    @staticmethod
    def write(
        out_path: Union[str, Path],
        vectors: Sequence[Sequence[float]],
        encoder_id: str,
    ) -> Dict[str, Any]:
        p = Path(out_path)
        count = len(vectors)
        dim = len(vectors[0]) if count > 0 else 0
        if count > 0 and dim <= 0:
            raise ValueError("Vector dimension must be > 0")
        enc_hash = encoder_id_digest(encoder_id)
        header = MBSQ_HEADER_STRUCT.pack(
            MBSQ_MAGIC,
            MBSQ_VERSION,
            MBSQ_SCALE_PER_VEC_FP32,
            dim,
            count,
            enc_hash,
        )
        with open(p, "wb") as f:
            f.write(header)
            for idx, vec in enumerate(vectors):
                if len(vec) != dim:
                    raise ValueError(f"Vector #{idx} dim {len(vec)} != expected {dim}")
                max_abs = max((abs(float(x)) for x in vec), default=0.0)
                scale = (max_abs / 127.0) if max_abs > 1e-12 else 1.0
                inv_scale = 1.0 / scale
                q_bytes = bytearray(dim)
                for j, val in enumerate(vec):
                    q = int(round(float(val) * inv_scale))
                    q = max(-127, min(127, q))
                    q_bytes[j] = q & 0xFF
                f.write(q_bytes)
                f.write(struct.pack("<f", float(scale)))
            f.flush()
            os.fsync(f.fileno())
        expected_size = MBSQ_HEADER_SIZE + count * (dim + 4)
        actual_size = p.stat().st_size
        if actual_size != expected_size:
            raise RuntimeError(f"MBSQ size mismatch: {actual_size} != {expected_size}")
        return {
            "dim": dim,
            "count": count,
            "encoder_id": encoder_id,
            "encoder_id_hash": enc_hash.hex(),
            "file_size": actual_size,
        }


class VectorsSQ8Reader:
    """Zero-copy read-only `mmap` reader for `vectors.sq8` (`MBSQ` v1) with exact header & size checks."""

    def __init__(
        self,
        path: Union[str, Path],
        expected_encoder_id: Optional[str] = None,
        expected_stat: Optional[Tuple[int, int, int, int]] = None,
    ) -> None:
        self.path = Path(path)
        self._fd = os.open(str(self.path), _OPEN_RDONLY_FLAGS)
        self._mm: Optional[mmap.mmap] = None
        self._np_q: Any = None
        self._np_scales: Any = None
        self.pure_python_warning: bool = False
        try:
            st = os.fstat(self._fd)
            actual_sig = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
            if expected_stat is not None and actual_sig != expected_stat:
                raise ValueError("TOCTOU violation: vectors.sq8 changed between SHA-256 audit and open")
            if st.st_size < MBSQ_HEADER_SIZE:
                raise ValueError(f"Truncated MBSQ file: {st.st_size} < {MBSQ_HEADER_SIZE}")
            hdr = _pread_exact(self._fd, MBSQ_HEADER_SIZE, 0)
            magic, ver, scale_mode, dim, count, enc_hash = MBSQ_HEADER_STRUCT.unpack(hdr)
            if magic != MBSQ_MAGIC:
                raise ValueError(f"Invalid MBSQ magic: {magic!r}")
            if ver != MBSQ_VERSION:
                raise ValueError(f"Unsupported MBSQ version: {ver}")
            if scale_mode != MBSQ_SCALE_PER_VEC_FP32:
                raise ValueError(f"Unsupported MBSQ scale_mode: {scale_mode}")
            if count > 0 and dim == 0:
                raise ValueError("Invalid MBSQ header: count > 0 with dim == 0")
            expected_size = MBSQ_HEADER_SIZE + int(count) * (int(dim) + 4)
            if st.st_size != expected_size:
                raise ValueError(
                    f"MBSQ file size contract violated: actual={st.st_size} != expected={expected_size}"
                )
            if expected_encoder_id:
                exp_hash = encoder_id_digest(expected_encoder_id)
                if not hmac.compare_digest(enc_hash, exp_hash):
                    raise ValueError(
                        f"MBSQ encoder_id_hash mismatch: pack={enc_hash.hex()} != expected={exp_hash.hex()}"
                    )
            self.dim = int(dim)
            self.count = int(count)
            self.encoder_id_hash = enc_hash.hex()
            self.stride = self.dim + 4
            if self.count > 0:
                self._mm = mmap.mmap(self._fd, 0, access=mmap.ACCESS_READ)
                if _np is not None:
                    raw_arr = _np.frombuffer(self._mm, dtype=_np.uint8, offset=MBSQ_HEADER_SIZE)
                    rows = raw_arr.reshape(self.count, self.stride)
                    self._np_q = rows[:, : self.dim].view(_np.int8)
                    self._np_scales = rows[:, self.dim :].copy().view(_np.float32).reshape(self.count)
                elif self.count > MAX_PURE_PYTHON_VECTORS_WARN:
                    self.pure_python_warning = True
                    logger.warning(
                        "MBPack vectors.sq8 has %d vectors (>%d) without NumPy; pure-Python scan may be slow",
                        self.count,
                        MAX_PURE_PYTHON_VECTORS_WARN,
                    )
        except Exception:
            self.close()
            raise

    def score_query(
        self,
        query_vec: Sequence[float],
        candidate_indices: Optional[Sequence[int]] = None,
    ) -> Dict[int, float]:
        """Compute cosine similarity between `query_vec` and vectors (all or subset `candidate_indices`)."""
        if self.count == 0 or self._mm is None:
            return {}
        if len(query_vec) != self.dim:
            raise ValueError(f"Query vector dim {len(query_vec)} != MBSQ dim {self.dim}")
        q_norm = math.sqrt(sum(float(x) * float(x) for x in query_vec))
        if q_norm <= 1e-12:
            return {}

        if _np is not None and self._np_q is not None:
            q_arr = _np.asarray(query_vec, dtype=_np.float32) / float(q_norm)
            if candidate_indices is not None:
                idxs = [int(i) for i in candidate_indices if 0 <= int(i) < self.count]
                if not idxs:
                    return {}
                sub_q = self._np_q[idxs].astype(_np.float32)
                sub_s = self._np_scales[idxs]
                norms = _np.linalg.norm(sub_q, axis=1)
                norms = _np.where(norms > 1e-12, norms, 1.0)
                sims = (sub_q @ q_arr) / norms
                # Scale cancels in cosine when scale > 0, check scale > 0
                sims = _np.where(sub_s > 0.0, sims, 0.0)
                return {idxs[k]: float(sims[k]) for k in range(len(idxs))}
            mat = self._np_q.astype(_np.float32)
            norms = _np.linalg.norm(mat, axis=1)
            norms = _np.where(norms > 1e-12, norms, 1.0)
            sims = (mat @ q_arr) / norms
            return {i: float(sims[i]) for i in range(self.count)}

        # Pure-Python fallback
        q_unit = [float(x) / q_norm for x in query_vec]
        idxs = (
            [int(i) for i in candidate_indices if 0 <= int(i) < self.count]
            if candidate_indices is not None
            else list(range(self.count))
        )
        out: Dict[int, float] = {}
        unpack_q = struct.Struct(f"<{self.dim}b").unpack_from
        unpack_s = struct.Struct("<f").unpack_from
        for idx in idxs:
            off = MBSQ_HEADER_SIZE + idx * self.stride
            scale = unpack_s(self._mm, off + self.dim)[0]
            if scale <= 0.0:
                out[idx] = 0.0
                continue
            vals = unpack_q(self._mm, off)
            dot = sum(vals[j] * q_unit[j] for j in range(self.dim))
            vnorm = math.sqrt(sum(v * v for v in vals))
            out[idx] = (dot / vnorm) if vnorm > 1e-12 else 0.0
        return out

    def get_vector(self, idx: int) -> List[float]:
        if self._mm is None or not (0 <= idx < self.count):
            raise IndexError(f"MBSQ vector index out of range: {idx}")
        off = MBSQ_HEADER_SIZE + idx * self.stride
        vals = struct.unpack_from(f"<{self.dim}b", self._mm, off)
        scale = struct.unpack_from("<f", self._mm, off + self.dim)[0]
        return [float(v) * float(scale) for v in vals]

    def close(self) -> None:
        if self._mm is not None:
            try:
                self._mm.close()
            except Exception:
                pass
            self._mm = None
        if getattr(self, "_fd", -1) >= 0:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = -1


# ----------------------------------------------------------------------
# Zero-VectorDB Stage-0 Bloom Gate (`route.bloom`, 8 KiB) & 1-Bit Hamming (`vectors.bq1`, 32x smaller)
# ----------------------------------------------------------------------
class PackBloomFilter:
    """Fixed 8 KiB immutable Bloom prefilter (`MBBF` v1) skipping irrelevant packs in <10 microseconds."""

    def __init__(self, n_bits: int = MBBF_DEFAULT_BITS, k_hashes: int = MBBF_DEFAULT_K, data: Optional[bytearray] = None) -> None:
        if n_bits <= 0 or (n_bits % 8) != 0:
            raise ValueError("Bloom n_bits must be a positive multiple of 8")
        self.n_bits = int(n_bits)
        self.k_hashes = max(1, min(8, int(k_hashes)))
        self.n_bytes = self.n_bits // 8
        self._bits = bytearray(self.n_bytes) if data is None else bytearray(data)
        if len(self._bits) != self.n_bytes:
            raise ValueError(f"Bloom bitset size mismatch: {len(self._bits)} != {self.n_bytes}")

    def _positions(self, token: str) -> Tuple[int, ...]:
        digest = hashlib.blake2s(token.encode("utf-8"), digest_size=8).digest()
        h1 = int.from_bytes(digest[:4], "little", signed=False)
        h2 = int.from_bytes(digest[4:], "little", signed=False) | 1
        nb = self.n_bits
        return tuple((h1 + i * h2) % nb for i in range(self.k_hashes))

    def add_token(self, token: str) -> None:
        if not token:
            return
        for pos in self._positions(token):
            self._bits[pos >> 3] |= 1 << (pos & 7)

    def add_tokens(self, tokens: Iterable[str]) -> None:
        for tok in tokens:
            self.add_token(tok)

    def contains(self, token: str) -> bool:
        if not token:
            return False
        for pos in self._positions(token):
            if not (self._bits[pos >> 3] & (1 << (pos & 7))):
                return False
        return True

    def might_contain_any(self, tokens: Sequence[str]) -> bool:
        if not tokens:
            return True
        for tok in tokens:
            if self.contains(tok):
                return True
        return False

    def write(self, out_path: Union[str, Path]) -> int:
        p = Path(out_path)
        hdr = MBBF_HEADER_STRUCT.pack(MBBF_MAGIC, MBBF_VERSION, self.k_hashes, self.n_bits)
        with open(p, "wb") as f:
            f.write(hdr)
            f.write(self._bits)
            f.flush()
            os.fsync(f.fileno())
        return p.stat().st_size

    @classmethod
    def load(cls, path: Union[str, Path], expected_stat: Optional[Tuple[int, int, int, int]] = None) -> "PackBloomFilter":
        p = Path(path)
        fd = os.open(str(p), _OPEN_RDONLY_FLAGS)
        try:
            st = os.fstat(fd)
            sig = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
            if expected_stat is not None and sig != expected_stat:
                raise ValueError("TOCTOU violation: route.bloom changed between SHA-256 audit and load")
            if st.st_size < MBBF_HEADER_SIZE or st.st_size > MAX_MANIFEST_BYTES:
                raise ValueError(f"Invalid MBBF route.bloom size: {st.st_size}")
            raw = _pread_exact(fd, st.st_size, 0)
            magic, ver, k_h, n_bits = MBBF_HEADER_STRUCT.unpack_from(raw, 0)
            if magic != MBBF_MAGIC or ver != MBBF_VERSION:
                raise ValueError(f"Invalid MBBF header: magic={magic!r} ver={ver}")
            if n_bits == 0 or (n_bits % 8) != 0 or st.st_size != MBBF_HEADER_SIZE + (n_bits // 8):
                raise ValueError("MBBF file size contract violated")
            return cls(n_bits=n_bits, k_hashes=k_h, data=bytearray(raw[MBBF_HEADER_SIZE:]))
        finally:
            os.close(fd)


class VectorsBQ1Writer:
    """Writes `vectors.bq1` (`MBBQ` v1) — 1-bit sign binary quantization (32x smaller than FP32, XOR+POPCNT rerank)."""

    @staticmethod
    def _pack_sign_bits(vec: Sequence[float]) -> bytes:
        dim = len(vec)
        out = bytearray((dim + 7) // 8)
        for j, val in enumerate(vec):
            if float(val) >= 0.0:
                out[j >> 3] |= 1 << (j & 7)
        return bytes(out)

    @classmethod
    def write(
        cls,
        out_path: Union[str, Path],
        vectors: Sequence[Sequence[float]],
        encoder_id: str,
    ) -> Dict[str, Any]:
        p = Path(out_path)
        count = len(vectors)
        dim = len(vectors[0]) if count > 0 else 0
        if count > 0 and dim <= 0:
            raise ValueError("BQ1 vector dimension must be > 0")
        row_bytes = (dim + 7) // 8
        enc_hash = encoder_id_digest(encoder_id)
        hdr = MBBQ_HEADER_STRUCT.pack(MBBQ_MAGIC, MBBQ_VERSION, 0, dim, count, enc_hash)
        with open(p, "wb") as f:
            f.write(hdr)
            for idx, vec in enumerate(vectors):
                if len(vec) != dim:
                    raise ValueError(f"BQ1 vector #{idx} dim {len(vec)} != expected {dim}")
                f.write(cls._pack_sign_bits(vec))
            f.flush()
            os.fsync(f.fileno())
        expected_size = MBBQ_HEADER_SIZE + count * row_bytes
        actual_size = p.stat().st_size
        if actual_size != expected_size:
            raise RuntimeError(f"MBBQ size mismatch: {actual_size} != {expected_size}")
        return {
            "dim": dim,
            "count": count,
            "row_bytes": row_bytes,
            "encoder_id_hash": enc_hash.hex(),
            "file_size": actual_size,
        }


class VectorsBQ1Reader:
    """Zero-copy read-only `mmap` reader for `vectors.bq1` (`MBBQ` v1) with exact Hamming similarity."""

    def __init__(
        self,
        path: Union[str, Path],
        expected_encoder_id: Optional[str] = None,
        expected_stat: Optional[Tuple[int, int, int, int]] = None,
    ) -> None:
        self.path = Path(path)
        self._fd = os.open(str(self.path), _OPEN_RDONLY_FLAGS)
        self._mm: Optional[mmap.mmap] = None
        try:
            st = os.fstat(self._fd)
            sig = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
            if expected_stat is not None and sig != expected_stat:
                raise ValueError("TOCTOU violation: vectors.bq1 changed between SHA-256 audit and open")
            if st.st_size < MBBQ_HEADER_SIZE:
                raise ValueError(f"Truncated MBBQ file: {st.st_size} < {MBBQ_HEADER_SIZE}")
            hdr = _pread_exact(self._fd, MBBQ_HEADER_SIZE, 0)
            magic, ver, _res, dim, count, enc_hash = MBBQ_HEADER_STRUCT.unpack(hdr)
            if magic != MBBQ_MAGIC or ver != MBBQ_VERSION:
                raise ValueError(f"Invalid MBBQ header: magic={magic!r} ver={ver}")
            if count > 0 and dim == 0:
                raise ValueError("Invalid MBBQ header: count > 0 with dim == 0")
            row_bytes = (int(dim) + 7) // 8
            expected_size = MBBQ_HEADER_SIZE + int(count) * row_bytes
            if st.st_size != expected_size:
                raise ValueError(f"MBBQ file size contract violated: {st.st_size} != {expected_size}")
            if expected_encoder_id:
                exp_hash = encoder_id_digest(expected_encoder_id)
                if not hmac.compare_digest(enc_hash, exp_hash):
                    raise ValueError("MBBQ encoder_id_hash mismatch")
            self.dim = int(dim)
            self.count = int(count)
            self.row_bytes = row_bytes
            self.encoder_id_hash = enc_hash.hex()
            if self.count > 0:
                self._mm = mmap.mmap(self._fd, 0, access=mmap.ACCESS_READ)
        except Exception:
            self.close()
            raise

    def score_query(
        self,
        query_vec: Sequence[float],
        candidate_indices: Optional[Sequence[int]] = None,
    ) -> Dict[int, float]:
        """Compute 1-bit XOR+POPCNT Hamming cosine approximation in [-1, 1] over Top-K candidates."""
        if self.count == 0 or self._mm is None:
            return {}
        if len(query_vec) != self.dim:
            raise ValueError(f"Query vector dim {len(query_vec)} != MBBQ dim {self.dim}")
        q_int = int.from_bytes(VectorsBQ1Writer._pack_sign_bits(query_vec), "little", signed=False)
        bit_mask = (1 << self.dim) - 1
        idxs = (
            [int(i) for i in candidate_indices if 0 <= int(i) < self.count]
            if candidate_indices is not None
            else list(range(self.count))
        )
        out: Dict[int, float] = {}
        inv_dim = 2.0 / float(self.dim)
        for idx in idxs:
            off = MBBQ_HEADER_SIZE + idx * self.row_bytes
            v_int = int.from_bytes(self._mm[off : off + self.row_bytes], "little", signed=False)
            xor_v = (q_int ^ v_int) & bit_mask
            hamm = bin(xor_v).count("1")
            out[idx] = round(1.0 - inv_dim * hamm, 6)
        return out

    def close(self) -> None:
        if self._mm is not None:
            try:
                self._mm.close()
            except Exception:
                pass
            self._mm = None
        if getattr(self, "_fd", -1) >= 0:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = -1


# ----------------------------------------------------------------------
# Dataclasses: Record, Manifest, Query Hit, Audit & Compaction Reports
# ----------------------------------------------------------------------
@dataclass
class MBPackRecord:
    title: str
    body: str
    canonical_key: str = ""
    summary: str = ""
    domain: str = ""
    lang: str = "auto"
    ttl_class: str = ""
    half_life_hours: float = 0.0
    observed_at: int = 0
    valid_until: int = -1
    trust_score: float = 0.80
    webguard_clean: bool = True
    webguard_score: float = 0.01
    guard_version: str = "webguard-global-1.1.0"
    source_url: str = ""
    source_domain: str = ""
    record_id: str = ""
    version_tokens: Tuple[str, ...] = field(default_factory=tuple)
    simhash64: str = ""
    status: str = "active"
    superseded_by: str = ""
    corroborating_domains: Tuple[str, ...] = field(default_factory=tuple)
    vector: Optional[List[float]] = None

    def normalize(self, now_ts: Optional[int] = None) -> "MBPackRecord":
        now = int(time.time()) if now_ts is None else int(now_ts)
        title = (self.title or "").strip()[:300]
        body = (self.body or "").strip()
        if not title:
            title = (body.splitlines()[0] if body else "Untitled")[:120]
        domain = (self.domain or "").strip().lower()
        if domain not in VALID_DOMAINS:
            domain = infer_domain(f"{title}\n{body[:800]}")
        ttl_class = (self.ttl_class or "").strip().lower()
        if ttl_class not in TTL_PROFILES:
            ttl_class = infer_ttl_class(f"{title}\n{body[:800]}", domain=domain)
        prof = TTL_PROFILES[ttl_class]
        obs = int(self.observed_at) if int(self.observed_at) > 0 else now
        hl = float(self.half_life_hours) if float(self.half_life_hours) > 0.0 else float(prof["half_life_h"])
        if int(self.valid_until) >= 0:
            vu = int(self.valid_until)
        else:
            vu = 0 if prof["ttl_s"] <= 0 else int(obs + prof["ttl_s"])
        src_dom = (self.source_domain or "").strip().lower()
        if not src_dom and self.source_url:
            src_dom = (urllib.parse.urlsplit(self.source_url).hostname or "").lower()
        ck = compute_canonical_key(title, self.source_url, self.canonical_key)
        vtoks = self.version_tokens if self.version_tokens else extract_version_tokens(f"{title}\n{body}")
        sh = self.simhash64 or f"{compute_simhash64(f'{title} {body}'):016x}"
        corr = tuple(sorted({d.lower() for d in self.corroborating_domains if d} | ({src_dom} if src_dom else set())))
        rid = self.record_id.strip() if self.record_id else hashlib.blake2s(
            f"{ck}|{obs}|{sh}|{len(body)}".encode("utf-8"), digest_size=12
        ).hexdigest()
        return MBPackRecord(
            title=title,
            body=body,
            canonical_key=ck,
            summary=(self.summary or body[:240]).strip()[:320],
            domain=domain,
            lang=(self.lang or "auto").strip().lower()[:16],
            ttl_class=ttl_class,
            half_life_hours=hl,
            observed_at=obs,
            valid_until=vu,
            trust_score=max(0.0, min(1.0, float(self.trust_score))),
            webguard_clean=bool(self.webguard_clean),
            webguard_score=max(0.0, min(1.0, float(self.webguard_score))),
            guard_version=(self.guard_version or "webguard-global-1.1.0")[:64],
            source_url=(self.source_url or "").strip()[:512],
            source_domain=src_dom[:128],
            record_id=rid,
            version_tokens=vtoks,
            simhash64=sh,
            status=self.status if self.status in ("active", "superseded", "disputed_variant", "expired") else "active",
            superseded_by=(self.superseded_by or "").strip(),
            corroborating_domains=corr,
            vector=self.vector,
        )


@dataclass
class MBPackManifest:
    pack_id: str
    name: str
    version: str = "1.0.0"
    spec_version: str = MBPACK_SPEC_VERSION
    domain: str = "general"
    description: str = ""
    license: str = "Apache-2.0"
    author: str = "ModelBank AI"
    created_at: int = 0
    updated_at: int = 0
    codec: str = "zlib"
    shard_id: int = 0
    shard_count: int = 1
    sharding_scheme: str = SHARDING_SCHEME
    encoder_id: str = ""
    encoder_id_hash: str = ""
    guard_version: str = "webguard-global-1.1.0"
    record_count: int = 0
    active_count: int = 0
    sha256_tree: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MBPackHit:
    pack_id: str
    shard_id: int
    record_id: str
    canonical_key: str
    title: str
    body: str
    summary: str
    domain: str
    ttl_class: str
    observed_at: int
    valid_until: int
    trust_score: float
    freshness: float
    score: float
    source_url: str
    source_domain: str
    guard_version: str
    webguard_score: float
    version_tokens: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MBPackQueryResult:
    query: str
    hits: List[MBPackHit]
    shards_queried: int
    shards_failed: List[str]
    degraded: bool
    elapsed_ms: float
    evidence_xml: str
    packs_bloom_skipped: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "hits": [h.to_dict() for h in self.hits],
            "shards_queried": self.shards_queried,
            "packs_bloom_skipped": self.packs_bloom_skipped,
            "shards_failed": list(self.shards_failed),
            "degraded": self.degraded,
            "elapsed_ms": self.elapsed_ms,
            "evidence_xml": self.evidence_xml,
        }


# ----------------------------------------------------------------------
# Builder: Creates Finalized, SHA-256 Verified, Portable `.mbpack` Vaults
# ----------------------------------------------------------------------
_SCHEMA_SQL = """
CREATE TABLE pack_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE records (
    record_id TEXT PRIMARY KEY,
    canonical_key TEXT NOT NULL,
    title TEXT NOT NULL,
    body_blob BLOB NOT NULL,
    summary TEXT NOT NULL,
    domain TEXT NOT NULL,
    lang TEXT NOT NULL,
    ttl_class TEXT NOT NULL,
    half_life_hours REAL NOT NULL,
    observed_at INTEGER NOT NULL,
    valid_until INTEGER NOT NULL,
    trust_score REAL NOT NULL,
    webguard_clean INTEGER NOT NULL,
    webguard_score REAL NOT NULL,
    guard_version TEXT NOT NULL,
    source_url TEXT NOT NULL,
    source_domain TEXT NOT NULL,
    version_tokens TEXT NOT NULL,
    simhash64 TEXT NOT NULL,
    status TEXT NOT NULL,
    superseded_by TEXT NOT NULL,
    corroborating_domains TEXT NOT NULL,
    vec_idx INTEGER NOT NULL DEFAULT -1
);
CREATE INDEX idx_records_canonical ON records(canonical_key);
CREATE INDEX idx_records_status_valid ON records(status, webguard_clean, valid_until);
CREATE INDEX idx_records_domain ON records(domain);
CREATE VIRTUAL TABLE chunks_fts USING fts5(
    record_id UNINDEXED,
    title,
    fts_tokens,
    tokenize='unicode61'
);
"""


def _atomic_swap_pack_dir(staging_dir: Path, target_dir: Path) -> None:
    """SIGBUS-safe atomic directory swap (never mutates files of an existing mounted pack in place)."""
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    if not target_dir.exists():
        os.replace(str(staging_dir), str(target_dir))
        _fsync_path(target_dir.parent)
        return
    backup_dir = target_dir.parent / f".{target_dir.name}.old_{os.getpid()}_{secrets.token_hex(4)}"
    os.replace(str(target_dir), str(backup_dir))
    try:
        os.replace(str(staging_dir), str(target_dir))
    except Exception:
        # Roll back atomically if second rename fails
        try:
            os.replace(str(backup_dir), str(target_dir))
        except OSError:
            pass
        raise
    _fsync_path(target_dir.parent)
    shutil.rmtree(backup_dir, ignore_errors=True)


class MBPackBuilder:
    """Builds finalized, cryptographically verified `.mbpack` v1.0 vaults."""

    def __init__(
        self,
        pack_id: str,
        name: str = "",
        version: str = "1.0.0",
        domain: str = "general",
        description: str = "",
        license_id: str = "Apache-2.0",
        author: str = "ModelBank AI",
        codec: str = "zlib",
        shard_id: int = 0,
        shard_count: int = 1,
        encoder_id: str = "",
        guard_version: str = "webguard-global-1.1.0",
        harness_prompt: str = "",
        created_at: Optional[int] = None,
    ) -> None:
        pid = (pack_id or "").strip().lower()
        if not VALID_PACK_ID_RE.match(pid):
            raise ValueError(f"Invalid pack_id {pack_id!r}: must match {VALID_PACK_ID_RE.pattern}")
        if codec not in CODEC_NAME_TO_TAG:
            raise ValueError(f"Unsupported codec {codec!r}: expected one of {tuple(CODEC_NAME_TO_TAG)}")
        self.pack_id = pid
        self.name = (name or pid).strip()
        self.version = (version or "1.0.0").strip()
        self.domain = domain if domain in VALID_DOMAINS else "general"
        self.description = (description or "").strip()
        self.license = (license_id or "Apache-2.0").strip()
        self.author = (author or "ModelBank AI").strip()
        self.codec = codec
        self.shard_id = max(0, int(shard_id))
        self.shard_count = max(1, int(shard_count))
        if self.shard_id >= self.shard_count:
            raise ValueError(f"shard_id ({self.shard_id}) must be < shard_count ({self.shard_count})")
        self.encoder_id = (encoder_id or "").strip()
        self.guard_version = (guard_version or "webguard-global-1.1.0").strip()
        self.harness_prompt = (harness_prompt or "").strip()
        self.created_at = int(time.time()) if created_at is None else int(created_at)
        self._records: List[MBPackRecord] = []

    def add_record(self, record: MBPackRecord, now_ts: Optional[int] = None) -> MBPackRecord:
        norm = record.normalize(now_ts=now_ts)
        self._records.append(norm)
        return norm

    def add_text(
        self,
        title: str,
        body: str,
        *,
        canonical_key: str = "",
        domain: str = "",
        ttl_class: str = "",
        trust_score: float = 0.85,
        source_url: str = "",
        source_domain: str = "",
        observed_at: int = 0,
        webguard_clean: bool = True,
        webguard_score: float = 0.01,
        vector: Optional[List[float]] = None,
    ) -> MBPackRecord:
        return self.add_record(
            MBPackRecord(
                title=title,
                body=body,
                canonical_key=canonical_key,
                domain=domain or self.domain,
                ttl_class=ttl_class,
                trust_score=trust_score,
                source_url=source_url,
                source_domain=source_domain,
                observed_at=observed_at,
                webguard_clean=webguard_clean,
                webguard_score=webguard_score,
                guard_version=self.guard_version,
                vector=vector,
            )
        )

    def build(self, out_dir: Union[str, Path], now_ts: Optional[int] = None) -> MBPackManifest:
        now = int(time.time()) if now_ts is None else int(now_ts)
        target = Path(out_dir).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        lock_file = target.parent / f".{target.name}.lock"
        with _pack_write_lock(lock_file):
            staging = target.parent / f".{target.name}.tmp_{os.getpid()}_{secrets.token_hex(4)}"
            staging.mkdir(parents=True, exist_ok=False)
            return self._build_into_staging_and_swap(staging, target, now)

    def _build_into_staging_and_swap(self, staging: Path, target: Path, now: int) -> MBPackManifest:

        try:
            db_path = staging / "vault.sqlite"
            conn = sqlite3.connect(str(db_path), timeout=30.0)
            try:
                conn.executescript(_SCHEMA_SQL)
                vectors: List[List[float]] = []
                bloom = PackBloomFilter()
                active_count = 0
                seen_ids: Dict[str, int] = {}
                for rec in self._records:
                    rid = rec.record_id
                    if rid in seen_ids:
                        seen_ids[rid] += 1
                        rid = f"{rid}_{seen_ids[rid]}"
                    else:
                        seen_ids[rid] = 0
                    vec_idx = -1
                    if rec.vector is not None:
                        vec_idx = len(vectors)
                        vectors.append(rec.vector)
                    body_blob = encode_chunk_blob(rec.body, codec=self.codec)
                    toks_list = tokenize_multilingual(f"{rec.title} {rec.body}")
                    fts_tokens = " ".join(toks_list)
                    if rec.status == "active" and rec.webguard_clean:
                        active_count += 1
                        bloom.add_tokens(toks_list)
                        bloom.add_tokens(rec.version_tokens)
                    conn.execute(
                        """
                        INSERT INTO records (
                            record_id, canonical_key, title, body_blob, summary,
                            domain, lang, ttl_class, half_life_hours, observed_at,
                            valid_until, trust_score, webguard_clean, webguard_score,
                            guard_version, source_url, source_domain, version_tokens,
                            simhash64, status, superseded_by, corroborating_domains, vec_idx
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            rid,
                            rec.canonical_key,
                            rec.title,
                            sqlite3.Binary(body_blob),
                            rec.summary,
                            rec.domain,
                            rec.lang,
                            rec.ttl_class,
                            float(rec.half_life_hours),
                            int(rec.observed_at),
                            int(rec.valid_until),
                            float(rec.trust_score),
                            1 if rec.webguard_clean else 0,
                            float(rec.webguard_score),
                            rec.guard_version,
                            rec.source_url,
                            rec.source_domain,
                            json.dumps(list(rec.version_tokens), ensure_ascii=False),
                            rec.simhash64,
                            rec.status,
                            rec.superseded_by,
                            json.dumps(list(rec.corroborating_domains), ensure_ascii=False),
                            vec_idx,
                        ),
                    )
                    conn.execute(
                        "INSERT INTO chunks_fts (record_id, title, fts_tokens) VALUES (?, ?, ?)",
                        (rid, rec.title, fts_tokens),
                    )
                conn.execute(
                    "INSERT INTO pack_meta (key, value) VALUES (?, ?)",
                    ("spec_version", MBPACK_SPEC_VERSION),
                )
                conn.execute(
                    "INSERT INTO pack_meta (key, value) VALUES (?, ?)",
                    ("pack_id", self.pack_id),
                )
                _finalize_sqlite_file(conn, db_path)
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass
                raise

            bloom_path = staging / "route.bloom"
            bloom.write(bloom_path)

            sha256_tree: Dict[str, str] = {
                "vault.sqlite": _sha256_file_nofollow(db_path),
                "route.bloom": _sha256_file_nofollow(bloom_path),
            }

            enc_hash_hex = ""
            if vectors:
                enc_id = self.encoder_id or "modelbank-default-sq8-v1"
                vec_path = staging / "vectors.sq8"
                vmeta = VectorsSQ8Writer.write(vec_path, vectors, encoder_id=enc_id)
                enc_hash_hex = vmeta["encoder_id_hash"]
                self.encoder_id = enc_id
                sha256_tree["vectors.sq8"] = _sha256_file_nofollow(vec_path)
                # Also write ultra-compact 1-bit Hamming binary reranker (32x smaller than FP32!)
                bq1_path = staging / "vectors.bq1"
                VectorsBQ1Writer.write(bq1_path, vectors, encoder_id=enc_id)
                sha256_tree["vectors.bq1"] = _sha256_file_nofollow(bq1_path)

            if self.harness_prompt:
                hp = staging / "harness_prompt.md"
                hp.write_text(self.harness_prompt, encoding="utf-8")
                _fsync_path(hp)
                sha256_tree["harness_prompt.md"] = _sha256_file_nofollow(hp)

            manifest = MBPackManifest(
                pack_id=self.pack_id,
                name=self.name,
                version=self.version,
                spec_version=MBPACK_SPEC_VERSION,
                domain=self.domain,
                description=self.description,
                license=self.license,
                author=self.author,
                created_at=self.created_at,
                updated_at=now,
                codec=self.codec,
                shard_id=self.shard_id,
                shard_count=self.shard_count,
                sharding_scheme=SHARDING_SCHEME,
                encoder_id=self.encoder_id,
                encoder_id_hash=enc_hash_hex,
                guard_version=self.guard_version,
                record_count=len(self._records),
                active_count=active_count,
                sha256_tree=sha256_tree,
            )
            manifest_bytes = json.dumps(manifest.to_dict(), indent=2, ensure_ascii=False).encode("utf-8")
            if len(manifest_bytes) > MAX_MANIFEST_BYTES:
                raise ValueError(f"manifest.json ({len(manifest_bytes)} bytes) exceeds 1 MiB limit")
            mp = staging / "manifest.json"
            mp.write_bytes(manifest_bytes)
            _fsync_path(mp)
            _fsync_path(staging)

            _atomic_swap_pack_dir(staging, target)
            return manifest
        except Exception:
            shutil.rmtree(staging, ignore_errors=True)
            raise


def build_mbpack_from_folder(
    src_dir: Union[str, Path],
    out_dir: Union[str, Path],
    pack_id: str,
    name: str = "",
    domain: str = "general",
    ttl_class: str = "evergreen_1y",
    trust_score: float = 0.90,
    chunk_chars: int = 1600,
    codec: str = "zlib",
) -> MBPackManifest:
    """Index a local folder of `.md/.txt/.py/.rst/.json/.jsonl` files into a verified `.mbpack`."""
    src = Path(src_dir).resolve()
    if not src.exists() or not src.is_dir():
        raise FileNotFoundError(f"Source folder not found: {src}")
    builder = MBPackBuilder(pack_id=pack_id, name=name or pack_id, domain=domain, codec=codec)
    allowed_exts = {".md", ".txt", ".py", ".rst", ".json", ".jsonl", ".yaml", ".yml"}
    step = max(256, min(int(chunk_chars), 12000))
    for root, _, files in os.walk(str(src), followlinks=False):
        for fname in sorted(files):
            fp = Path(root) / fname
            if fp.is_symlink() or fp.suffix.lower() not in allowed_exts:
                continue
            rel = str(fp.relative_to(src)).replace("\\", "/")
            if fp.suffix.lower() == ".jsonl":
                for lno, line in enumerate(fp.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    body = str(obj.get("body") or obj.get("text") or obj.get("content") or "").strip()
                    if not body:
                        continue
                    builder.add_record(
                        MBPackRecord(
                            title=str(obj.get("title") or f"{rel}#L{lno}"),
                            body=body,
                            canonical_key=str(obj.get("canonical_key") or f"file:{rel}#L{lno}"),
                            domain=str(obj.get("domain") or domain),
                            ttl_class=str(obj.get("ttl_class") or ttl_class),
                            trust_score=float(obj.get("trust_score", trust_score)),
                            source_url=str(obj.get("source_url") or ""),
                            source_domain=str(obj.get("source_domain") or "local_corpus"),
                            observed_at=int(obj.get("observed_at") or 0),
                            webguard_clean=bool(obj.get("webguard_clean", True)),
                            webguard_score=float(obj.get("webguard_score", 0.01)),
                        )
                    )
                continue
            raw_txt = fp.read_text(encoding="utf-8", errors="replace").strip()
            if not raw_txt:
                continue
            for idx in range(0, len(raw_txt), step):
                part = raw_txt[idx : idx + step].strip()
                if not part:
                    continue
                part_no = idx // step + 1
                builder.add_text(
                    title=f"{rel} (part {part_no})" if len(raw_txt) > step else rel,
                    body=part,
                    canonical_key=f"file:{rel}#part{part_no}",
                    domain=domain,
                    ttl_class=ttl_class,
                    trust_score=trust_score,
                    source_domain="local_corpus",
                )
    return builder.build(out_dir)


# ----------------------------------------------------------------------
# Cryptographic, Schema & Temporal Audit (Runs BEFORE Opening SQLite!)
# ----------------------------------------------------------------------
def audit_mbpack(
    pack_dir: Union[str, Path],
    expected_encoder_id: Optional[str] = None,
    now_ts: Optional[int] = None,
) -> Dict[str, Any]:
    """Verify paths, symlinks, manifest size, SHA-256 tree, SQLite safety, and MBSQ contract."""
    now = int(time.time()) if now_ts is None else int(now_ts)
    errors: List[str] = []
    warnings: List[str] = []

    try:
        root = _validate_safe_pack_path(pack_dir)
    except Exception as exc:
        return {"ok": False, "errors": [str(exc)], "warnings": []}

    manifest_path = root / "manifest.json"
    if not manifest_path.exists():
        return {"ok": False, "errors": ["Missing required manifest.json"], "warnings": []}

    try:
        raw_manifest = _read_file_bounded_nofollow(manifest_path, MAX_MANIFEST_BYTES)
        manifest = json.loads(raw_manifest.decode("utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError("manifest.json must be a JSON object")
    except Exception as exc:
        return {"ok": False, "errors": [f"Invalid manifest.json: {exc}"], "warnings": []}

    if str(manifest.get("spec_version") or "") != MBPACK_SPEC_VERSION:
        errors.append(f"Unsupported spec_version: {manifest.get('spec_version')!r}")

    pack_id = str(manifest.get("pack_id") or "")
    if not VALID_PACK_ID_RE.match(pack_id):
        errors.append(f"Invalid pack_id in manifest: {pack_id!r}")

    # Forbid SQLite WAL/SHM sidecars in finalized packs
    for sidecar_name in ("vault.sqlite-wal", "vault.sqlite-shm", "vault.sqlite-journal"):
        if (root / sidecar_name).exists():
            errors.append(f"Unfinalized SQLite sidecar present: {sidecar_name}")

    # Verify SHA-256 tree BEFORE opening SQLite or vectors.sq8 or adapters, capturing inode stats for TOCTOU-free mount!
    sha_tree = manifest.get("sha256_tree")
    verified_stats: Dict[str, Tuple[int, int, int, int]] = {}
    if not isinstance(sha_tree, dict) or "vault.sqlite" not in sha_tree:
        errors.append("manifest.json missing valid 'sha256_tree' with 'vault.sqlite'")
    else:
        for rel_name, expected_hex in sha_tree.items():
            if not isinstance(rel_name, str) or not rel_name or "/" in rel_name or "\\" in rel_name or ".." in rel_name:
                errors.append(f"Illegal relative filename in sha256_tree: {rel_name!r}")
                continue
            fp = root / rel_name
            if not fp.exists() or fp.is_symlink():
                errors.append(f"Missing or symlinked file in sha256_tree: {rel_name}")
                continue
            actual_hex, fstat_sig = _sha256_file_nofollow_with_stat(fp)
            if not hmac.compare_digest(actual_hex.lower(), str(expected_hex or "").lower()):
                errors.append(f"SHA-256 mismatch for {rel_name}: expected={expected_hex} actual={actual_hex}")
            else:
                verified_stats[rel_name] = fstat_sig

    # Check any unhashed extra files (except manifest.json itself)
    if isinstance(sha_tree, dict):
        for child in root.iterdir():
            if child.name == "manifest.json":
                continue
            if child.name not in sha_tree:
                warnings.append(f"Unhashed extra file in pack directory: {child.name}")

    if errors:
        return {"ok": False, "pack_id": pack_id, "manifest": manifest, "errors": errors, "warnings": warnings}

    # Safe read-only immutable SQLite audit
    db_path = root / "vault.sqlite"
    stats: Dict[str, Any] = {}
    try:
        conn = _open_readonly_immutable_sqlite(db_path, expected_stat=verified_stats.get("vault.sqlite"))
        try:
            qchk = conn.execute("PRAGMA quick_check;").fetchone()
            if not qchk or str(qchk[0]).lower() != "ok":
                errors.append(f"SQLite quick_check failed: {qchk}")
            total_rows = int(conn.execute("SELECT COUNT(*) FROM records").fetchone()[0])
            active_rows = int(
                conn.execute(
                    "SELECT COUNT(*) FROM records WHERE status='active' AND webguard_clean=1 AND (valid_until=0 OR valid_until>?)",
                    (now,),
                ).fetchone()[0]
            )
            expired_rows = int(
                conn.execute(
                    "SELECT COUNT(*) FROM records WHERE valid_until>0 AND valid_until<=?",
                    (now,),
                ).fetchone()[0]
            )
            disputed_rows = int(
                conn.execute("SELECT COUNT(*) FROM records WHERE status='disputed_variant'").fetchone()[0]
            )
            unverified_rows = int(
                conn.execute("SELECT COUNT(*) FROM records WHERE webguard_clean=0").fetchone()[0]
            )
            stats = {
                "total_records": total_rows,
                "active_valid_records": active_rows,
                "expired_records": expired_rows,
                "disputed_variants": disputed_rows,
                "webguard_unclean_records": unverified_rows,
            }
        finally:
            conn.close()
    except Exception as exc:
        errors.append(f"SQLite audit failed: {exc}")

    # Optional Stage-0 Bloom & MBBQ 1-bit binary vector audits
    bloom_path = root / "route.bloom"
    if bloom_path.exists():
        try:
            PackBloomFilter.load(bloom_path, expected_stat=verified_stats.get("route.bloom"))
        except Exception as exc:
            errors.append(f"route.bloom audit failed: {exc}")

    bq1_path = root / "vectors.bq1"
    if bq1_path.exists():
        try:
            exp_enc = expected_encoder_id or str(manifest.get("encoder_id") or "") or None
            br = VectorsBQ1Reader(
                bq1_path,
                expected_encoder_id=exp_enc,
                expected_stat=verified_stats.get("vectors.bq1"),
            )
            br.close()
        except Exception as exc:
            errors.append(f"vectors.bq1 audit failed: {exc}")

    # Optional MBSQ vector audit
    vec_path = root / "vectors.sq8"
    vec_meta: Optional[Dict[str, Any]] = None
    if vec_path.exists():
        try:
            exp_enc = expected_encoder_id or str(manifest.get("encoder_id") or "") or None
            vr = VectorsSQ8Reader(
                vec_path,
                expected_encoder_id=exp_enc,
                expected_stat=verified_stats.get("vectors.sq8"),
            )
            try:
                vec_meta = {
                    "dim": vr.dim,
                    "count": vr.count,
                    "encoder_id_hash": vr.encoder_id_hash,
                    "pure_python_warning": vr.pure_python_warning,
                }
                if vr.pure_python_warning:
                    warnings.append("vectors.sq8 exceeds 50K vectors without NumPy installed")
            finally:
                vr.close()
        except Exception as exc:
            errors.append(f"vectors.sq8 audit failed: {exc}")

    return {
        "ok": len(errors) == 0,
        "pack_id": pack_id,
        "path": str(root),
        "manifest": manifest,
        "stats": stats,
        "vectors": vec_meta,
        "verified_file_stats": verified_stats,
        "errors": errors,
        "warnings": warnings,
    }


# ----------------------------------------------------------------------
# LSM-Style Temporal Compaction (Version-Guarded, Trust-Monotonic, SIGBUS-Safe)
# ----------------------------------------------------------------------
def _load_all_records_from_pack(pack_dir: Path) -> Tuple[Dict[str, Any], List[MBPackRecord], str]:
    audit = audit_mbpack(pack_dir)
    if not audit["ok"]:
        raise ValueError(f"Cannot load unverified MBPack ({pack_dir}): {'; '.join(audit['errors'])}")
    manifest = audit["manifest"]
    vec_reader: Optional[VectorsSQ8Reader] = None
    vec_path = pack_dir / "vectors.sq8"
    if vec_path.exists():
        vec_reader = VectorsSQ8Reader(vec_path)
    harness = ""
    hp = pack_dir / "harness_prompt.md"
    if hp.exists():
        harness = _read_file_bounded_nofollow(hp, MAX_MANIFEST_BYTES).decode("utf-8", errors="replace")

    records: List[MBPackRecord] = []
    conn = _open_readonly_immutable_sqlite(pack_dir / "vault.sqlite")
    try:
        rows = conn.execute("SELECT * FROM records ORDER BY observed_at ASC, rowid ASC").fetchall()
        for r in rows:
            body_text = decode_chunk_blob(bytes(r["body_blob"]))
            vtoks = tuple(json.loads(r["version_tokens"] or "[]"))
            corr = tuple(json.loads(r["corroborating_domains"] or "[]"))
            vidx = int(r["vec_idx"])
            vec = vec_reader.get_vector(vidx) if (vec_reader is not None and vidx >= 0) else None
            records.append(
                MBPackRecord(
                    record_id=str(r["record_id"]),
                    canonical_key=str(r["canonical_key"]),
                    title=str(r["title"]),
                    body=body_text,
                    summary=str(r["summary"]),
                    domain=str(r["domain"]),
                    lang=str(r["lang"]),
                    ttl_class=str(r["ttl_class"]),
                    half_life_hours=float(r["half_life_hours"]),
                    observed_at=int(r["observed_at"]),
                    valid_until=int(r["valid_until"]),
                    trust_score=float(r["trust_score"]),
                    webguard_clean=bool(int(r["webguard_clean"])),
                    webguard_score=float(r["webguard_score"]),
                    guard_version=str(r["guard_version"]),
                    source_url=str(r["source_url"]),
                    source_domain=str(r["source_domain"]),
                    version_tokens=vtoks,
                    simhash64=str(r["simhash64"]),
                    status=str(r["status"]),
                    superseded_by=str(r["superseded_by"]),
                    corroborating_domains=corr,
                    vector=vec,
                )
            )
    finally:
        conn.close()
        if vec_reader is not None:
            vec_reader.close()
    return manifest, records, harness


def compact_mbpack(
    pack_dir: Union[str, Path],
    *,
    now_ts: Optional[int] = None,
    drop_all_expired: bool = False,
    simhash_max_hamming: int = 3,
    extra_records: Optional[Sequence[MBPackRecord]] = None,
    out_dir: Optional[Union[str, Path]] = None,
) -> Dict[str, Any]:
    """Run SIGBUS-safe atomic LSM temporal compaction on a `.mbpack`.

    Enforces:
      - Cross-process advisory lock preventing lost updates on concurrent CLI/server writes.
      - Drops expired ephemeral (`volatile_5m`, `breaking_6h`, `daily_24h`) records (or all expired if requested).
      - Version-guarded SimHash near-dedup (NEVER merges records whose version/numeric tokens differ!).
      - Trust-monotonic `canonical_key` superseding: newer record supersedes only if
        `new.trust >= old.trust - 0.08` OR `>= 2` independent records from distinct domains with
        trust >= 0.65 corroborate it; otherwise kept as `disputed_variant`.
      - When `out_dir` is given, writes a fresh immutable generation directory (zero target gap even on Windows!).
    """
    now = int(time.time()) if now_ts is None else int(now_ts)
    root = _validate_safe_pack_path(pack_dir)
    dest = Path(out_dir).resolve() if out_dir is not None else root
    lock_file = dest.parent / f".{dest.name}.compact.lock"
    with _pack_write_lock(lock_file):
        return _compact_mbpack_locked(
            root=root,
            dest=dest,
            now=now,
            drop_all_expired=drop_all_expired,
            simhash_max_hamming=simhash_max_hamming,
            extra_records=extra_records,
        )


def _compact_mbpack_locked(
    *,
    root: Path,
    dest: Path,
    now: int,
    drop_all_expired: bool,
    simhash_max_hamming: int,
    extra_records: Optional[Sequence[MBPackRecord]],
) -> Dict[str, Any]:
    bytes_before = sum(f.stat().st_size for f in root.iterdir() if f.is_file())
    manifest, existing_records, harness = _load_all_records_from_pack(root)

    all_recs: List[MBPackRecord] = list(existing_records)
    if extra_records:
        for r in extra_records:
            all_recs.append(r.normalize(now_ts=now))

    # 1. Temporal expiration pass
    expired_dropped = 0
    expired_marked = 0
    live_candidates: List[MBPackRecord] = []
    for rec in all_recs:
        is_expired = rec.valid_until > 0 and rec.valid_until <= now
        if is_expired:
            if drop_all_expired or rec.ttl_class in EPHEMERAL_TTL_CLASSES:
                expired_dropped += 1
                continue
            rec.status = "expired"
            expired_marked += 1
            live_candidates.append(rec)
        else:
            live_candidates.append(rec)

    # 2. Version-guarded SimHash near-dedup (only among active/non-expired records)
    simhash_deduped = 0
    kept_after_dedup: List[MBPackRecord] = []
    # Sort so higher trust & newer records come first when checking near-duplicates
    active_pool = [r for r in live_candidates if r.status == "active"]
    non_active_pool = [r for r in live_candidates if r.status != "active"]
    active_pool.sort(key=lambda r: (r.observed_at, r.trust_score), reverse=True)

    for cand in active_pool:
        cand_sh = int(cand.simhash64, 16) if cand.simhash64 else compute_simhash64(f"{cand.title} {cand.body}")
        merged = False
        for kept in kept_after_dedup:
            # CRITICAL GUARD: NEVER SimHash-merge when extracted version/numeric tokens differ!
            if cand.version_tokens != kept.version_tokens:
                continue
            if cand.canonical_key != kept.canonical_key and cand.domain != kept.domain:
                continue
            kept_sh = int(kept.simhash64, 16) if kept.simhash64 else 0
            if hamming_distance64(cand_sh, kept_sh) <= int(simhash_max_hamming):
                # Merge corroborating domains into the surviving higher-priority record
                merged_doms = tuple(sorted(set(kept.corroborating_domains) | set(cand.corroborating_domains)))
                kept.corroborating_domains = merged_doms
                if cand.trust_score > kept.trust_score and cand.observed_at >= kept.observed_at:
                    kept.trust_score = cand.trust_score
                simhash_deduped += 1
                merged = True
                break
        if not merged:
            kept_after_dedup.append(cand)

    # 3. Trust-monotonic canonical_key superseding (corroboration computed ONLY from independent records!)
    by_ck: Dict[str, List[MBPackRecord]] = {}
    for rec in kept_after_dedup:
        by_ck.setdefault(rec.canonical_key, []).append(rec)

    final_records: List[MBPackRecord] = list(non_active_pool)
    superseded_count = 0
    disputed_count = 0

    for ck, group in by_ck.items():
        if len(group) == 1:
            final_records.append(group[0])
            continue
        group.sort(key=lambda r: (r.observed_at, r.trust_score))
        current_winner = group[0]
        current_winner.status = "active"
        resolved_group: List[MBPackRecord] = [current_winner]
        # Track independent corroborating source_domains with trust >= 0.65 per content cluster (never trust caller-forged list!)
        corrob_domains_by_sh: Dict[str, set] = {}
        for idx_c, challenger in enumerate(group[1:], 1):
            sh_key = challenger.simhash64 or f"rec_{idx_c}"
            dom_set = corrob_domains_by_sh.setdefault(sh_key, set())
            if challenger.source_domain and challenger.trust_score >= 0.65:
                dom_set.add(challenger.source_domain.lower())
            # Also count any sibling challenger matching same version_tokens & close SimHash with trust >= 0.65
            cand_sh_int = int(challenger.simhash64, 16) if challenger.simhash64 else 0
            for peer in group[1:]:
                if (
                    peer.source_domain
                    and peer.trust_score >= 0.65
                    and peer.version_tokens == challenger.version_tokens
                    and hamming_distance64(cand_sh_int, int(peer.simhash64, 16) if peer.simhash64 else 0) <= 6
                ):
                    dom_set.add(peer.source_domain.lower())
            trust_ok = challenger.trust_score >= (current_winner.trust_score - TRUST_SUPERSEDE_TOLERANCE)
            corroborated = len(dom_set) >= 2 and challenger.trust_score >= 0.65
            if trust_ok or corroborated:
                current_winner.status = "superseded"
                current_winner.superseded_by = challenger.record_id
                superseded_count += 1
                challenger.status = "active"
                challenger.corroborating_domains = tuple(sorted(dom_set)) if dom_set else (
                    (challenger.source_domain,) if challenger.source_domain else ()
                )
                current_winner = challenger
            else:
                # Anti-hijack: lower-trust newer blog cannot overwrite higher-trust authoritative doc!
                challenger.status = "disputed_variant"
                challenger.superseded_by = ""
                disputed_count += 1
            resolved_group.append(challenger)
        final_records.extend(resolved_group)

    # 4. Atomic rebuild via sibling .tmp directory -> swap
    builder = MBPackBuilder(
        pack_id=str(manifest["pack_id"]),
        name=str(manifest.get("name") or manifest["pack_id"]),
        version=str(manifest.get("version") or "1.0.0"),
        domain=str(manifest.get("domain") or "general"),
        description=str(manifest.get("description") or ""),
        license_id=str(manifest.get("license") or "Apache-2.0"),
        author=str(manifest.get("author") or "ModelBank AI"),
        codec=str(manifest.get("codec") or "zlib"),
        shard_id=int(manifest.get("shard_id", 0)),
        shard_count=int(manifest.get("shard_count", 1)),
        encoder_id=str(manifest.get("encoder_id") or ""),
        guard_version=str(manifest.get("guard_version") or "webguard-global-1.1.0"),
        harness_prompt=harness,
        created_at=int(manifest.get("created_at") or now),
    )
    for rec in final_records:
        builder.add_record(rec, now_ts=now)

    new_manifest = builder.build(dest, now_ts=now)
    bytes_after = sum(f.stat().st_size for f in dest.iterdir() if f.is_file())
    return {
        "status": "ok",
        "pack_id": new_manifest.pack_id,
        "path": str(dest),
        "records_before": len(all_recs),
        "records_after": new_manifest.record_count,
        "active_after": new_manifest.active_count,
        "expired_dropped": expired_dropped,
        "expired_marked": expired_marked,
        "simhash_deduped": simhash_deduped,
        "superseded": superseded_count,
        "disputed_variants": disputed_count,
        "bytes_before": bytes_before,
        "bytes_after": bytes_after,
        "vault_sha256": new_manifest.sha256_tree.get("vault.sqlite", ""),
    }


# ----------------------------------------------------------------------
# Optional Neural Bridge: ModelBank-PackExpert-Global (ONNX, Zero Mandatory Dep)
# ----------------------------------------------------------------------
class PackExpertONNXBridge:
    """Optional zero-mandatory-dep ONNX Runtime bridge for `ModelBank-PackExpert-Global`.

    Exposes 4 heads trained on Cloud TPU v6e-1:
      - Head 1 `pack_admit`         : reject vs admit_to_mbpack
      - Head 2 `ttl_tier`           : 6 temporal TTL classes (`volatile_5m` .. `immutable_perm`)
      - Head 3 `domain_shard`       : 8 domain shard classes (`general` .. `multilingual`)
      - Head 4 `candidate_verifier` : offline Best-of-N outcome verifier using
                                      `[Prompt_Head 25% + Reasoning_Tail 45% + Final_Answer 30%]`
    """

    def __init__(self, model_dir: Union[str, Path], intra_op_threads: int = 4) -> None:
        self.model_dir = Path(model_dir)
        self.available = False
        self.load_error = ""
        self._sess: Any = None
        self._tok: Any = None
        self._cfg: Dict[str, Any] = {}
        self._mask_is_float: bool = True
        self._onnx_filename: str = ""
        try:
            import onnxruntime as ort  # type: ignore
            from tokenizers import Tokenizer  # type: ignore

            cfg_p = self.model_dir / "config.json"
            tok_p = self.model_dir / "tokenizer.json"
            onnx_p = self._pick_onnx_file(self.model_dir)
            if not (cfg_p.exists() and tok_p.exists() and onnx_p is not None):
                raise FileNotFoundError(f"PackExpert ONNX files incomplete in {self.model_dir}")
            self._cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
            self._tok = Tokenizer.from_file(str(tok_p))
            opts = ort.SessionOptions()
            opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            opts.intra_op_num_threads = max(1, int(intra_op_threads))
            self._sess = ort.InferenceSession(str(onnx_p), sess_options=opts, providers=["CPUExecutionProvider"])
            self._onnx_filename = onnx_p.name
            self._mask_is_float = False
            for inp in self._sess.get_inputs():
                if inp.name == "attention_mask" and "float" in str(getattr(inp, "type", "")).lower():
                    self._mask_is_float = True
            self.available = True
        except Exception as exc:
            self.load_error = str(exc)

    @staticmethod
    def _pick_onnx_file(p: Path) -> Optional[Path]:
        for name in ("model_fp16.onnx", "model_int8.onnx", "model.onnx"):
            cand = p / name
            if cand.is_file():
                return cand
        return None

    @classmethod
    def auto_discover(cls, explicit_dir: Optional[Union[str, Path]] = None, intra_op_threads: int = 4) -> Optional["PackExpertONNXBridge"]:
        """Auto-discover optional local `ModelBank-PackExpert-Global` ONNX weights with zero mandatory deps."""
        cands: List[Path] = []
        if explicit_dir:
            cands.append(Path(explicit_dir).expanduser())
        env_dir = os.environ.get("MODELBANK_PACKEXPERT_DIR", "").strip()
        if env_dir:
            cands.append(Path(env_dir).expanduser())
        cands.append(Path.home() / ".modelbank" / "models" / "packexpert")
        for p in cands:
            if p.is_dir() and (p / "config.json").is_file() and (p / "tokenizer.json").is_file() and cls._pick_onnx_file(p) is not None:
                bridge = cls(p, intra_op_threads=intra_op_threads)
                if bridge.available:
                    return bridge
        return None

    @staticmethod
    def pack_verifier_window(prompt: str, response: str, max_chars: int = 6000) -> str:
        """Pack `[Prompt_Head 25% + Reasoning_Tail 45% + Final_Answer 30%]` to avoid head-truncation blindness."""
        p_cap = int(max_chars * 0.25)
        r_cap = int(max_chars * 0.45)
        a_cap = int(max_chars * 0.30)
        p_head = (prompt or "").strip()[:p_cap]
        resp = (response or "").strip()
        if "</think>" in resp:
            think_part, ans_part = resp.rsplit("</think>", 1)
            r_tail = think_part.strip()[-r_cap:]
            a_tail = ans_part.strip()[-a_cap:]
        else:
            split_pt = max(0, len(resp) - a_cap)
            r_tail = resp[max(0, split_pt - r_cap) : split_pt]
            a_tail = resp[split_pt:]
        return f"[PROMPT]\n{p_head}\n[REASONING_TAIL]\n{r_tail}\n[FINAL_ANSWER]\n{a_tail}"

    def _run_batch_texts(self, texts: Sequence[str], max_len: int = 1024) -> Optional[List[Dict[str, List[float]]]]:
        if not self.available or self._sess is None or self._tok is None or _np is None or not texts:
            return None
        pad_id = int(self._cfg.get("pad_token_id", 0))
        cls_id = int(self._cfg.get("cls_token_id", 2))
        sep_id = int(self._cfg.get("sep_token_id", 1))
        cap = max(8, min(int(max_len), int(self._cfg.get("max_len", 8192))) - 2)
        seqs = [[cls_id] + self._tok.encode(t or "", add_special_tokens=False).ids[:cap] + [sep_id] for t in texts]
        max_t = max(len(s) for s in seqs)
        ids_np = _np.full((len(seqs), max_t), pad_id, dtype=_np.int64)
        mask_dtype = _np.float32 if self._mask_is_float else _np.int64
        mask_np = _np.zeros((len(seqs), max_t), dtype=mask_dtype)
        for bi, s in enumerate(seqs):
            ids_np[bi, : len(s)] = s
            mask_np[bi, : len(s)] = 1.0 if self._mask_is_float else 1
        outs = self._sess.run(None, {"input_ids": ids_np, "attention_mask": mask_np})
        names = [o.name for o in self._sess.get_outputs()]
        pos_keys = ("admit_logits", "ttl_logits", "domain_logits", "verifier_logits")
        results: List[Dict[str, List[float]]] = []
        for bi in range(len(seqs)):
            row: Dict[str, List[float]] = {}
            for i, out_arr in enumerate(outs):
                vals = out_arr[bi].tolist()
                if not isinstance(vals, list):
                    vals = [float(vals)]
                else:
                    vals = [float(v) for v in vals]
                row[names[i]] = vals
                if i < len(pos_keys) and pos_keys[i] not in row:
                    row[pos_keys[i]] = vals
            results.append(row)
        return results

    def _run_text(self, text: str, max_len: int = 1024) -> Optional[Dict[str, List[float]]]:
        batch = self._run_batch_texts([text], max_len=max_len)
        return batch[0] if batch else None

    @staticmethod
    def _softmax(logits: Sequence[float]) -> List[float]:
        mx = max(logits)
        exps = [math.exp(max(-40.0, min(40.0, x - mx))) for x in logits]
        s = sum(exps) or 1.0
        return [e / s for e in exps]

    @staticmethod
    def _prob_from_verifier(v_logits: Optional[Sequence[float]]) -> float:
        if not v_logits:
            return 0.5
        if len(v_logits) == 1:
            return float(1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, float(v_logits[0]))))))
        probs = PackExpertONNXBridge._softmax(v_logits)
        return float(probs[1])

    def classify_record(self, title: str, body: str) -> Dict[str, Any]:
        """Classify admission, TTL tier, and domain shard (falls back cleanly to heuristics)."""
        text = f"{title}\n{body[:2000]}"
        res = self._run_text(text, max_len=1024)
        if res is None:
            dom = infer_domain(text)
            ttl = infer_ttl_class(text, domain=dom)
            return {"neural": False, "admit": True, "admit_prob": 0.85, "ttl_class": ttl, "domain": dom}
        admit_p = self._softmax(res.get("admit_logits", [0.0, 1.0]))
        ttl_p = self._softmax(res.get("ttl_logits", [0.0] * len(VALID_TTL_CLASSES)))
        dom_p = self._softmax(res.get("domain_logits", [0.0] * len(VALID_DOMAINS)))
        ttl_labels = self._cfg.get("heads", {}).get("ttl_tier", list(VALID_TTL_CLASSES))
        dom_labels = self._cfg.get("heads", {}).get("domain_shard", list(VALID_DOMAINS))
        return {
            "neural": True,
            "admit": admit_p[1] >= 0.5,
            "admit_prob": round(float(admit_p[1]), 4),
            "ttl_class": ttl_labels[int(max(range(len(ttl_p)), key=lambda i: ttl_p[i]))],
            "domain": dom_labels[int(max(range(len(dom_p)), key=lambda i: dom_p[i]))],
        }

    def rerank_evidence(self, query: str, evidences: Sequence[str], max_len: int = 1024) -> List[float]:
        """Stage-2 Zero-VectorDB Cross-Encoder reranking over `[QUERY] ... [EVIDENCE] ...` pairs."""
        if not evidences:
            return []
        pairs = [f"[QUERY] {(query or '').strip()[:600]}\n[EVIDENCE] {(ev or '').strip()[:2400]}" for ev in evidences]
        batch = self._run_batch_texts(pairs, max_len=max_len)
        if batch is None:
            return [0.5] * len(evidences)
        return [self._prob_from_verifier(row.get("verifier_logits")) for row in batch]

    def score_candidate(self, prompt: str, response: str) -> float:
        """Return Head-4 verified outcome probability in [0.0, 1.0] for offline Best-of-N selection."""
        packed = self.pack_verifier_window(prompt, response)
        res = self._run_text(packed, max_len=2048)
        if res is None:
            return 0.5
        return self._prob_from_verifier(res.get("verifier_logits"))


# ----------------------------------------------------------------------
# Refcounted Mounted Pack Handle & Cluster-Sharded Registry
# ----------------------------------------------------------------------
class MountedMBPack:
    """Refcounted, SIGBUS-safe read-only handle to a verified `.mbpack`."""

    def __init__(
        self,
        pack_dir: Path,
        manifest: Dict[str, Any],
        conn: sqlite3.Connection,
        vec_reader: Optional[VectorsSQ8Reader],
        harness_prompt: str,
        enabled: bool = True,
        cleanup_dir_on_close: bool = False,
        bloom_filter: Optional[PackBloomFilter] = None,
        bq1_reader: Optional[VectorsBQ1Reader] = None,
    ) -> None:
        self.pack_dir = pack_dir
        self.manifest = manifest
        self.pack_id = str(manifest["pack_id"])
        self.shard_id = int(manifest.get("shard_id", 0))
        self.shard_count = int(manifest.get("shard_count", 1))
        self.domain = str(manifest.get("domain") or "general")
        self.harness_prompt = harness_prompt
        self.enabled = enabled
        self._cleanup_dir_on_close = cleanup_dir_on_close
        self._conn = conn
        self._vec_reader = vec_reader
        self._bloom_filter = bloom_filter
        self._bq1_reader = bq1_reader
        self._lock = threading.RLock()
        self._refcount = 1
        self._closing = False

        # Per-shard circuit breaker state
        self.consecutive_failures = 0
        self.circuit_open_until = 0.0
        self.queries_served = 0
        self.hits_returned = 0

    def acquire(self) -> bool:
        with self._lock:
            if self._closing or self._refcount <= 0:
                return False
            self._refcount += 1
            return True

    def release(self) -> None:
        should_close = False
        with self._lock:
            self._refcount -= 1
            if self._refcount <= 0:
                should_close = True
        if should_close:
            self._close_handles()

    def mark_closing(self) -> None:
        should_close = False
        with self._lock:
            if not self._closing:
                self._closing = True
                self._refcount -= 1
                if self._refcount <= 0:
                    should_close = True
        if should_close:
            self._close_handles()

    def _close_handles(self) -> None:
        if self._vec_reader is not None:
            try:
                self._vec_reader.close()
            except Exception:
                pass
            self._vec_reader = None
        if self._bq1_reader is not None:
            try:
                self._bq1_reader.close()
            except Exception:
                pass
            self._bq1_reader = None
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None
        if self._cleanup_dir_on_close:
            shutil.rmtree(self.pack_dir, ignore_errors=True)

    def query(
        self,
        text: str,
        *,
        top_k: int = 6,
        domain: Optional[str] = None,
        include_expired: bool = False,
        min_trust: float = 0.0,
        max_webguard_risk: float = 0.50,
        query_vector: Optional[Sequence[float]] = None,
        now_ts: Optional[int] = None,
    ) -> List[MBPackHit]:
        now = int(time.time()) if now_ts is None else int(now_ts)
        q_tokens = tokenize_multilingual(text)
        fts_query = _build_fts5_or_query(text, max_terms=16)

        with self._lock:
            if self._conn is None:
                return []
            self.queries_served += 1
            candidates: List[sqlite3.Row] = []
            if fts_query:
                try:
                    candidates = self._conn.execute(
                        """
                        SELECT r.*, bm25(chunks_fts) AS fts_rank
                        FROM chunks_fts
                        JOIN records r ON r.record_id = chunks_fts.record_id
                        WHERE chunks_fts MATCH ?
                          AND r.status = 'active'
                          AND r.webguard_clean = 1
                          AND r.webguard_score <= ?
                          AND r.trust_score >= ?
                          AND (? = 1 OR r.valid_until = 0 OR r.valid_until > ?)
                          AND (? = '' OR r.domain = ?)
                        ORDER BY fts_rank ASC
                        LIMIT ?
                        """,
                        (
                            fts_query,
                            float(max_webguard_risk),
                            float(min_trust),
                            1 if include_expired else 0,
                            now,
                            (domain or "").strip().lower(),
                            (domain or "").strip().lower(),
                            max(24, int(top_k) * 5),
                        ),
                    ).fetchall()
                except sqlite3.OperationalError:
                    candidates = []

            if not candidates:
                candidates = self._conn.execute(
                    """
                    SELECT r.*, 0.0 AS fts_rank
                    FROM records r
                    WHERE r.status = 'active'
                      AND r.webguard_clean = 1
                      AND r.webguard_score <= ?
                      AND r.trust_score >= ?
                      AND (? = 1 OR r.valid_until = 0 OR r.valid_until > ?)
                      AND (? = '' OR r.domain = ?)
                    ORDER BY r.observed_at DESC
                    LIMIT 250
                    """,
                    (
                        float(max_webguard_risk),
                        float(min_trust),
                        1 if include_expired else 0,
                        now,
                        (domain or "").strip().lower(),
                        (domain or "").strip().lower(),
                    ),
                ).fetchall()

            vec_scores: Dict[int, float] = {}
            if query_vector is not None:
                v_indices = [int(r["vec_idx"]) for r in candidates if int(r["vec_idx"]) >= 0]
                if v_indices:
                    if self._vec_reader is not None and self._vec_reader.count > 0:
                        vec_scores = self._vec_reader.score_query(query_vector, candidate_indices=v_indices)
                    elif self._bq1_reader is not None and self._bq1_reader.count > 0:
                        vec_scores = self._bq1_reader.score_query(query_vector, candidate_indices=v_indices)

        if not candidates:
            return []

        decoded: List[Tuple[sqlite3.Row, str, List[str]]] = []
        df: Counter = Counter()
        for r in candidates:
            try:
                body = decode_chunk_blob(bytes(r["body_blob"]))
            except Exception:
                continue
            dtoks = tokenize_multilingual(f"{r['title']} {body}")
            for t in set(dtoks):
                df[t] += 1
            decoded.append((r, body, dtoks))

        if not decoded:
            return []

        n_docs = len(decoded)
        avg_len = sum(len(d[2]) for d in decoded) / max(1, n_docs)
        idf = {t: math.log(1.0 + (n_docs - c + 0.5) / (c + 0.5)) for t, c in df.items()}

        scored_hits: List[MBPackHit] = []
        for r, body, dtoks in decoded:
            bm25 = _bm25_token_score(q_tokens, dtoks, avg_len, idf) if q_tokens else 0.0
            vidx = int(r["vec_idx"])
            vsim = max(0.0, float(vec_scores.get(vidx, 0.0)))
            if q_tokens and bm25 <= 0.0 and vsim <= 0.15:
                continue
            freshness = compute_temporal_freshness(
                observed_at=int(r["observed_at"]),
                half_life_hours=float(r["half_life_hours"]),
                ttl_class=str(r["ttl_class"]),
                now_ts=now,
            )
            trust = float(r["trust_score"])
            rel = (bm25 / (bm25 + 2.5)) if bm25 > 0.0 else 0.0
            combined = (0.72 * rel + 0.28 * vsim) if vec_scores else rel
            if not q_tokens:
                combined = 0.5
            final_score = round(combined * (0.45 + 0.55 * trust) * freshness, 6)
            scored_hits.append(
                MBPackHit(
                    pack_id=self.pack_id,
                    shard_id=self.shard_id,
                    record_id=str(r["record_id"]),
                    canonical_key=str(r["canonical_key"]),
                    title=str(r["title"]),
                    body=body,
                    summary=str(r["summary"]),
                    domain=str(r["domain"]),
                    ttl_class=str(r["ttl_class"]),
                    observed_at=int(r["observed_at"]),
                    valid_until=int(r["valid_until"]),
                    trust_score=round(trust, 4),
                    freshness=freshness,
                    score=final_score,
                    source_url=str(r["source_url"]),
                    source_domain=str(r["source_domain"]),
                    guard_version=str(r["guard_version"]),
                    webguard_score=round(float(r["webguard_score"]), 4),
                    version_tokens=list(json.loads(r["version_tokens"] or "[]")),
                )
            )

        scored_hits.sort(key=lambda h: h.score, reverse=True)
        out = scored_hits[: max(1, int(top_k))]
        with self._lock:
            self.hits_returned += len(out)
        return out


class MBPackRegistry:
    """Thread-safe cluster-sharded registry, query router, and live-web vault ingester for `.mbpack` v1.0."""

    def __init__(
        self,
        data_dir: Union[str, Path],
        *,
        cb_failure_threshold: int = 3,
        cb_cooldown_s: float = 30.0,
        pack_expert: Optional[PackExpertONNXBridge] = None,
    ) -> None:
        self.data_dir = Path(data_dir).resolve()
        self.packs_dir = (self.data_dir / "packs").resolve()
        self.packs_dir.mkdir(parents=True, exist_ok=True)
        self.registry_path = self.packs_dir / "registry.json"
        self.cb_failure_threshold = max(1, int(cb_failure_threshold))
        self.cb_cooldown_s = max(1.0, float(cb_cooldown_s))
        self.pack_expert = pack_expert

        self._lock = threading.RLock()
        self._mounted: Dict[str, MountedMBPack] = {}
        self._entries: Dict[str, Dict[str, Any]] = {}
        self.registry_version: int = 1
        self.total_queries: int = 0
        self.total_ingested_records: int = 0
        self._load_persisted()

    def _save_persisted_unlocked(self) -> None:
        payload = {
            "spec_version": MBPACK_SPEC_VERSION,
            "registry_version": self.registry_version,
            "entries": self._entries,
        }
        tmp = self.registry_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        _fsync_path(tmp)
        os.replace(str(tmp), str(self.registry_path))

    def _load_persisted(self) -> None:
        if not self.registry_path.exists():
            return
        try:
            raw = json.loads(self.registry_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return
            self.registry_version = int(raw.get("registry_version", 1))
            entries = raw.get("entries") or {}
            if not isinstance(entries, dict):
                return
            for pid, meta in entries.items():
                if not isinstance(meta, dict) or not meta.get("path"):
                    continue
                try:
                    self.mount(
                        meta["path"],
                        enabled=bool(meta.get("enabled", True)),
                        persist=False,
                    )
                except Exception as exc:
                    logger.warning("Skipping persisted MBPack %s on startup: %s", pid, exc)
        except Exception as exc:
            logger.warning("Failed to load MBPack registry.json: %s", exc)

    def mount(
        self,
        pack_dir: Union[str, Path],
        *,
        enabled: bool = True,
        expected_encoder_id: Optional[str] = None,
        persist: bool = True,
    ) -> Dict[str, Any]:
        """Audit cryptographic & SQLite invariants BEFORE opening and mounting a `.mbpack`."""
        audit = audit_mbpack(pack_dir, expected_encoder_id=expected_encoder_id)
        if not audit["ok"]:
            raise ValueError(f"MBPack mount rejected by audit: {'; '.join(audit['errors'])}")
        root = Path(audit["path"])
        manifest = audit["manifest"]
        pack_id = str(manifest["pack_id"])
        vstats = audit.get("verified_file_stats") or {}

        conn = _open_readonly_immutable_sqlite(
            root / "vault.sqlite",
            expected_stat=vstats.get("vault.sqlite"),
        )
        vec_reader: Optional[VectorsSQ8Reader] = None
        bq1_reader: Optional[VectorsBQ1Reader] = None
        bloom_filter: Optional[PackBloomFilter] = None
        harness = ""
        try:
            bloom_path = root / "route.bloom"
            if bloom_path.exists():
                bloom_filter = PackBloomFilter.load(bloom_path, expected_stat=vstats.get("route.bloom"))
            vec_path = root / "vectors.sq8"
            if vec_path.exists():
                vec_reader = VectorsSQ8Reader(
                    vec_path,
                    expected_encoder_id=expected_encoder_id or str(manifest.get("encoder_id") or "") or None,
                    expected_stat=vstats.get("vectors.sq8"),
                )
            bq1_path = root / "vectors.bq1"
            if bq1_path.exists():
                bq1_reader = VectorsBQ1Reader(
                    bq1_path,
                    expected_encoder_id=expected_encoder_id or str(manifest.get("encoder_id") or "") or None,
                    expected_stat=vstats.get("vectors.bq1"),
                )
            hp = root / "harness_prompt.md"
            if hp.exists():
                if "harness_prompt.md" in vstats:
                    st_hp = os.lstat(str(hp))
                    if (st_hp.st_dev, st_hp.st_ino, st_hp.st_size, st_hp.st_mtime_ns) != vstats["harness_prompt.md"]:
                        raise ValueError("TOCTOU violation: harness_prompt.md changed between audit and open")
                harness = _read_file_bounded_nofollow(hp, MAX_MANIFEST_BYTES).decode("utf-8", errors="replace")
        except Exception:
            conn.close()
            if vec_reader is not None:
                vec_reader.close()
            if bq1_reader is not None:
                bq1_reader.close()
            raise

        handle = MountedMBPack(
            pack_dir=root,
            manifest=manifest,
            conn=conn,
            vec_reader=vec_reader,
            harness_prompt=harness,
            enabled=bool(enabled),
            bloom_filter=bloom_filter,
            bq1_reader=bq1_reader,
        )
        old_handle: Optional[MountedMBPack] = None
        with self._lock:
            old_handle = self._mounted.get(pack_id)
            self._mounted[pack_id] = handle
            self._entries[pack_id] = {
                "pack_id": pack_id,
                "path": str(root),
                "enabled": bool(enabled),
                "mounted_at": int(time.time()),
            }
            self.registry_version += 1
            if persist:
                self._save_persisted_unlocked()
        if old_handle is not None:
            # Clean up superseded managed generation dir ONLY after old handle refcount drops to 0 (Windows + SIGBUS safe!)
            if (
                old_handle.pack_dir != root
                and old_handle.pack_dir.parent == self.packs_dir
                and ".gen_" in old_handle.pack_dir.name
            ):
                old_handle._cleanup_dir_on_close = True
            old_handle.mark_closing()

        return {
            "status": "mounted",
            "pack_id": pack_id,
            "path": str(root),
            "enabled": bool(enabled),
            "manifest": manifest,
            "stats": audit["stats"],
            "vectors": audit["vectors"],
        }

    def unmount(self, pack_id: str) -> bool:
        pid = (pack_id or "").strip().lower()
        old: Optional[MountedMBPack] = None
        with self._lock:
            old = self._mounted.pop(pid, None)
            existed = self._entries.pop(pid, None) is not None or old is not None
            if existed:
                self.registry_version += 1
                self._save_persisted_unlocked()
        if old is not None:
            old.mark_closing()
        return existed

    def list_packs(self, redact_paths: bool = False) -> Dict[str, Any]:
        now_m = time.monotonic()
        with self._lock:
            packs: List[Dict[str, Any]] = []
            for pid, h in sorted(self._mounted.items()):
                cb_open = h.circuit_open_until > now_m
                item: Dict[str, Any] = {
                    "pack_id": pid,
                    "name": str(h.manifest.get("name") or pid),
                    "version": str(h.manifest.get("version") or "1.0.0"),
                    "domain": h.domain,
                    "enabled": h.enabled,
                    "shard_id": h.shard_id,
                    "shard_count": h.shard_count,
                    "record_count": int(h.manifest.get("record_count", 0)),
                    "active_count": int(h.manifest.get("active_count", 0)),
                    "codec": str(h.manifest.get("codec") or "zlib"),
                    "guard_version": str(h.manifest.get("guard_version") or ""),
                    "has_vectors": h._vec_reader is not None,
                    "has_harness_prompt": bool(h.harness_prompt),
                    "circuit_state": "open" if cb_open else "closed",
                    "queries_served": h.queries_served,
                    "hits_returned": h.hits_returned,
                    "updated_at": int(h.manifest.get("updated_at", 0)),
                }
                if not redact_paths:
                    item["path"] = str(h.pack_dir)
                packs.append(item)
            return {
                "spec_version": MBPACK_SPEC_VERSION,
                "registry_version": self.registry_version,
                "total": len(packs),
                "enabled": sum(1 for p in packs if p["enabled"]),
                "total_queries": self.total_queries,
                "total_ingested_records": self.total_ingested_records,
                "pack_expert_neural": bool(self.pack_expert and self.pack_expert.available),
                "packs": packs,
            }

    def get_summary(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "spec_version": MBPACK_SPEC_VERSION,
                "registry_version": self.registry_version,
                "mounted_packs": len(self._mounted),
                "enabled_packs": sum(1 for h in self._mounted.values() if h.enabled),
                "total_queries": self.total_queries,
                "total_ingested_records": self.total_ingested_records,
                "pack_expert_neural": bool(self.pack_expert and self.pack_expert.available),
            }

    def ingest_records(
        self,
        pack_id: str,
        records: Sequence[MBPackRecord],
        *,
        domain: str = "general",
        name: str = "",
        auto_compact: bool = True,
        now_ts: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Ingest verified records into a managed pack under `<data_dir>/packs/` using cross-process flock & immutable generation dirs."""
        now = int(time.time()) if now_ts is None else int(now_ts)
        pid = (pack_id or "live_web_vault").strip().lower()
        if not VALID_PACK_ID_RE.match(pid):
            raise ValueError(f"Invalid pack_id: {pack_id!r}")
        lock_file = self.packs_dir / f".{pid}.ingest.lock"
        with _pack_write_lock(lock_file):
            with self._lock:
                cur_handle = self._mounted.get(pid)
                cur_path = cur_handle.pack_dir if cur_handle is not None else (self.packs_dir / f"{pid}.mbpack")
            next_gen = self.packs_dir / f"{pid}.gen_{now}_{secrets.token_hex(4)}.mbpack"

            normalized: List[MBPackRecord] = []
            for r in records:
                nr = r.normalize(now_ts=now)
                if self.pack_expert is not None and self.pack_expert.available:
                    pred = self.pack_expert.classify_record(nr.title, nr.body)
                    if not pred["admit"]:
                        continue
                    if not r.ttl_class:
                        nr.ttl_class = pred["ttl_class"]
                        prof = TTL_PROFILES.get(nr.ttl_class, TTL_PROFILES["evergreen_1y"])
                        nr.half_life_hours = float(prof["half_life_h"])
                        nr.valid_until = 0 if prof["ttl_s"] <= 0 else int(nr.observed_at + prof["ttl_s"])
                    if not r.domain:
                        nr.domain = pred["domain"]
                normalized.append(nr)

            if not cur_path.exists():
                builder = MBPackBuilder(
                    pack_id=pid,
                    name=name or f"ModelBank {pid} Vault",
                    domain=domain if domain in VALID_DOMAINS else "general",
                )
                for nr in normalized:
                    builder.add_record(nr, now_ts=now)
                builder.build(next_gen, now_ts=now)
                report: Dict[str, Any] = {
                    "status": "created",
                    "pack_id": pid,
                    "ingested": len(normalized),
                }
            else:
                if auto_compact:
                    report = compact_mbpack(cur_path, now_ts=now, extra_records=normalized, out_dir=next_gen)
                    report["ingested"] = len(normalized)
                else:
                    manifest, existing, harness = _load_all_records_from_pack(cur_path)
                    builder = MBPackBuilder(
                        pack_id=pid,
                        name=str(manifest.get("name") or pid),
                        domain=str(manifest.get("domain") or domain),
                        harness_prompt=harness,
                        created_at=int(manifest.get("created_at") or now),
                    )
                    for rec in existing + normalized:
                        builder.add_record(rec, now_ts=now)
                    builder.build(next_gen, now_ts=now)
                    report = {"status": "appended", "pack_id": pid, "ingested": len(normalized)}

            self.mount(next_gen, enabled=True, persist=True)
            with self._lock:
                self.total_ingested_records += len(normalized)
            return report

    def ingest_web_evidence(
        self,
        query: str,
        web_result: Any,
        pack_id: str = "live_web_vault",
        min_trust: float = 0.45,
        now_ts: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        """Automatically accumulate verified, poison-free live web evidence into a local temporal `.mbpack`."""
        if web_result is None:
            return None
        snippets = getattr(web_result, "snippets", None) or []
        if not snippets:
            return None
        now = int(time.time()) if now_ts is None else int(now_ts)
        recs: List[MBPackRecord] = []
        for sn in snippets:
            trust = float(getattr(sn, "trust_score", 0.5))
            if trust < float(min_trust):
                continue
            title = str(getattr(sn, "title", "") or query[:100]).strip()
            body = str(getattr(sn, "snippet", "") or "").strip()
            url = str(getattr(sn, "url", "") or "").strip()
            domain_host = str(getattr(sn, "domain", "") or "").strip().lower()
            if not body:
                continue
            recs.append(
                MBPackRecord(
                    title=title,
                    body=body,
                    source_url=url,
                    source_domain=domain_host,
                    trust_score=trust,
                    observed_at=now,
                    webguard_clean=True,
                    webguard_score=0.02,
                    guard_version="webguard-global-1.1.0",
                )
            )
        if not recs:
            return None
        return self.ingest_records(
            pack_id=pack_id,
            records=recs,
            name="ModelBank Live Web Knowledge Vault",
            auto_compact=True,
            now_ts=now,
        )

    def compact_pack(
        self,
        pack_id: str,
        *,
        drop_all_expired: bool = False,
        now_ts: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Run SIGBUS-safe atomic compaction on a mounted pack using flock & generation handoff."""
        now = int(time.time()) if now_ts is None else int(now_ts)
        pid = (pack_id or "").strip().lower()
        lock_file = self.packs_dir / f".{pid}.ingest.lock"
        with _pack_write_lock(lock_file):
            with self._lock:
                handle = self._mounted.get(pid)
                if handle is None:
                    raise KeyError(f"MBPack not mounted: {pid}")
                pack_dir = handle.pack_dir
                enabled = handle.enabled
            if pack_dir.resolve().parent == self.packs_dir.resolve():
                next_gen = self.packs_dir / f"{pid}.gen_{now}_{secrets.token_hex(4)}.mbpack"
                report = compact_mbpack(pack_dir, now_ts=now, drop_all_expired=drop_all_expired, out_dir=next_gen)
                self.mount(next_gen, enabled=enabled, persist=True)
            else:
                report = compact_mbpack(pack_dir, now_ts=now, drop_all_expired=drop_all_expired)
                self.mount(pack_dir, enabled=enabled, persist=True)
            return report

    def query(
        self,
        text: str,
        *,
        top_k: int = 6,
        domain: Optional[str] = None,
        pack_ids: Optional[Sequence[str]] = None,
        include_expired: bool = False,
        min_trust: float = 0.0,
        max_webguard_risk: float = 0.50,
        query_vector: Optional[Sequence[float]] = None,
        now_ts: Optional[int] = None,
    ) -> MBPackQueryResult:
        """Query mounted cluster shards with per-shard circuit breakers, RRF fusion, and canonical dedup."""
        t0 = time.perf_counter()
        now_m = time.monotonic()
        now = int(time.time()) if now_ts is None else int(now_ts)
        want_ids = {p.strip().lower() for p in pack_ids if p.strip()} if pack_ids else None

        active_handles: List[MountedMBPack] = []
        shards_failed: List[str] = []
        with self._lock:
            self.total_queries += 1
            for pid, h in self._mounted.items():
                if not h.enabled:
                    continue
                if want_ids is not None and pid not in want_ids:
                    continue
                if h.circuit_open_until > now_m:
                    shards_failed.append(f"{pid}:circuit_open")
                    continue
                if h.acquire():
                    active_handles.append(h)

        # Stage-0 sub-millisecond Bloom prefilter + Partial-hit RRF across shards + canonical_key dedup
        rrf_scores: Dict[str, float] = {}
        best_by_ck: Dict[str, MBPackHit] = {}
        shards_queried = 0
        packs_bloom_skipped = 0
        k_rrf = 60.0
        q_toks_gate = tokenize_multilingual(text)

        for h in active_handles:
            try:
                if (
                    q_toks_gate
                    and query_vector is None
                    and h._bloom_filter is not None
                    and not h._bloom_filter.might_contain_any(q_toks_gate)
                ):
                    packs_bloom_skipped += 1
                    continue
                shards_queried += 1
                hits = h.query(
                    text,
                    top_k=max(6, int(top_k) * 2),
                    domain=domain,
                    include_expired=include_expired,
                    min_trust=min_trust,
                    max_webguard_risk=max_webguard_risk,
                    query_vector=query_vector,
                    now_ts=now,
                )
                with h._lock:
                    h.consecutive_failures = 0
                    h.circuit_open_until = 0.0
                for rank_idx, hit in enumerate(hits, 1):
                    ck = hit.canonical_key
                    rrf_boost = 1.0 / (k_rrf + rank_idx)
                    rrf_scores[ck] = rrf_scores.get(ck, 0.0) + rrf_boost
                    prev = best_by_ck.get(ck)
                    if prev is None or (hit.score, hit.trust_score, hit.observed_at) > (
                        prev.score,
                        prev.trust_score,
                        prev.observed_at,
                    ):
                        best_by_ck[ck] = hit
            except Exception as exc:
                shards_failed.append(f"{h.pack_id}:{type(exc).__name__}")
                with h._lock:
                    h.consecutive_failures += 1
                    if h.consecutive_failures >= self.cb_failure_threshold:
                        h.circuit_open_until = time.monotonic() + self.cb_cooldown_s
            finally:
                h.release()

        fused: List[MBPackHit] = []
        for ck, hit in best_by_ck.items():
            # Blend shard RRF consensus with local freshness * trust score
            hit.score = round(hit.score + 8.0 * rrf_scores.get(ck, 0.0), 6)
            fused.append(hit)
        fused.sort(key=lambda x: x.score, reverse=True)

        # Stage-2 Zero-VectorDB Cross-Encoder Reranking when PackExpert-Global ONNX is attached
        if self.pack_expert is not None and self.pack_expert.available and len(fused) > 1:
            rerank_cap = min(len(fused), max(8, int(top_k) * 2), 16)
            cands = fused[:rerank_cap]
            try:
                ev_texts = [f"{h.title}\n{h.body[:1200]}" for h in cands]
                probs = self.pack_expert.rerank_evidence(text, ev_texts)
                if len(probs) == len(cands):
                    for h, p in zip(cands, probs):
                        # Blend neural cross-encoder probability with Stage-1 lexical + freshness score
                        h.score = round(float(h.score) * 0.35 + float(p) * 10.0 * max(0.35, float(h.freshness)), 6)
                    cands.sort(key=lambda x: x.score, reverse=True)
                    fused = cands + fused[rerank_cap:]
            except Exception as exc:
                logger.debug("PackExpert Stage-2 rerank skipped: %s", exc)

        final_hits = fused[: max(1, int(top_k))]

        evidence_xml = format_mbpack_evidence_xml(final_hits)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return MBPackQueryResult(
            query=text,
            hits=final_hits,
            shards_queried=shards_queried,
            shards_failed=shards_failed,
            degraded=bool(shards_failed),
            elapsed_ms=elapsed_ms,
            evidence_xml=evidence_xml,
            packs_bloom_skipped=packs_bloom_skipped,
        )

    def close(self) -> None:
        with self._lock:
            handles = list(self._mounted.values())
            self._mounted.clear()
        for h in handles:
            h.mark_closing()


def format_mbpack_evidence_xml(hits: Sequence[MBPackHit], max_body_chars: int = 900) -> str:
    """Format verified `.mbpack` hits as HTML/XML-escaped fenced untrusted-data XML for LLM grounding."""
    if not hits:
        return ""
    esc = lambda s: html.escape(str(s or ""), quote=True)
    lines = ["<mbpack_evidence>"]
    for i, h in enumerate(hits, 1):
        lines.append(
            f'  <record id="{i}" pack="{esc(h.pack_id)}" domain="{esc(h.domain)}" '
            f'ttl="{esc(h.ttl_class)}" trust="{h.trust_score:.2f}" freshness="{h.freshness:.2f}" '
            f'observed_at="{int(h.observed_at)}" source="{esc(h.source_domain or "local")}">'
        )
        lines.append(f"    <title>{esc(h.title)}</title>")
        lines.append(f"    <content>{esc(h.body[:max_body_chars])}</content>")
        lines.append("  </record>")
    lines.append("</mbpack_evidence>")
    return "\n".join(lines)
