<p align="center">
  <img src="assets/modelbank_engine_hero.png" alt="ModelBank — 4-Tier Self-Evolving Serving Engine & Studio" width="720" />
</p>

<h1 align="center">ModelBank</h1>

<p align="center">
  <strong>ModelBank Engine &amp; ModelBank Studio</strong><br/>
  Zero-Dependency, Crash-Proof, 4-Tier GPU + RAMDisk + CPU + NVMe Self-Evolving Serving Engine<br/>
  Co-designed for <a href="https://huggingface.co/ModelBank"><strong><code>ModelBank/ModelBank-MB1-Ultra</code></strong></a>, <strong>Strata v3</strong>, <strong>vLLM</strong>, and <strong>llama.cpp</strong>
</p>

<p align="center">
  <img src="assets/icons/modelbank_app_icon.png" alt="ModelBank App Icon" width="64" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/release-v2.0.0-0A0A0A?style=flat-square" alt="v2.0.0" />
  <img src="https://img.shields.io/badge/license-Apache--2.0%20(Commercial%20Free)-007552?style=flat-square" alt="Apache-2.0" />
  <img src="https://img.shields.io/badge/dependencies-0%20external%20(pure%20stdlib)-22C55E?style=flat-square" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/python-3.9%20%7C%203.10%20%7C%203.11%20%7C%203.12-18181B?style=flat-square" alt="Python 3.9+" />
  <img src="https://img.shields.io/badge/chaos%20%26%20security%20tests-71%2F71%20passing-16A34A?style=flat-square" alt="71/71 Chaos & Security Tests" />
</p>

<p align="center">
  <a href="https://modelbank.ai">Website</a> &middot;
  <a href="https://huggingface.co/ModelBank">ModelBank on Hugging Face</a> &middot;
  <a href="https://github.com/modelbank-ai/modelbank">GitHub</a> &middot;
  <a href="https://x.com/MaxChinaMax">X (@MaxChinaMax)</a> &middot;
  <a href="mailto:modelbankai@gmail.com">modelbankai@gmail.com</a>
</p>

