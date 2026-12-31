# `.mbpack` v1.0 — ModelBank Open Knowledge & Skill Cartridge Standard
# `.mbpack` v1.0 — ModelBank 开放式便携知识与技能卡带标准

**Version:** `1.0.0`  
**License:** Apache-2.0 (`ModelBank AI`, <https://modelbank.ai>)  
**Status:** Production Reference Standard (`ModelBank Engine v2.0+`)

---

## 1. Vision & Why `.mbpack` Exists / 设计初衷

A fast **3B-active MoE core** (such as `Qwen4-35B-A3B-ModelBank`, 35B total / 3B active) can run locally on consumer hardware (4 GB–24 GB VRAM or Unified RAM) at 50–160+ tok/s. Frontier 500B+ models win largely through memorized encyclopedic facts and domain coverage—both of which become stale after pretraining cutoff and waste massive VRAM.

`.mbpack` separates **reasoning weights (3B active in VRAM)** from **hot-pluggable, time-aware, cryptographically verified knowledge & skills (on NVMe / cluster shards)**:

1. **Zero-Dependency Portable Format**: Any developer can build, share, sign, audit, and mount `.mbpack` vaults using pure Python 3.9+ stdlib (`sqlite3` + `zlib` + `hashlib`), with zero mandatory third-party packages.
2. **Temporal Knowledge Lifecycle (LSM-Style Compaction)**: Live web evidence verified by `ModelBank WebGuard` is continuously ingested with explicit time-to-live classes (`volatile_5m` → `immutable_perm`). Atomic LSM-style compaction expires stale ephemeral noise, preserves versioned history via `superseded_by`, and prevents low-trust sources from hijacking authoritative facts.
3. **Hardened Against Poisoning & Filesystem Attacks**: Every mounted `.mbpack` passes SHA-256 tree verification *before* SQLite or adapters are opened, enforces `immutable=1` + `PRAGMA trusted_schema=OFF` + `sqlite_master` trigger/virtual-table audits, caps chunk decompression at 1 MiB (zip-bomb defense), and re-verifies `webguard_clean` + `valid_until > now` at query time.
4. **Cluster-Sharded & Horizontally Scalable**: `.mbpack` shards carry deterministic `shard_id` / `shard_count` / `canonical_key` hashing metadata and route through per-shard circuit breakers with partial-hit Reciprocal Rank Fusion (RRF).

---

## 2. Directory Layout / 目录结构

A `.mbpack` cartridge is a self-contained directory (or `.mbpack.tar.gz` bundle extracted into a directory) named `<pack_id>.mbpack/`:

```text
<pack_id>.mbpack/
├── manifest.json           # Mandatory (<= 1 MiB): schema, temporal policy, shard info, sha256_tree
├── vault.sqlite            # Mandatory: finalized read-only SQLite (DELETE journal, FTS5 CJK-bigram index)
├── vectors.sq8             # Optional: MBSQ v1 scalar-quantized int8 embeddings with encoder_id_hash
├── harness_prompt.md       # Optional: domain reasoning / formatting skill instructions
└── adapter.safetensors     # Optional: unmerged orthogonal LoRA / skill adapter (verified before load)
```

> **Finalization Invariant:** Before hashing `vault.sqlite`, builders MUST execute `VACUUM`, `PRAGMA wal_checkpoint(TRUNCATE)`, and `PRAGMA journal_mode=DELETE`. Zero `-wal` or `-shm` sidecar files may exist inside a finalized `.mbpack`.

---

## 3. `manifest.json` Schema

Maximum file size: **1,048,576 bytes (1 MiB)**.

```json
{
  "spec_version": "1.0",
  "pack_id": "ai_releases_2026",
  "name": "AI Releases & Frameworks Vault",
  "version": "1.0.0",
  "domain": "ai_ml",
  "description": "Verified open-source AI release notes and benchmarks",
  "license": "Apache-2.0",
  "author": "ModelBank AI",
  "created_at": 1767225600,
  "updated_at": 1767225600,
  "codec": "zlib",
  "shard_id": 0,
  "shard_count": 1,
  "sharding_scheme": "blake2s_canonical_key_mod_n",
  "encoder_id": "",
  "encoder_id_hash": "",
  "guard_version": "webguard-global-1.1.0",
  "record_count": 1240,
  "active_count": 1185,
  "sha256_tree": {
    "vault.sqlite": "<hex-sha256>"
  }
}
```

---

## 4. Temporal TTL Taxonomy / 时间衰减分层

Every record in `vault.sqlite` carries explicit temporal metadata (`observed_at`, `valid_until`, `ttl_class`, `half_life_hours`):

| `ttl_class` | Default TTL | Ranking Half-Life | Intended Knowledge Type |
|---|---:|---:|---|
| `volatile_5m` | 5 minutes | 0.08 h | Stock quotes, live weather, live sports scores, active outages |
| `breaking_6h` | 6 hours | 6.0 h | Breaking news, active CVE advisories, release day updates |
| `daily_24h` | 24 hours | 24.0 h | Daily market/tech summaries, trending repos, short-lived benchmarks |
| `monthly_30d` | 30 days | 360.0 h | Library minor versions, model leaderboards, API changelogs |
| `evergreen_1y` | 365 days | 4,380.0 h | RFCs, framework guides, papers, hardware specs, medical/legal standards |
| `immutable_perm` | Never expires (`valid_until = 0`) | Infinite | Mathematical theorems, algorithms, historical dates, canonical definitions |

At query time, non-immutable records MUST satisfy `valid_until == 0 OR valid_until > now_ts` (unless `include_expired=True` is explicitly requested for historical auditing). Active records are scored with smooth exponential freshness decay:

$$\text{freshness}(t) = 0.35 + 0.65 \cdot 2^{-\frac{\max(0,\, t_{\text{now}} - t_{\text{obs}})}{H}}$$

---

## 5. Binary & Compression Contracts / 二进制与压缩契约

### 5.1 Chunk Body Codec Prefix (Zip-Bomb Protected)
Every `body_blob` stored in `vault.sqlite` starts with a **1-byte codec tag**:
- `0x00`: Raw UTF-8 bytes
- `0x01`: `zlib` compressed UTF-8 (**default** for 100% stdlib portability)
- `0x02`: `zstd` compressed UTF-8 (optional when `zstandard` is installed)

Readers MUST enforce a hard decompressed limit of **`1,048,576 bytes` (1 MiB)** per chunk using streaming bounded decompression (`zlib.decompressobj().decompress(payload, max_bytes + 1)`), rejecting any blob that exceeds the cap.

### 5.2 `vectors.sq8` (`MBSQ` v1) Binary Header
Little-endian fixed **32-byte header** followed by `count` records of `(dim bytes int8 + 4 bytes float32 per-vector scale)`:

| Offset | Size | Type | Meaning |
|---:|---:|---|---|
| `0` | 4 B | `bytes` | Magic bytes `b"MBSQ"` |
| `4` | 2 B | `uint16` | Format version (`1`) |
| `6` | 2 B | `uint16` | Scale mode (`1` = symmetric per-vector float32 `max_abs / 127.0`) |
| `8` | 4 B | `uint32` | Vector dimension `dim` |
| `12` | 4 B | `uint32` | Vector count `count` |
| `16` | 16 B | `bytes` | First 16 bytes of `SHA-256(encoder_id.encode("utf-8"))` |

Mount validators MUST assert `file_size == 32 + count * (dim + 4)` and exact `encoder_id_hash` equality before querying vectors.

---

## 6. Security, Compaction & Anti-Hijack Rules / 安全与压缩规范

1. **Path & Symlink Jail**: Reject symlinks (`os.path.islink` / `O_NOFOLLOW`), `..`, NUL bytes, and UNC paths on mount/audit.
2. **Verify Before Open**: Compute and compare `sha256_tree` for every listed file *before* opening `vault.sqlite`, `vectors.sq8`, or any adapter.
3. **Read-Only Immutable SQLite**: Open with `uri=True` (`file:<path>?mode=ro&immutable=1`) and execute `PRAGMA trusted_schema=OFF;`. Inspect `sqlite_master` and reject any pack containing `trigger` objects or `virtual` tables other than `chunks_fts` (`USING fts5`).
4. **CJK-Bigram FTS5 Indexing**: Populate `chunks_fts.fts_tokens` via `tokenize_multilingual` (ASCII words + CJK unigrams + CJK bigrams) so Chinese, Japanese, Korean, and multilingual queries achieve high BM25 recall without external tokenizers.
5. **Trust-Monotonic, Version-Guarded Compaction**:
   - **Never overwrite a mounted pack in place (`SIGBUS`-safe)**: write to a sibling `.tmp_<pid>_<nonce>` directory -> finalize SQLite -> `PRAGMA integrity_check` -> recompute `sha256_tree` -> `fsync` -> atomic swap -> swap live registry handle cleanly.
   - **Version-Guarded SimHash Dedup**: Extract numeric/version tokens (`v1.2.3`, `CUDA 12.8`, `RFC 9562`, years, etc.); NEVER SimHash-merge two records whose version tokens differ.
   - **Trust-Monotonic Superseding**: On `canonical_key` conflict, a newer record supersedes an older active record ONLY when `new.trust_score >= old.trust_score - 0.08` OR when backed by `>= 2` distinct corroborating domains; otherwise the newcomer is preserved as `status = "disputed_variant"` and cannot silently erase the higher-trust fact.
6. **Query-Time Safety Re-Check**: Every query filters `status = 'active'`, `webguard_clean = 1`, `webguard_score <= max_risk`, and `(valid_until = 0 OR valid_until > now_ts)` at read time.

---

## 7. CLI & HTTP API Reference / 命令行与接口

```bash
# Build a portable .mbpack from a folder of docs/code/JSONL
modelbank pack build --src ./my_docs --out ./ai_docs.mbpack --pack-id ai_docs --domain ai_ml

# Audit SHA-256 tree, SQLite schema safety, MBSQ vectors, and temporal health
modelbank pack audit ./ai_docs.mbpack

# Mount into local ModelBank Engine
modelbank pack mount ./ai_docs.mbpack --data-dir ./modelbank_data

# Query mounted cluster shards with temporal decay + CJK FTS5 + RRF
modelbank pack query "Qwen4 35B MoE" --data-dir ./modelbank_data --top-k 5

# Run SIGBUS-safe LSM temporal compaction (drop expired volatile, resolve superseding)
modelbank pack compact ./ai_docs.mbpack
```

HTTP API (served by `ModelBank Engine` under `/v1/modelbank/packs`):
- `GET  /v1/modelbank/packs` — List mounted packs, shard circuit health, and telemetry
- `POST /v1/modelbank/packs/mount` — Audit & mount a verified `.mbpack` directory (admin-protected)
- `POST /v1/modelbank/packs/unmount` — Safely unmount a pack (admin-protected)
- `POST /v1/modelbank/packs/query` — Query mounted packs with temporal & trust filtering
- `POST /v1/modelbank/packs/ingest` — Ingest verified structured records into a managed pack (admin-protected)
- `POST /v1/modelbank/packs/compact` — Run atomic LSM temporal compaction on a managed pack (admin-protected)
- `POST /v1/modelbank/packs/audit` — Run full cryptographic & schema audit on a pack
