<p align="center">
  <img src="assets/readme/hero_banner.png" alt="ModelBank Engine & Studio 2.0 — frontier open models on the hardware you already own" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/modelbank-ai/modelbank/releases/latest"><img src="https://img.shields.io/badge/release-v2.0.1-09090B?style=flat-square" alt="v2.0.1" /></a>
  <a href="https://github.com/modelbank-ai/modelbank/actions"><img src="https://img.shields.io/badge/CI-6%2F6%20Win%20%C2%B7%20macOS%20%C2%B7%20Linux-10B981?style=flat-square" alt="CI 6/6 Win macOS Linux" /></a>
  <img src="https://img.shields.io/badge/license-Apache--2.0-09090B?style=flat-square" alt="Apache-2.0" />
  <img src="https://img.shields.io/badge/dependencies-0%20(pure%20stdlib)-10B981?style=flat-square" alt="Zero dependencies" />
  <img src="https://img.shields.io/badge/python-3.9%E2%80%933.12-09090B?style=flat-square" alt="Python 3.9–3.12" />
  <img src="https://img.shields.io/badge/tests-81%2F81%20passing-10B981?style=flat-square" alt="81/81 tests" />
</p>

<p align="center">
  <a href="https://modelbank.ai">Website</a> ·
  <a href="https://github.com/modelbank-ai/modelbank/releases/latest">Download</a> ·
  <a href="https://huggingface.co/ModelBank">Hugging Face</a> ·
  <a href="https://x.com/MaxChinaMax">X @MaxChinaMax</a> ·
  <a href="mailto:modelbankai@gmail.com">modelbankai@gmail.com</a> ·
  <a href="#简体中文">简体中文</a>
</p>

**ModelBank** is two things in one download: **ModelBank Engine**, a zero-dependency Python serving layer that makes any `vLLM`, `llama.cpp` or `Strata v3` backend faster, safer and smarter — and **ModelBank Studio 2.0**, a calm, Swiss-minimal desktop app for macOS, Windows and Linux that lets you chat with, tune and share your local models.

## Why ModelBank

| | |
|---|---|
| ⚡ **Runs on what you own** | One command profiles your 4 / 8 / 12 / 24 GB NVIDIA or AMD GPU, Ryzen AI Max+ 395 / 495, Apple M1–M5 or Cloud TPU v6e and auto-selects an MoE offload or Strata streaming tier. |
| 🔌 **Plugs into every agent** | Share your local model as **OpenAI Chat**, **OpenAI Responses** and **Anthropic Messages** endpoints — 1-click snippets for OpenCode, Codex CLI, Claude Code, Cursor / Cline and Python. |
| 🧠 **Gets smarter with use** | **`.mbpack` v1.0** portable temporal knowledge vaults (`modelbank pack distill` distills verified essence from any open model), 4-tier GPU + RAMDisk + CPU + NVMe memory fabric, single-flight coalescing and offline `K=2..8` execution-verified multi-expert search. |
| 🛡️ **Safe by default** | **Zero-key self-healing federated web gateway** (China + Global EWMA hedged routing, zero commercial API keys), 1,833-language WebGuard anti-poisoning, PII redaction, ToolCall guard, SHA-256 pre-open `.mbpack` verification and hot-swappable Skill Cartridges isolated from `xhigh`. |
| 🪶 **Zero dependencies** | Pure Python 3.9–3.12 standard library, SQLite WAL + FTS5 storage, no CDNs, no build step. **81/81** unit, security, protocol, `.mbpack` & chaos tests verified across **6/6** Windows · macOS · Linux CI matrices. |

---

## Quickstart

```bash
curl -fsSL https://raw.githubusercontent.com/modelbank-ai/modelbank/main/scripts/install.sh | bash   # macOS / Linux
modelbank run --dry-run   # preview the hardware tier and exact MoE flags chosen for this machine
modelbank run             # launch the tuned local engine + ModelBank Studio
```

<details>
<summary><b>Windows, Python wheel and desktop-only launch</b></summary>

```powershell
# Windows (PowerShell)
irm https://raw.githubusercontent.com/modelbank-ai/modelbank/main/scripts/install.ps1 | iex
```