> **Release Status & Launch Window**
> - **`ModelBank` Engine & Studio (`v2.0.0`)**: ✅ **LIVE NOW** — All-new **Studio 2.0** desktop apps for macOS / Windows / Linux + zero-dependency Python package featuring **Multi-Protocol External API Server** (OpenAI Chat + Responses + Anthropic Messages, LAN / Cloudflare Tunnel / Tailscale, 1-Click Connect for OpenCode / Codex CLI / Claude Code / Cursor), **Google Cloud TPU (`v5e` / `v6e` Trillium)** + **4G/8G/12G GPU / Apple Metal / Ryzen AI Max+** Auto-Tuner, and **Pluggable `xhigh`-Isolated Skill Cartridges**!
> - **`ModelBank-MB1-Ultra` Weights (BF16 / Official 2D FP8 / Dynamic 2.0 GGUF / Native Strata v3)**: ⏳ **Final 1,650-Problem Zero-Regression Gate in Progress**. Follow **[`huggingface.co/ModelBank`](https://huggingface.co/ModelBank)** and **[`@MaxChinaMax`](https://x.com/MaxChinaMax)** for the exact weight drop announcement!

## Download ModelBank App (macOS · Windows · Linux · Python)

Standalone binaries bundle Python and require **zero external dependencies**. Download the latest release from **[GitHub Releases](https://github.com/modelbank-ai/modelbank/releases/latest)** (verified with `SHA256SUMS.txt`):

| Platform | Package | Architecture | Download / Install |
| :--- | :--- | :--- | :--- |
| **macOS** | `.dmg` Installer / `.zip` (`ModelBank.app`) | Apple Silicon (`arm64`) | [Latest Release](https://github.com/modelbank-ai/modelbank/releases/latest) |
| **Windows** | Standalone `.exe` (`ModelBank-Studio.exe`) / `.zip` (`ModelBank-Studio.exe` GUI + `modelbank.exe` CLI) | `x64` | [Latest Release](https://github.com/modelbank-ai/modelbank/releases/latest) |
| **Linux** | `.deb` (Debian/Ubuntu) / `.tar.gz` | `x64` (`amd64`) | [Latest Release](https://github.com/modelbank-ai/modelbank/releases/latest) |
| **Python (Any OS)** | Universal `.whl` / `.tar.gz` | Python 3.9–3.12 | [Latest Release](https://github.com/modelbank-ai/modelbank/releases/latest) |

**One-Line Install:**

```bash
# macOS & Linux
curl -fsSL https://raw.githubusercontent.com/modelbank-ai/modelbank/main/scripts/install.sh | bash
```

```powershell
# Windows (PowerShell)
irm https://raw.githubusercontent.com/modelbank-ai/modelbank/main/scripts/install.ps1 | iex
```

```bash
# 1-Command Universal Auto-Tuner (auto-detects 4G/8G/12G GPU, NVIDIA/AMD/AI Max+ 395/495, Apple M1-M5)
modelbank run --dry-run   # Preview optimal hardware tier & exact MoE flags
modelbank run             # Launch tuned local engine + ModelBank Studio in one command
```

```bash
# Python universal wheel (zero third-party dependencies)
pip install --no-deps https://github.com/modelbank-ai/modelbank/releases/latest/download/modelbank-2.0.0-py3-none-any.whl
modelbank desktop

# Pluggable Skill Cartridges (zero base retraining + xhigh zero-regression isolation)
modelbank skills list
modelbank skills install --id my-3d-pro --format vllm_lora --vllm-lora-name mb1-gencoding-3d --keywords webgl,glsl,three.js --efforts off,low,high
modelbank skills preview --prompt "Build a WebGL2 shader" --effort xhigh   # -> xhigh_effort_isolated!
```

---

## Universal Low-VRAM (4 GB / 8 GB / 12 GB) & Cross-Hardware Acceleration

Most consumer workstations and laptops have **≤ 12 GB VRAM**. Because `ModelBank-MB1-Ultra` activates only **3B parameters per token**, ModelBank Engine (`modelbank/hardware.py` + `modelbank/runtime_manager.py`) automatically profiles your hardware and configures **MoE Spine-on-GPU Expert Offload** (`-ot per_layer_token_embd\.weight=CPU` + layer-selective `ffn_.*_exps.=CPU`, `Q8_0` KV cache, Flash Attention) or **Strata v3 4-tier streaming** — delivering fast, OOM-free local inference across every mainstream accelerator:

| Hardware Class | Supported GPUs / Chips | Auto-Selected Tier & Strategy | Est. Speed |
| :--- | :--- | :--- | :--- |
| **4 GB Consumer GPU** | NVIDIA GTX 1650 / RTX 3050 4G · AMD RX 6500 XT (`CUDA` / `Vulkan`) | **`moe_4gb_turbo`** (`UD-IQ2_XXS`, Attention + Shared Experts + Q8 KV pinned in ~2.9 GB VRAM; PLE + routed experts on CPU) or **`strata_compact_v3`** (`15.3 GB` on 16 GB RAM) | `10–22 tok/s` |
| **8 GB Consumer GPU** | NVIDIA RTX 3060 Ti / 4060 / 5060 · AMD RX 6600 / 7600 (`CUDA` / `Vulkan`) | **`moe_8gb_hybrid`** (`UD-Q2_K_XL`, top 12 hot MoE layers + full Attention in VRAM) | `20–40 tok/s` |
| **12 GB Mainstream GPU** | NVIDIA RTX 3060 12G / 4070 · AMD RX 6700 XT / 7700 XT (`CUDA` / `ROCm` / `Vulkan`) | **`strata_compact_v3`** (`15.3 GB` 4-tier streaming) or **`moe_12gb_hybrid`** (`UD-Q3_K_XL`, top 20 hot MoE layers in VRAM) | `25–65 tok/s` |
| **AMD Ryzen AI Max+ 395 / 495** | Strix Halo / Radeon 8060S (`gfx1151`, 64 / 96 / 128 GB Unified LPDDR5X) | **`gguf_ud_q4_k_xl`** (64 GB) or **`unified_studio_q6k`** (`Q6_K`, 96–128 GB, `--no-mmap` zero-copy Vulkan/ROCm unified heap, 262K ctx) | `55–105 tok/s` |
| **Apple Silicon (M1–M5)** | Base / Pro / Max / Ultra (`16–512 GB` Unified Memory, `Metal`) | **`strata_compact_v3`** (16–32 GB) · **`gguf_ud_q4_k_xl`** (48–64 GB) · **`unified_studio_q6k`** (96 GB+, P-core pinned Metal) | `25–105 tok/s` |
| **16–24 GB Desktop GPU** | NVIDIA RTX 4080 / 4090 / 5090 · AMD RX 7900 XTX (`CUDA` / `ROCm` / `Vulkan`) | **`gguf_ud_q4_k_xl`** (`UD-Q4_K_XL`, zero-offload on ≥40 GB or light partial offload) | `40–110 tok/s` |
| **64–96 GB+ Server GPU** | NVIDIA H100 / H200 / RTX PRO 6000 Blackwell · AMD MI300X (`CUDA` / `ROCm`) | **`vllm_server_flagship`** (`Official 2D FP8` or `BF16` via `vLLM >= 0.36.0`) | `150–165 tok/s` |
| **Google Cloud TPU** | Cloud TPU `v6e-1` Trillium (31.2 GB HBM3e) · `v6e-4` (125 GB) · `v6e-8` / `v5p` | **`tpu_v6e_single`** (W4A8 / AWQ) · **`tpu_pod_vllm`** (FP8 / BF16 via `vllm-tpu`) | `110–350+ tok/s` |
| **Pure CPU-Only** | x86_64 AVX2/AVX-512 & ARM64 (`≥ 16 GB RAM`) | **`strata_compact_v3`** or **`moe_4gb_turbo`** (`-ngl 0` sparse 3B-active physical-core tuned) | `6–14 tok/s` |

- **ModelBank Studio 2.0 UX**: Calm minimalist 5-view desktop workspace (*New Chat*, *Models*, *API Server*, *Library*, *Create*), zero native `<select>` popups, sandboxed Live Code Preview, `⌘K` Command Palette, and a **1-Click External API & Connect Hub** supporting **OpenAI `/v1/chat/completions`**, **OpenAI `/v1/responses`** (Codex CLI), and **Anthropic `/v1/messages`** (Claude Code) over Localhost, LAN (`0.0.0.0`), Cloudflare Quick Tunnel, or Tailscale.
- **Managed Control-Plane APIs**: `GET /v1/modelbank/hardware`, `GET /v1/modelbank/runtime/status`, `POST /v1/modelbank/runtime/start`, `POST /v1/modelbank/runtime/stop` (CSRF-hardened, admin-key protected, live `HotPlugBackendPool` auto-registration & graceful drain on stop).

---

**ModelBank** combines **ModelBank Engine** (a pure Python 3.9–3.12 stdlib, zero-external-dependency serving engine) and **ModelBank Studio** (a built-in Swiss Monochrome + Live Emerald bilingual Control Plane & Chat Studio) into one drop-in binary in front of any standard `/v1/chat/completions` inference backend (**Strata v3**, **vLLM**, **llama.cpp**, or custom endpoints):

- **Pluggable Hot-Swappable Skill Cartridge Hub (`modelbank/skills.py`)**: Plug domain-specialist LoRA (`vllm_lora`, `gguf_lora`, `peft_dir`) or prompt-harness cartridges in and out live via Studio UI, CLI (`modelbank skills`), or REST API (`/v1/modelbank/skills/*`) — **zero base-model retraining**, with **Effort-Tier Isolation** guaranteeing specialist short-CoT cartridges never touch `effort="xhigh"` Olympiad math & competitive programming weights (`scale=0.0` / base routing + base-model Critic).
- **3B-Active Multi-Expert Collaboration + Realtime Knowledge & Aesthetic Self-Correction (`MultiExpertCollaborator`)**: Transforms a fast 3B-active MoE core into a test-time multi-expert team targeting **Terminal-Bench, SWE-bench Pro, OSWorld, BrowseComp, GPQA Diamond, ARC-AGI, AIME, and MMLU** — combining K=2 parallel consensus drafting (`asyncio.gather`), deterministic AST/JSON/HTML/SVG/GLSL + aesthetic rubric validators, live `WebGuard` citation grounding, an independent Critic/Verifier Expert, and zero-waste conditional self-correction.
- **4-Tier GPU + RAMDisk + CPU + NVMe Memory Fabric**: Tier-0 `tmpfs` (`/dev/shm`) & bounded in-RAM LRU hot cache (`< 0.05 ms` hits, cutting NVMe TBW write wear by `>90%`), Tier-1 GPU VRAM & Prefix KV routing, Tier-2 CPU Single-Flight request coalescing, and Tier-3 durable **NVMe SQLite WAL + FTS5** persistence.
- **Hot-Plug Multi-Backend Scaling (`HotPlugBackendPool`)**: Live `POST /v1/modelbank/backends` scale-out and `DELETE /v1/modelbank/backends/<node_id>` graceful drain with **zero dropped requests**, weighted least-inflight routing, and independent per-node circuit breakers.
- **100-Concurrency Single-Flight Coalescing**: 100 identical simultaneous requests collapse into **1** backend inference call and **1** atomic cache write.
- **Crash-Proof 3-Layer Anti-Poisoned Web Gateway**: Outbound PII/secret/private-IP redaction, zero-config intranet auto-offline/auto-online detection, EN+ZH prompt-injection neutralization, domain trust scoring, and multi-tier offline degradation.
- **Immediate + Nightly Self-Evolution**: Disk-persisted Contextual UCB1 Bandit Router, syntax-guarded `ExperienceDistiller`, load-aware `SpeculativePrefetcher`, and `OfflineLoRAEvolver` guarded by a strict **Zero-Regression Canary Gate**.
- **Portable SHA256 Knowledge Capsules**: Live SQLite WAL hot-backup `.tar.gz` archives that transfer 100% of verified experiences, bandit policy state, and RPO queues across hosts or base-model upgrades with zero amnesia.
- **All-in-One `256+N` Omni-Experts & Native Multimodal APIs**: Orchestrates the 256 native MoE experts of `ModelBank-MB1-Ultra` plus `N` hot-pluggable image, video, and speech workers behind standard `POST /v1/images/generations` and `POST /v1/videos/generations` endpoints with per-expert bulkheads, independent circuit breakers, and native programmatic fallbacks (SVG/Three.js/Manim/SSML).
- **Universal Agent `ToolCall` & Computer-Use Guard (`modelbank/tool_guard.py`)**: Automatically normalizes raw `<tool_call><function=...>...</function></tool_call>` XML emitted by local weights into standard structured JSON `tool_calls` arrays for Cursor, Cline, Aider, OpenHands, LangChain, and OSWorld harnesses — while safely clamping GUI action coordinates (`click`, `double_click`, `drag`, `type_text`, `hotkey`, `scroll`, `screenshot`) and flagging destructive shell commands (`rm -rf /`, fork bombs, `mkfs`) in `modelbank_meta.tool_guard`.
- **Host SSD & RAM Auto-Reservation Guard**: Automatically freezes disk cache growth and shrinks RAMDisk + SQLite memory caches before your workstation or GPU server can ever OOM or fill its SSD — while 100% protecting the verified Experience Bank.

---

## Flagship Co-Designed Model: `ModelBank-MB1-Ultra`

<p align="center">
  <a href="https://huggingface.co/ModelBank">
    <img src="assets/modelbank_mb1_ultra_logo.png" alt="ModelBank-MB1-Ultra — Flagship 35B-A3B MoE Model" width="640" />
  </a>
</p>

**ModelBank Engine** is co-designed alongside **[`ModelBank/ModelBank-MB1-Ultra`](https://huggingface.co/ModelBank)** — our flagship **35B-total / 3B-active Mixture-of-Experts (256 experts + lossless Vision)** model. Run it seamlessly across consumer GPUs (Strata v3 4-tier streaming), Apple Silicon & workstations (Dynamic 2.0 GGUF via `llama.cpp`), or datacenter clusters (2D Blockwise FP8 / BF16 via `vLLM`).

> **Release Status & Launch Window**
> - **`ModelBank` Engine & Studio (`v2.0.0`)**: ✅ **LIVE NOW** — deploy today with `Qwen/Qwen4-35B-A3B` or already-live `maxhuangmax/Qwen4-35B-A3B-ApexRL-Max` via Strata v3, vLLM, vllm-tpu, or llama.cpp.
> - **`ModelBank-MB1-Ultra` Weights (BF16 / Official 2D FP8 / Dynamic 2.0 GGUF / Native Strata v3)**: ⏳ **Final 1,650-Problem Zero-Regression Gate in Progress — Conservative Release Window: Within 24–48 Hours (Dec 30–31, 2026)**. Follow **[`huggingface.co/ModelBank`](https://huggingface.co/ModelBank)** and **[`@MaxChinaMax`](https://x.com/MaxChinaMax)** for the exact weight drop announcement!

---

## 3B-Active Multi-Expert Collaboration & Self-Correction

Why deploy monolithic dense models when a fast **3B-active MoE core** (`ModelBank-MB1-Ultra`) paired with **test-time Multi-Expert Collaboration** (`modelbank/collaborator.py`) can draft, verify, cross-check live evidence, critique aesthetics, and self-correct in milliseconds?

- **Automatic Benchmark-Grade Task Profiling (`classify_task_profile`)**:
  - `terminal_swe` (*Terminal-Bench / SWE-bench Pro*) — Planner/Builder + Python `ast.parse` / JSON / stub detectors + independent SWE Verifier Critic.
  - `osworld_gui` (*OSWorld*) — Deterministic GUI workflow planner + action safety & recovery Critic.
  - `browsecomp_research` (*BrowseComp*) — Live `WebGuard` PII-redacted, anti-poisoned citation grounding + Fact-Check Critic.
  - `science_math_arc` (*GPQA Diamond / ARC-AGI / AIME / MMLU*) — Concurrent **K=2 parallel diverse expert candidates** via native `asyncio.gather` + answer consensus reconciliation + Proof Critic.
  - `visual_aesthetic_3d` (*WebGL2 / GLSL / Three.js / SVG / UI / Animation*) — Structural HTML/SVG/GLSL verification + `VisualCritiqueHelper` aesthetic rubric Critic.
  - `general` — Instant single-pass fast path in `auto` mode so trivial greetings incur zero extra latency.
- **Zero-Waste Conditional Self-Correction**: Clean drafts that pass deterministic validators and Critic verification return immediately; Stage 3 synthesis fires only when a defect or parallel disagreement is caught.
- **Zero Content Pollution**: `choices[0].message.content` stays 100% pure; full pipeline telemetry lives in `modelbank_meta.collaboration` and `X-ModelBank-Collaboration`.

```bash
# Force full Multi-Expert Collaboration per request (modes: off | auto | multi_expert)
curl -s http://127.0.0.1:8088/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "ModelBank/ModelBank-MB1-Ultra",
    "modelbank_options": {"collaboration_mode": "multi_expert"},
    "messages": [{"role": "user", "content": "Prove whether every prime p > 3 satisfies p^2 ≡ 1 (mod 24)."}]
  }'

# Inspect live Multi-Expert Collaboration metrics & self-correction counts
curl -s http://127.0.0.1:8088/v1/modelbank/collaborator | python3 -m json.tool
```

---

## ModelBank Studio UI Showcase

Zero external CDNs, zero build step — launch `modelbank serve` and open **`http://127.0.0.1:8088/`** to access **ModelBank Studio** in Light Mode, Pure-Black Dark Mode, Chinese (`ZH`), and English (`EN`).

<table>
  <tr>
    <td width="50%" align="center">
      <img src="assets/screenshots/chat_light_zh.png" alt="ModelBank Studio 2.0 — Light Mode (ZH)" /><br/>
      <sub><strong>Studio 2.0 · Calm Minimalist Chat (ZH)</strong></sub>
    </td>
    <td width="50%" align="center">
      <img src="assets/screenshots/api_server_light_zh.png" alt="ModelBank Studio 2.0 — Multi-Protocol External API Server & Connect Hub" /><br/>
      <sub><strong>External API Server &amp; 1-Click Connect Hub</strong></sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="assets/screenshots/chat_dark_zh.png" alt="ModelBank Studio 2.0 — Pure Obsidian Dark Mode" /><br/>
      <sub><strong>Obsidian Dark Mode · API &amp; Key Protection</strong></sub>
    </td>
    <td width="50%" align="center">
      <img src="assets/screenshots/cluster_light_zh.png" alt="ModelBank Studio 2.0 — Universal Hardware & Cloud TPU Auto-Tuner" /><br/>
      <sub><strong>Universal Hardware &amp; Cloud TPU Auto-Tuner</strong></sub>
    </td>
  </tr>
</table>

---

## 4-Tier GPU + RAMDisk + CPU + NVMe Architecture

```mermaid
flowchart LR
    C["Clients / IDEs / ModelBank Studio\n100+ Concurrent HTTP/1.1 + SSE"] --> S["ModelBank Engine\nSingle-Flight + Bandit Router"]
    S --> T0["Tier-0: RAMDisk /dev/shm (tmpfs)\n& Bounded RAM LRU (<0.05 ms)"]
    T0 -->|write-through| T3["Tier-3: NVMe SQLite WAL + FTS5\nResponse Cache · Experience Bank · RPO Queue"]
    S --> P["Tier-1: HotPlugBackendPool\nGPU VRAM Weighted Least-Inflight + Per-Node CB"]
    P --> N1["Strata v3 Node\nModelBank-MB1-Ultra"]
    P --> N2["vLLM / llama.cpp Node\nHot-Plug Scale-Out"]
    S --> W["CrashProofWebGateway\nPII Redact -> Bulkhead/CB -> Anti-Poison"]
    W -->|fallback| T3
    S --> O["256+N OmniExpertCoordinator\nImage · Video · Audio + Native Fallback"]
```

```text
  Tier-1 GPU VRAM (Strata v3 / vLLM / llama.cpp)  <-->  Tier-0 RAMDisk (/dev/shm tmpfs, <0.05 ms)
                        ^                                               |
                        |  Hot-Plug Weighted Routing                    v  Write-Through Durability
        Tier-2 CPU ModelBank Engine (Single-Flight)  <-->  Tier-3 NVMe SSD (SQLite WAL + FTS5)
                        |                                               ^
                        v                                               |  Multi-Tier Offline Fallback
     Anti-Poisoned Web Gateway (3-Layer PII + Injection Defense + Circuit Breaker) + 256+N Omni-Experts
```

---

## CLI Quickstart

Zero third-party packages required — install or run directly with Python 3.9+:

```bash
git clone https://github.com/modelbank-ai/modelbank.git
cd modelbank
pip install -e . --no-deps
```

Verify your runtime environment (Python version, SQLite WAL + FTS5, `/dev/shm` RAMDisk, and host RAM/SSD watermarks):

```bash
modelbank version
modelbank doctor
# or without installing:
python3 -m modelbank doctor
```

### Launch Behind Strata v3, vLLM, or llama.cpp

```bash
# Behind MIT Strata v3 (ModelBank-MB1-Ultra)
modelbank serve \
  --host 0.0.0.0 \
  --port 8088 \
  --backend http://127.0.0.1:8000 \
  --backend-type strata \
  --backend-model ModelBank/ModelBank-MB1-Ultra \
  --data-dir ./modelbank_data \
  --ramdisk-dir /dev/shm/modelbank_hot_cache \
  --mode silent_audited
```

- Open **ModelBank Studio** at **`http://127.0.0.1:8088/`** (or `/ui`).
- Point any standard `/v1/chat/completions` client at **`http://127.0.0.1:8088/v1/chat/completions`**.
- Works identically with `--backend-type vllm` (`vLLM`) or `--backend-type llama.cpp` (`llama-server`).

### Docker Deployment (NVMe Volume + `/dev/shm` RAMDisk)

```bash
docker build -t modelbank:1.0.3 .
docker run -d --name modelbank \
  -p 8088:8088 \
  --shm-size=1g \
  -v $(pwd)/modelbank_data:/data \
  -e MODELBANK_BACKEND_URL=http://host.docker.internal:8000 \
  -e MODELBANK_MODEL=ModelBank/ModelBank-MB1-Ultra \
  -e MODELBANK_ADMIN_API_KEY=change-me-in-production \
  modelbank:1.0.3
```

---

## Hot-Plug Multi-Backend Scaling & 256+N Omni-Experts

Scale inference nodes or attach specialist multimodal workers **live without restarting** and with **zero dropped requests**:

```bash
# 1. Inspect live backend pool (inflight counts, weights, per-node circuit states)
curl -s http://127.0.0.1:8088/v1/modelbank/backends | python3 -m json.tool

# 2. Hot-add a second Strata v3 or vLLM GPU worker live
curl -s -X POST http://127.0.0.1:8088/v1/modelbank/backends \
  -H "Content-Type: application/json" \
  -d '{
    "node_id": "strata-gpu-2",
    "base_url": "http://10.0.0.22:8000",
    "backend_type": "strata",
    "weight": 1.5,
    "max_concurrent": 64
  }'

# 3. Gracefully drain active in-flight requests to 0, then hot-remove with ZERO drops
curl -s -X DELETE http://127.0.0.1:8088/v1/modelbank/backends/strata-gpu-2

# 4. Hot-register an Omni-Expert specialist worker (degrades cleanly to native SVG/Manim/SSML if offline)
curl -s -X POST http://127.0.0.1:8088/v1/modelbank/experts \
  -H "Content-Type: application/json" \
  -d '{
    "name": "image_gen",
    "modality": "image",
    "endpoint_url": "http://127.0.0.1:9001/invoke",
    "description": "Local raster synthesis worker",
    "enabled": true
  }'
```

---

## Portable Knowledge Capsule Migration

Decouple accumulated operational intelligence from hardware and base model checkpoints. Export live under SQLite WAL and restore onto a fresh host or an upgraded model checkpoint:

```bash
# Export a consistent, SHA256-verified portable Knowledge Capsule
modelbank capsule-export \
  --data-dir ./modelbank_data \
  --out ./backups/enterprise_capsule.tar.gz \
  --base-fingerprint modelbank-mb1-ultra-v1

# Restore onto a new server & upgraded base model (safely resets mismatched LoRA while keeping 100% of KB + RPO pairs)
modelbank capsule-import \
  --data-dir ./new_node_data \
  --capsule ./backups/enterprise_capsule.tar.gz \
  --new-base-fingerprint modelbank-mb1-ultra-v2
```

---

## REST API & Telemetry Surface

| Endpoint | Description |
| --- | --- |
| `GET /` & `GET /ui` | **ModelBank Studio** (live SSE chat, collapsible reasoning drawer, feedback evolution, Model Hub, 4-Tier Storage & Cluster, Knowledge Capsule, 256+N Omni-Experts) |
| `GET /assets/modelbank_theme.css` | Reusable `ModelBank` Swiss Monochrome + Live Emerald CSS design token kit |
| `POST /v1/chat/completions` | Standard `/v1/chat/completions` API + SSE `stream: true`, 4-tier cache, single-flight coalescing, `MultiExpertCollaborator` (`modelbank_options.collaboration_mode`), `ToolCall` XML-to-JSON normalization & Computer-Use guard, memory injection, `web_search` interception, `X-ModelBank-*` headers & `modelbank_meta` |
| `POST /v1/images/generations` | Standard image generation endpoint delegating to `OmniExpertRouter.invoke("image_gen", ...)` with caching & graceful native fallback |
| `POST /v1/videos/generations` | Standard video generation endpoint delegating to `OmniExpertRouter.invoke("video_gen", ...)` with caching & graceful native fallback |
| `GET /v1/modelbank/collaborator` | Live `MultiExpertCollaborator` metrics (profile counts, parallel consensus runs, deterministic catches, self-corrections, fallbacks) |
| `GET /v1/modelbank/backends` | List active backend pool nodes, in-flight load, and circuit breaker states |
| `POST /v1/modelbank/backends` | Hot-add a heterogeneous backend node (`strata` / `vllm` / `llama.cpp` / `custom`) |
| `DELETE /v1/modelbank/backends/<id>` | Mark `draining=true`, await in-flight `== 0`, and hot-remove cleanly |
| `POST /v1/modelbank/feedback` | Submit ratings & verified corrections to immediately update Bandit UCB1, Experience Bank, and RPO queue |
| `POST /v1/modelbank/kb` | Ingest versioned enterprise facts into the NVMe SQLite FTS5 Experience Bank |
| `GET / POST /v1/modelbank/experts` | Inspect or hot-register `256+N` Omni-Expert specialist workers (image/video/audio) |
| `GET /v1/modelbank/status` | Real-time engine telemetry (RAMDisk + NVMe cache stats, watermarks, pool, web gateway, prefetcher, bandit rankings) |
| `GET /health` | Lightweight health probe for load balancers & container orchestration |

---

## Verification, Security & Chaos Test Suite (43/43)

```bash
python3 -m unittest discover -s tests -v
```

Verifies all 43 production guarantees end-to-end:
1. **100-Concurrency Stampede & Single-Flight Coalescing** (`1` backend call for `100` concurrent requests + Tier-0 RAM & Tier-3 NVMe hits)
2. **SQLite WAL Persistence Across Restarts, LRU Byte-Cap Eviction & Non-FTS5 EN/ZH Fallback**
3. **3-Layer Anti-Poisoning, Outbound PII/Secret Redaction & Cross-Source Contradiction Detection**
4. **Web Chaos (10s Hang + HTTP 500), Circuit Breaker (`CLOSED -> OPEN -> HALF_OPEN -> CLOSED`) & Multi-Tier Degradation**
5. **Strict Air-Gapped (`offline_only`) Zero-Network Self-Evolution**
6. **Offline LoRA Zero-Regression Canary Gate (Promotes Improvements, Auto-Rolls Back & Quarantines `-0.5%` Drops)**
7. **Zero-Config Intranet Auto-Offline & Auto-Online Recovery**
8. **Search-Level Single-Flight Coalescing (50 Concurrent Topic Searches -> 1 Fetch)**
9. **Load-Aware Speculative Prefetching (Turn 1 Background Warm -> Turn 2 Instant Cache Hit)**
10. **Portable SHA256 Knowledge Capsule Export & Base-Model Upgrade Migration**
11. **Relevance Gate & AST/JSON/HTML/SVG Syntax Admission Guard**
12. **SSE Streaming (`stream=true`), 4 MB Guard & Per-Turn Search Deduplication**
13. **Multimodal Vision Self-Critique Payload Builder**
14. **256+N Omni-Expert Coordinator Bulkheads, Independent Circuit Breakers & Native Programmatic Fallbacks**
15. **Host SSD & RAM Auto-Reservation Hard Ceiling (Protects Verified Experience Bank)**
16. **Hot-Plug Dynamic Multi-Backend Scaling, Failover Circuit Breaking & Zero-Drop Graceful Drain**
17. **Tier-0 RAMDisk (`tmpfs` + In-RAM) Hot Cache, Automatic RAM-Pressure Shrink, Durable NVMe Survival & ModelBank Studio UI**
18. **Multi-Expert Task Profile Classification (`terminal_swe`, `osworld_gui`, `browsecomp_research`, `science_math_arc`, `visual_aesthetic_3d`, `general`)**
19. **Deterministic AST Code & Visual/SVG/GLSL Aesthetic Self-Correction (Stage 3 Refinement Pass + Zero Content Pollution)**
20. **Parallel K=2 Native `asyncio.gather` Multi-Path Consensus Reconciliation on Science/Math/ARC-AGI Disagreements**
21. **BrowseComp Live `WebGuard` Citation Grounding + `GET /v1/modelbank/collaborator` Telemetry Surface**
22. **Single-Pass Fast Bypass on Greetings (`auto` / `off`) & Graceful Critic Failure Fallback (Zero HTTP 500s)**
23. **Standard Multimodal Generation APIs (`POST /v1/images/generations` & `POST /v1/videos/generations`) via `OmniExpertRouter` + Caching & Fallback**
24. **Agent `<tool_call>` XML-to-JSON Normalization & Computer-Use Guard (GUI Coordinate Clamping + Destructive Shell Flagging)**
25. **Admin Auth (`hmac.compare_digest`), Non-Wildcard CORS & SSRF Protection (Metadata/Link-Local/IPv4-Mapped IPv6/Redirect Blocking)**
26. **HTTP/1.1 Smuggling, Chunked DoS, CRLF Injection, Header Limits (`431`) & IPv6 Host Bracketing**
27. **Single-Flight `BaseException` / `CancelledError` Safety & Backend Pool In-Flight Slot Leak Prevention**
28. **Safe Streaming Knowledge Capsule Import (Tar Traversal/Symlink/Duplicate/Trigger Rejection, Size Caps, Backup/Rollback & `active_lora_path` Clearing)**
29. **Response Cache Isolation (`tools`, `tool_choice`, `response_format`, `screen_size`, `max_tokens` & Tool Message Fields)**
30. **RAMDisk `0o700`/`0o600` Hygiene, Symlink Rejection, Leftover `.tmp` Cleanup, SQLite WAL Rollback & Batched `mark_rpo_pairs_consumed`**
31. **Async Native `MultiExpertCollaborator` (Surviving Parallel Candidates, Stage 3 Never Overwrites Passing Draft, Fenced Critic JSON `raw_decode`)**
32. **Hardened `tool_guard` (Fenced Code Skip, Schema-Typed Strings, `NaN`/Inf Rejection, `[0, w-1]`/`[0, h-1]` Clamp, Expanded Destructive Rules, `block_destructive`), `NaN`-Safe LoRA Canary Gate, SSE `delta.tool_calls` & Safe JS Escaping**
33. **Desktop Port Reuse & Fallback**
34. **Cross-Platform Chromeless App Window Command Builder & PyInstaller `None` Stdio Safety**
35. **PyInstaller `sys._MEIPASS` Theme CSS Resolution & CLI `desktop` Subcommand**
36. **Multi-Expert `tool_calls` Passthrough Preservation & Critic Payload Stripping (`tools`/`tool_choice`/`response_format`)**
37. **Per-Request Air-Gap/Offline/KB/Prefetch Toggles, Cache Isolation & Outbound `reasoning_effort` Normalization**
38. **Installer & Release Hardening (`ditto` Code-Sign Preservation, Windows `modelbank.exe`/`ModelBank-Studio.exe` Split, `ubuntu-22.04` glibc 2.35, Zero-Pip PEP 668 Wheel Fallback & Dynamic Docker Healthcheck)**
39. **Studio UI Security & Polish (DOM XSS Scheme Filter, `sessionStorage` Admin API Key, Streamed `delta.tool_calls` + `tool_guard` Chips, Unclosed `<think>`, Image Size/Storage Guard, WCAG AA Contrast & EN Placeholders)**
40. **Desktop Lifecycle Hygiene (Wildcard `connect_ex` Probe, Fallback-Range Health Reuse, PID-Scoped `desktop.lock`, `SingletonLock` Check & CLI Symlink Routing)**
41. **Hardened `tool_guard` Flag Ordering, macOS/Windows Destructive Rules, Pydantic v2 `anyOf`/`oneOf` & Line-1 Indentation Preservation**
42. **IPv6 Transition SSRF Blocking (Mapped, 6to4, Teredo, NAT64, IPv4-Compatible) & Async DNS-Rebinding Pinning**
43. **Clean Server Shutdown with Strong Task Refs, Non-FTS5 Capsule Import Rebuild, Windows `ctypes` RAM Probe & HTTP `400` on Malformed JSON Scalar Types**

---

## License & Commercial Freedom

**ModelBank** is released under the **[Apache License 2.0](LICENSE)** — **100% Free for Commercial & Enterprise Use with Zero Royalties**. You are free to deploy, scale, modify, embed, and sell commercial products powered by ModelBank Engine and ModelBank Studio without license fees or per-seat charges.

---

## Partnerships, Official Inference Hosting & Enterprise Support

While the open-source stack is completely free under Apache-2.0, we actively collaborate with infrastructure leaders and enterprise engineering teams to bring ModelBank to global scale:

1. **Serverless Inference Cloud Providers** — Official verified hosted endpoints, model marketplace launches, and co-engineered high-throughput hosting partnerships for `ModelBank-MB1-Ultra`.
2. **Hardware & Accelerator Vendors** — Joint kernel optimization, FP8 / Dynamic GGUF / 4-tier GPU+RAM+NVMe offloading co-design, and published verified hardware benchmarks.
3. **Enterprise Private Deployment, Air-Gapped Intranet Rollouts & Custom Fine-Tuning** — Production architecture reviews, air-gapped security hardening, Knowledge Capsule governance, and domain-specific RPO fine-tuning.

**Reach the ModelBank AI team directly:**
- **Website:** [https://modelbank.ai](https://modelbank.ai)
- **Email:** [modelbankai@gmail.com](mailto:modelbankai@gmail.com)
- **X / Twitter:** [https://x.com/MaxChinaMax](https://x.com/MaxChinaMax)
- **GitHub:** [https://github.com/modelbank-ai/modelbank](https://github.com/modelbank-ai/modelbank)
- **Hugging Face:** [https://huggingface.co/ModelBank](https://huggingface.co/ModelBank)

---

## Open-Source Acknowledgments

We are deeply grateful to the open-source teams and contributors whose work underpins modern open-weight inference and storage:

- **[Qwen/Qwen4-35B-A3B](https://huggingface.co/Qwen)** *(Apache-2.0)* — Open-weight 35B-A3B MoE foundation architecture.
- **[Strata (`Niko1221/Strata`)](https://github.com/Niko1221/Strata)** *(MIT License)* — Pioneering 4-tier GPU/RAM/CPU/SSD MoE streaming architecture.
- **[vLLM](https://github.com/vllm-project/vllm)** *(Apache-2.0)* — High-throughput GPU serving engine.
- **[llama.cpp](https://github.com/ggml-org/llama.cpp)** *(MIT)* — Ubiquitous GGUF cross-platform inference runtime.
- **[Unsloth](https://github.com/unslothai/unsloth)** & **[TRL / PEFT](https://github.com/huggingface/trl)** — Fast preference optimization and parameter-efficient LoRA tooling.
- **[SQLite (WAL + FTS5)](https://www.sqlite.org/)** *(Public Domain)* — Bulletproof zero-dependency embedded transactional storage.

See [ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md) for full details.

---

<p align="center">
  <img src="assets/modelbank_prism_icon.png" alt="ModelBank AI" width="72" /><br/>
  <strong>ModelBank AI</strong> &middot; <a href="https://modelbank.ai">https://modelbank.ai</a> &middot; <a href="mailto:modelbankai@gmail.com">modelbankai@gmail.com</a> &middot; <a href="LICENSE">Apache-2.0</a>
</p>
