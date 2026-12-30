# Open-Source Acknowledgments & Ecosystem Contacts

**ModelBank** (`ModelBank Engine` + `ModelBank Studio`) is released under the **Apache-2.0 License** (**100% Free for Commercial & Enterprise Use — Zero Royalties**) by [ModelBank AI](https://modelbank.ai).

We stand on the shoulders of an extraordinary open-source AI and systems community, and we transparently credit the foundational models, inference engines, training stacks, and storage primitives that make our ecosystem possible:

| Project | License | Role in the ModelBank Ecosystem |
| --- | --- | --- |
| **[Qwen/Qwen4-35B-A3B](https://huggingface.co/Qwen)** | Apache-2.0 | Open-weight 35B-total / 3B-active Mixture-of-Experts foundation architecture powering [`ModelBank/ModelBank-MB1-Ultra`](https://huggingface.co/ModelBank/ModelBank-MB1-Ultra). |
| **[Strata (`Niko1221/Strata`)](https://github.com/Niko1221/Strata)** | MIT | Tiered GPU VRAM / RAM / CPU / NVMe SSD MoE streaming inference architecture that inspired and pairs natively with ModelBank Engine's 4-tier serving topology. |
| **[vLLM](https://github.com/vllm-project/vllm)** | Apache-2.0 | High-throughput PagedAttention & prefix-cached GPU serving backend supported out of the box via `backend_type="vllm"`. |
| **[llama.cpp](https://github.com/ggml-org/llama.cpp)** | MIT | Portable C/C++ GGUF inference engine for CPU, Metal, and CUDA workstations supported natively via `backend_type="llama.cpp"`. |
| **[Unsloth](https://github.com/unslothai/unsloth)** | Apache-2.0 / LGPL | Memory-efficient LoRA / QLoRA fine-tuning acceleration used in offline RPO adapter evolution pipelines. |
| **[Hugging Face TRL & PEFT](https://github.com/huggingface/trl)** | Apache-2.0 | Preference optimization (`RPO` / `DPO`) and parameter-efficient LoRA adapter formats compatible with ModelBank Engine's `OfflineLoRAEvolver` JSONL exports. |
| **[SQLite (WAL + FTS5)](https://www.sqlite.org/)** | Public Domain | Battle-tested embedded ACID storage engine providing crash-proof WAL concurrency, zero-dependency FTS5 retrieval, and live online `.backup()` snapshots for Knowledge Capsules. |

All trademarks and project names belong to their respective owners. Inclusion here acknowledges open-source compatibility and gratitude and does not imply endorsement.

---

## Partnerships, Official Inference Hosting & Enterprise Support

ModelBank is **Apache-2.0 licensed — 100% free for commercial and enterprise production use with zero royalties**. We warmly welcome ecosystem collaborations across:

1. **Serverless Inference Cloud Providers** — Official verified hosted endpoints and managed inference partnerships for `ModelBank-MB1-Ultra` and `ModelBank Engine`.
2. **Hardware & Accelerator Vendors** — Joint kernel optimization, quantization co-design (FP8 / Dynamic GGUF / 4-tier offloading), and verified hardware benchmark publications.
3. **Enterprise Private Deployment, Air-Gapped Intranet Rollouts & Custom Fine-Tuning** — Dedicated architecture reviews, air-gapped intranet deployments, Knowledge Capsule governance, and custom domain RPO fine-tuning.

### Official Contacts & Channels

- **Website:** [https://modelbank.ai](https://modelbank.ai)
- **GitHub:** [https://github.com/modelbank-ai/modelbank](https://github.com/modelbank-ai/modelbank)
- **Hugging Face:** [https://huggingface.co/ModelBank](https://huggingface.co/ModelBank)
- **X / Twitter:** [https://x.com/MaxChinaMax](https://x.com/MaxChinaMax)
- **Email:** [modelbankai@gmail.com](mailto:modelbankai@gmail.com)