```bash
# Any OS — direct install from GitHub tag, zero third-party dependencies
pip install --no-deps "git+https://github.com/modelbank-ai/modelbank.git@v2.0.1"
modelbank desktop          # open ModelBank Studio in a native app window
modelbank doctor           # check Python, SQLite WAL + FTS5, RAMDisk and host watermarks
```

</details>

### Download the app

| Platform | Package | Architecture |
| :--- | :--- | :--- |
| **macOS** | `.dmg` installer / `.zip` (`ModelBank.app`) | Apple Silicon (`arm64`) |
| **Windows** | `ModelBank-Studio.exe` / `.zip` (GUI + `modelbank.exe` CLI) | `x64` |
| **Linux** | `.deb` (Debian / Ubuntu) / `.tar.gz` | `x64` |
| **Python** | universal `.whl` / `.tar.gz` | Python 3.9–3.12 |

All builds bundle Python and are published with `SHA256SUMS.txt` on **[GitHub Releases](https://github.com/modelbank-ai/modelbank/releases/latest)**.

---

## Hardware compatibility

<p align="center">
  <img src="assets/readme/hardware_matrix.png" alt="ModelBank auto-selected tier per accelerator" width="100%" />
</p>

| Hardware | Examples | Auto-selected tier | Est. speed |
| :--- | :--- | :--- | ---: |
| **4 GB GPU** | GTX 1650 · RTX 3050 4G · RX 6500 XT (`CUDA` / `Vulkan`) | `moe_4gb_turbo` (`UD-IQ2_XXS`, attention + shared experts + Q8 KV in ~2.9 GB VRAM) or `strata_compact_v3` | 10–22 tok/s |
| **8 GB GPU** | RTX 3060 Ti / 4060 / 5060 · RX 6600 / 7600 | `moe_8gb_hybrid` (`UD-Q2_K_XL`, top 12 hot MoE layers + full attention in VRAM) | 20–40 tok/s |
| **12 GB GPU** | RTX 3060 12G / 4070 · RX 6700 XT / 7700 XT (`CUDA` / `ROCm` / `Vulkan`) | `strata_compact_v3` (15.3 GB, 4-tier streaming) or `moe_12gb_hybrid` (`UD-Q3_K_XL`) | 25–65 tok/s |
| **16–24 GB GPU** | RTX 4080 / 4090 / 5090 · RX 7900 XTX | `gguf_ud_q4_k_xl` | 40–110 tok/s |
| **Ryzen AI Max+ 395 / 495** | Strix Halo · Radeon 8060S (`gfx1151`, 64 / 96 / 128 GB unified) | `gguf_ud_q4_k_xl` (64 GB) or `unified_studio_q6k` (`Q6_K`, `--no-mmap` zero-copy unified heap, 262K ctx) | 55–105 tok/s |
| **Apple Silicon M1–M5** | 16–512 GB unified memory, `Metal` | `strata_compact_v3` (16–32 GB) · `gguf_ud_q4_k_xl` (48–64 GB) · `unified_studio_q6k` (96 GB+) | 25–105 tok/s |
| **64–96 GB server GPU** | H100 / H200 / RTX PRO 6000 Blackwell · MI300X | `vllm_server_flagship` (official 2D FP8 or BF16, `vLLM >= 0.36.0`) | 150–165 tok/s |
| **Cloud TPU** | `v6e-1` Trillium (31.2 GB HBM3e) · `v6e-4` · `v6e-8` / `v5p` | `tpu_v6e_single` (W4A8 / AWQ) · `tpu_pod_vllm` (FP8 / BF16 via `vllm-tpu`) | 110–350+ tok/s |
| **CPU only** | x86-64 AVX2 / AVX-512 · ARM64 (≥ 16 GB RAM) | `strata_compact_v3` or `moe_4gb_turbo` (`-ngl 0`, physical-core tuned) | 6–14 tok/s |

*Speeds are per-tier estimates from the auto-tuner, not benchmarks. Managed control-plane APIs: `GET /v1/modelbank/hardware`, `GET /v1/modelbank/runtime/status`, `POST /v1/modelbank/runtime/start`, `POST /v1/modelbank/runtime/stop`.*

---

## ModelBank Studio 2.0

Five calm destinations — **New chat**, **Models**, **API Server**, **Library**, **Create** — a floating composer with a unified model + `Off / Low / High / XHigh` effort selector, a sandboxed live code preview, a `⌘K` command palette, light and pure-black dark modes, and full English / 简体中文 UI. Zero CDNs, zero build step: `modelbank serve` and open **http://127.0.0.1:8088/**.

<table>
  <tr>
    <td width="50%" align="center">
      <img src="assets/screenshots/chat_light_en.png" alt="ModelBank Studio 2.0 — chat, light mode" /><br/>
      <sub><b>Chat · light</b></sub>
    </td>
    <td width="50%" align="center">
      <img src="assets/screenshots/chat_dark_zh.png" alt="ModelBank Studio 2.0 — dark mode" /><br/>
      <sub><b>Chat · pure-black dark (中文)</b></sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="assets/screenshots/api_server_light_zh.png" alt="ModelBank Studio 2.0 — External API Server & Connect Hub" /><br/>
      <sub><b>External API Server &amp; 1-click Connect Hub</b></sub>
    </td>
    <td width="50%" align="center">
      <img src="assets/screenshots/cluster_light_zh.png" alt="ModelBank Studio 2.0 — hardware & Cloud TPU auto-tuner" /><br/>
      <sub><b>Hardware &amp; Cloud TPU auto-tuner</b></sub>
    </td>
  </tr>
</table>

---

## Connect any client

The **External API Server** runs on a dedicated listener (admin routes return `404` there) with four access scopes — `This PC`, `Local network`, `Cloudflare Quick Tunnel`, `Tailscale` — and `sk-mb-…` bearer keys that switch on automatically beyond localhost.

| Protocol | Endpoint | Typical clients |
| --- | --- | --- |
| OpenAI Chat Completions + tools | `POST /v1/chat/completions` | OpenCode, Cursor / Cline, LangChain, any OpenAI SDK |
| OpenAI Responses (sync + SSE) | `POST /v1/responses` | Codex CLI, OpenAI Agents SDK |
| Anthropic Messages (sync + SSE, `thinking`, `tool_use`) | `POST /v1/messages` | Claude Code, Anthropic SDKs |
| Model discovery | `GET /v1/models` | every client |
| Images & video | `POST /v1/images/generations` · `POST /v1/videos/generations` | Omni-Expert workers with native fallbacks |

```bash
curl -s http://127.0.0.1:8088/v1/chat/completions -H "Content-Type: application/json" -d '{
  "model": "ModelBank/ModelBank-MB1-Ultra",
  "modelbank_options": {"collaboration_mode": "multi_expert"},
  "messages": [{"role": "user", "content": "Prove whether every prime p > 3 satisfies p^2 ≡ 1 (mod 24)."}]
}'
```

---

## What's inside

- **4-tier memory fabric** — Tier-0 `tmpfs` RAMDisk + bounded in-RAM LRU (`< 0.05 ms` hits, `> 90%` less NVMe write wear), Tier-1 GPU VRAM & prefix-KV routing, Tier-2 CPU single-flight coalescing, Tier-3 durable NVMe SQLite WAL + FTS5.
- **100-concurrency single-flight** — 100 identical simultaneous requests collapse into **1** backend call and **1** atomic cache write.
- **Hot-plug multi-backend pool** — `POST /v1/modelbank/backends` to scale out, `DELETE` to drain to zero in-flight and remove with **zero dropped requests**; weighted least-inflight routing and per-node circuit breakers.
- **Multi-expert collaboration & Offline `K`-way Search** — task profiling (`terminal_swe`, `osworld_gui`, `browsecomp_research`, `science_math_arc`, `visual_aesthetic_3d`, `general`), `K=2..8` parallel consensus drafting, isolated Python execution verifier + AST / JSON / HTML / SVG / GLSL validators, optional `PackExpert-Global` neural candidate scoring and zero-waste conditional self-correction.
- **`.mbpack` v1.0 Open Knowledge & Skill Cartridges** ([spec](docs/MBPACK_SPEC_V1.md)) — build (`modelbank pack build`), distill verified essence from any open-weight specialist model (`modelbank pack distill`), audit SHA-256 + read-only immutable SQLite + MBSQ vectors (`modelbank pack audit`), hot-mount with zero GPU VRAM overhead (`modelbank pack mount`), query across cluster shards with CJK-bigram FTS5 + temporal decay RRF, and run `SIGBUS`-safe LSM compaction with trust-monotonic anti-hijack superseding (`modelbank pack compact`).
- **Zero-Key Self-Healing Federated Web Gateway** — works out-of-the-box in China and globally with zero commercial API keys via declarative JSON manifests (`web_sources.json`), EWMA latency/failure self-healing, 350 ms hedged fan-out, outbound PII redaction, WebGuard anti-poisoning and automatic ingestion of verified web evidence into your local `.mbpack` vault.
- **ToolCall & computer-use guard** — normalises raw `<tool_call>` XML into structured `tool_calls`, clamps GUI coordinates and flags destructive shell commands.
- **Self-evolution & Knowledge Capsules** — contextual UCB1 bandit router, experience distiller, speculative prefetcher, offline LoRA evolver behind a zero-regression canary gate, and SHA256-verified `.tar.gz` capsules that move everything to a new host or base model.
- **Host guard** — freezes cache growth and shrinks RAMDisk / SQLite caches before your machine can OOM or fill its SSD, while protecting the verified experience bank.

```mermaid
flowchart LR
    C["Clients · IDEs · ModelBank Studio"] --> S["ModelBank Engine\nSingle-Flight + Bandit Router"]
    S --> T0["Tier-0 RAMDisk + RAM LRU"]
    T0 -->|write-through| T3["Tier-3 NVMe SQLite WAL + FTS5"]
    S --> P["Tier-1 HotPlugBackendPool"]
    P --> N1["Strata v3 node"]
    P --> N2["vLLM / llama.cpp node"]
    S --> W["Anti-poisoned web gateway"]
    W -->|fallback| T3
    S --> O["256+N Omni-Experts"]
```

---

## Base-Agnostic Models & `.mbpack` Vaults for ModelBank

ModelBank Engine, `.mbpack` v1.0 knowledge cartridges, `WebGuard-Global`, and `PackExpert-Global` are **100% base-model agnostic** — swap the core model freely (Qwen4, DeepSeek, Llama, or future native foundation models) while keeping every mounted `.mbpack` vault intact.

| Artifact | Status | What it is |
| --- | --- | --- |
| [**`ModelBank/ModelBank-PackExpert-Global`**](https://huggingface.co/ModelBank/ModelBank-PackExpert-Global) | ✅ live (`v1.1.0`) | 1,833-language 4-head `.mbpack` curator (`99.73%` admit F1 · `92.75%` 6-tier TTL F1) & Zero-VectorDB cross-encoder reranker (**`4.0×` MS-MARCO Top-1 lift**, `270.41 MB` FP16 ONNX, `14.93 ms` CPU) |
| [**`ModelBank/ModelBank-WebGuard-Global`**](https://huggingface.co/ModelBank/ModelBank-WebGuard-Global) | ✅ live | 140.5M / 42.2M active **1,833-language** firewall, web & effort router (`8.75 ms` CPU ONNX, `99.64%` indirect RAG shield, `100.0%` 55-lang benign) |
| [**`ModelBank/ModelBank-WebGuard-Nano`**](https://huggingface.co/ModelBank/ModelBank-WebGuard-Nano) | ✅ live | 49.83M ultra-light 10-language prompt-injection guard, web trigger & effort router (Pure JAX 0→1 on Cloud TPU v6e-1) |
| [**`ModelBank/ModelBank-Starter-Packs`**](https://huggingface.co/datasets/ModelBank/ModelBank-Starter-Packs) | ✅ live (`.mbpack v1.0`) | 3 SHA-256 audited Apache-2.0 starter vaults (`modelbank-engine-docs`, `open-swe-algorithms`, `open-math-reasoning` · 187 records · `< 10 MB` · `0 MB` GPU VRAM) |
| [**`ModelBank/ModelBank-MB1-Ultra`**](https://huggingface.co/ModelBank) | 🔬 `v4.2` training (8/8 sweep gate) | Tuned 35B-total / 3B-active MoE flagship core (`KL=0.0` sparse-STE merge, `160+ tok/s`, 201 languages) in BF16 · 2D FP8 · Dynamic GGUF · Strata v3 — publishing upon passing strict 8/8 all-green sweep gate |
| [**`maxhuangmax/Qwen4-35B-A3B-ApexRL-Max`**](https://huggingface.co/maxhuangmax/Qwen4-35B-A3B-ApexRL-Max) | ✅ live | 92.50% full AIME 2025 · 86.87% GPQA-Diamond · BF16 / FP8 / GGUF / Strata v3 |

<p align="center">
  <a href="https://huggingface.co/ModelBank"><img src="assets/modelbank_mb1_ultra_logo.png" alt="ModelBank-MB1-Ultra" width="560" /></a>
</p>

---

## CLI, Docker & operations

```bash
git clone https://github.com/modelbank-ai/modelbank.git && cd modelbank
pip install -e . --no-deps

modelbank serve --host 0.0.0.0 --port 8088 \
  --backend http://127.0.0.1:8000 --backend-type strata \
  --backend-model ModelBank/ModelBank-MB1-Ultra \
  --data-dir ./modelbank_data --ramdisk-dir /dev/shm/modelbank_hot_cache --mode silent_audited
```

`--backend-type` also accepts `vllm` and `llama.cpp`. Studio lives at `http://127.0.0.1:8088/` (or `/ui`).

```bash
docker build -t modelbank:2.0.1 .
docker run -d --name modelbank -p 8088:8088 --shm-size=1g \
  -v $(pwd)/modelbank_data:/data \
  -e MODELBANK_BACKEND_URL=http://host.docker.internal:8000 \
  -e MODELBANK_MODEL=ModelBank/ModelBank-MB1-Ultra \
  -e MODELBANK_ADMIN_API_KEY=change-me-in-production \
  modelbank:2.0.1
```

<details>
<summary><b>Hot-plug backends, Omni-Experts and Knowledge Capsules</b></summary>

```bash
# Inspect the live pool, then hot-add a second GPU worker
curl -s http://127.0.0.1:8088/v1/modelbank/backends | python3 -m json.tool
curl -s -X POST http://127.0.0.1:8088/v1/modelbank/backends -H "Content-Type: application/json" \
  -d '{"node_id": "strata-gpu-2", "base_url": "http://10.0.0.22:8000", "backend_type": "strata", "weight": 1.5, "max_concurrent": 64}'

# Drain to zero in-flight requests, then remove — zero drops
curl -s -X DELETE http://127.0.0.1:8088/v1/modelbank/backends/strata-gpu-2

# Register an Omni-Expert worker (falls back to native SVG / Manim / SSML when offline)
curl -s -X POST http://127.0.0.1:8088/v1/modelbank/experts -H "Content-Type: application/json" \
  -d '{"name": "image_gen", "modality": "image", "endpoint_url": "http://127.0.0.1:9001/invoke", "enabled": true}'

# Export a SHA256-verified Knowledge Capsule and restore it onto an upgraded base model
modelbank capsule-export --data-dir ./modelbank_data --out ./backups/capsule.tar.gz --base-fingerprint modelbank-mb1-ultra-v1
modelbank capsule-import --data-dir ./new_node_data --capsule ./backups/capsule.tar.gz --new-base-fingerprint modelbank-mb1-ultra-v2
```

</details>

<details>
<summary><b>REST API & telemetry surface</b></summary>

| Endpoint | Description |
| --- | --- |
| `GET /` · `GET /ui` | ModelBank Studio |
| `GET /assets/modelbank_theme.css` | Swiss Monochrome + Live Emerald design-token kit |
| `POST /v1/chat/completions` | chat completions + SSE, 4-tier cache, single-flight, multi-expert collaboration, ToolCall normalisation, `X-ModelBank-*` headers |
| `POST /v1/responses` · `POST /v1/messages` | OpenAI Responses and Anthropic Messages (external API server) |
| `POST /v1/images/generations` · `POST /v1/videos/generations` | Omni-Expert media generation with caching and native fallback |
| `GET /v1/modelbank/collaborator` | multi-expert metrics (profiles, consensus runs, catches, self-corrections) |
| `GET` · `POST` · `DELETE /v1/modelbank/backends` | backend pool inspection, hot-add and graceful drain |
| `POST /v1/modelbank/feedback` | ratings & corrections → bandit, experience bank, RPO queue |
| `GET` · `POST` · `DELETE /v1/modelbank/kb` | versioned enterprise knowledge (SQLite FTS5) |
| `GET` · `POST /v1/modelbank/packs/*` | `.mbpack` v1.0 mount, unmount, query, ingest, LSM compact & SHA-256 audit |
| `GET` · `POST /v1/modelbank/experts` | 256+N Omni-Expert workers |
| `GET /v1/modelbank/status` · `GET /health` | live telemetry and a lightweight health probe |

</details>

---

## Verification & security

```bash
python3 -m unittest tests/test_modelbank.py   # 81 passed (6/6 Win · macOS · Linux CI)
```

The suite covers 100-concurrency stampedes and single-flight coalescing, SQLite WAL persistence and LRU eviction, **`.mbpack` v1.0** SHA-256 pre-open audit, zip-bomb defense, read-only SQLite authorizer & virtual-table blocking, version-guarded SimHash & trust-monotonic LSM compaction, `modelbank pack distill` open-model essence verification, zero-key EWMA hedged web routing, offline `K`-way isolated Python verification, 3-layer anti-poisoning and PII redaction, air-gapped self-evolution, Knowledge Capsules, admin auth via `hmac.compare_digest`, SSRF hardening, HTTP/1.1 smuggling, multi-protocol API translation and Studio UI security.

---

<a id="简体中文"></a>

## 简体中文

**ModelBank** = **ModelBank Engine**（纯 Python 标准库、零依赖的推理服务层，为 vLLM / llama.cpp / Strata v3 加上 4 级 GPU + 内存盘 + CPU + NVMe 缓存、单飞合并、热插拔多后端与防投毒联网网关）+ **ModelBank Studio 2.0**（macOS / Windows / Linux 极简桌面客户端，支持中英文界面与纯黑深色模式）。

- **一条命令适配你的硬件：** `modelbank run --dry-run` 自动识别 4 / 8 / 12 / 24 GB NVIDIA 与 AMD 显卡、Ryzen AI Max+ 395 / 495、Apple M1–M5、Cloud TPU v6e，选择最合适的 MoE 卸载或 Strata 流式档位。
- **一键对外提供 API：** 同时兼容 OpenAI Chat、OpenAI Responses 与 Anthropic Messages 协议，OpenCode、Codex CLI、Claude Code、Cursor 可直接接入；支持本机、局域网、Cloudflare 隧道与 Tailscale 四种访问范围。
- **`.mbpack` v1.0 开放知识卡带与开源大模型精华提炼：** 支持 `modelbank pack build / distill / audit / mount / query / compact`，可把任意开源专家模型的验证解法提炼成 SHA-256 校验、时间衰减分层、支持中文双字 FTS5 与集群分片的便携 `.mbpack` 知识库，让 3B 激活小核心零额外显存即可按需调度；配合离线 `K=2..8` 并行沙箱代码验证，全面拔高离线深度推理上限。
- **零 Key 全球/国内自适应联网与安全底座：** 无需任何商业 API Key，内置 EWMA 自愈对冲路由（国内直连与海外全网自动切换）、1,833 语种防投毒守卫、PII 脱敏、工具调用守卫与 SSRF 防护；**81/81 项自动化测试在 Windows · macOS · Linux 6/6 CI 矩阵全部通过**。

```bash
curl -fsSL https://raw.githubusercontent.com/modelbank-ai/modelbank/main/scripts/install.sh | bash
modelbank run
```

---

## License, partnerships & acknowledgments

**Apache-2.0** — free for commercial and enterprise use, zero royalties. We partner with inference clouds, hardware vendors and enterprise teams on hosted endpoints, kernel co-design, air-gapped deployments and domain fine-tuning: [modelbank.ai](https://modelbank.ai) · [modelbankai@gmail.com](mailto:modelbankai@gmail.com) · [X @MaxChinaMax](https://x.com/MaxChinaMax) · [huggingface.co/ModelBank](https://huggingface.co/ModelBank).

Built on the shoulders of [Qwen](https://huggingface.co/Qwen) (Apache-2.0), [Strata](https://github.com/Niko1221/Strata) (MIT), [vLLM](https://github.com/vllm-project/vllm) (Apache-2.0), [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT), [Unsloth](https://github.com/unslothai/unsloth), [TRL / PEFT](https://github.com/huggingface/trl) and [SQLite](https://www.sqlite.org/) — see [ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md).

<p align="center">
  <img src="assets/modelbank_prism_icon.png" alt="ModelBank" width="56" /><br/>
  <sub><b>ModelBank</b> · <a href="https://modelbank.ai">modelbank.ai</a> · <a href="LICENSE">Apache-2.0</a></sub>
</p>
