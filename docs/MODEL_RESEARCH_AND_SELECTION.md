# Open-Source Model Research & Selection Report

## 1. Executive Summary

In accordance with Phase 11 requirements, this report evaluates and selects open-source and open-weight models to power a hybrid (local and hosted) multimodal inference architecture. This replaces closed proprietary APIs (Gemini, OpenAI) for evaluation benchmarking with verified open-weight models.

---

## 2. Host Hardware Profile & Constraints

Hardware diagnostic executed on the target deployment machine:
- **Operating System**: Windows (AMD64)
- **Processor**: AMD Athlon Silver 7120U with Radeon Graphics (2 CPU cores, 2 logical threads)
- **Physical Memory (RAM)**: 5.82 GB total (~2.5–3.5 GB available under operating system baseline)
- **GPU**: AMD Radeon 610M (Integrated GPU; no dedicated NVIDIA CUDA VRAM)
- **PyTorch/CUDA Acceleration**: None (CPU-only execution for local inference)

### Architectural Implications
1. **Local Inference Constraints**: Running models with >2B parameters unquantized in PyTorch on a 2-core CPU with <6 GB RAM causes severe system memory exhaustion (OOM), swap thrashing, or extreme latency (>120s per inference). Local execution must strictly target ultra-compact architectures (<=1B parameters, or quantized GGUF/ONNX) or lightweight audio models (`whisper-tiny` @ 39M params).
2. **Hosted Inference Strategy**: High-capability open-weight models (e.g. `Qwen2-VL-7B-Instruct`, `Qwen2.5-7B-Instruct`, `Llama-3.2-Vision`) are best routed through hosted open-source endpoints:
   - **Hugging Face Serverless Inference API** (free tier with `HF_TOKEN` / `HUGGINGFACE_API_KEY`)
   - **Hugging Face Dedicated Endpoints** / **TGI**
   - **Local/Remote OpenAI-Compatible Endpoints** (Ollama, vLLM, LM Studio) via `OPEN_SOURCE_BASE_URL`.

---

## 3. Multimodal Candidate Model Evaluation

### A. Vision-Language Models (VLM)

| Model | Parameters | License | Local RAM Required | Hosted Availability | Modality & Role | Recommendation |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Qwen/Qwen2-VL-2B-Instruct** | 2.2B | Apache 2.0 | ~4.5 GB (fp16) / ~2 GB (int4) | High (HF Inference API) | Image, OCR, multi-image, video frames | **Primary Hosted / High-tier Local** |
| **HuggingFaceTB/SmolVLM-Instruct** | 2.2B / 500M / 256M | Apache 2.0 | ~1.2 GB (SmolVLM-500M) | High (HF Hub) | Lightweight on-device visual QA | **Primary Constrained Local** |
| **meta-llama/Llama-3.2-11B-Vision-Instruct** | 11B | Llama 3.2 Community | ~22 GB (fp16) | High (HF Dedicated / Provider) | High-res image understanding, complex reasoning | **Hosted Only** |
| **OpenGVLab/InternVL2-2B** | 2.2B | Apache 2.0 | ~4.5 GB | Moderate | OCR, document understanding | Secondary Alternative |

### B. Text Generation / Instruction Models

| Model | Parameters | License | Local RAM Required | Hosted Availability | Role & Strengths | Recommendation |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Qwen/Qwen2.5-1.5B-Instruct** | 1.54B | Apache 2.0 | ~3.0 GB (fp16) / ~1.2 GB (int4) | High (HF Inference API) | Grounded captioning, JSON formatting, high instruction adherence | **Primary General Text (Local & Hosted)** |
| **Qwen/Qwen2.5-7B-Instruct** | 7.6B | Apache 2.0 | ~15 GB (fp16) | High (HF Inference API) | High-nuance stylistic adaptation, multi-variant generation | **Primary Hosted Text** |
| **meta-llama/Llama-3.2-1B-Instruct** | 1.2B | Llama 3.2 Community | ~2.5 GB (fp16) / ~1.0 GB (int4) | High (HF Inference API) | Fast instruction following, concise social copy | **Alternative Local Text** |
| **google/gemma-2-2b-it** | 2.6B | Gemma Terms of Use | ~5.2 GB (fp16) | High | Balanced safety and text synthesis | Secondary Alternative |

### C. Speech & Audio Models

| Model | Parameters | License | Local RAM Required | Hosted Availability | Role & Strengths | Recommendation |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **openai/whisper-tiny** | 39M | MIT | ~200 MB | Universal | Ultra-fast local transcription, low latency | **Primary Local Speech** |
| **openai/whisper-base** | 74M | MIT | ~350 MB | Universal | Balanced accuracy/footprint for general audio | **Secondary Local Speech** |
| **openai/whisper-large-v3-turbo** | 809M | MIT | ~1.6 GB | High (HF Inference API) | Multilingual transcription, high acoustic fidelity | **Primary Hosted Speech** |

### D. Video & Composite Understanding

For open-source video evaluation:
- **Composite Pipeline**: Frame extraction (via existing FFmpeg pipeline) + VLM visual analysis per keyframe + Whisper speech transcription.
- **Provenance Transparency**: Every visual observation is tagged with keyframe time offset (`t=X.Xs`), and speech is timestamped by segment.

---

## 4. Unified Hybrid Architecture Specification

### Provider Designations
1. **`hf-hosted`** (Hosted Hugging Face Inference):
   - Uses Hugging Face Inference API / Router (`https://api-inference.huggingface.co` or `https://router.huggingface.co/hf-inference/models`).
   - Requires `HUGGINGFACE_API_KEY` (or `HF_TOKEN`).
   - Transparent latency, token count, and rate limit handling.
2. **`hf-local`** (Local Execution):
   - Uses local runtime with lazy loading and explicit hardware checks.
   - Fallback to lightweight models or gracefully fails closed with precise memory diagnostics if local hardware cannot accommodate model weights.
3. **`open-source`** (Unified Router):
   - Automatically resolves to `hf-hosted` when API key is present or `hf-local` when offline, respecting operator preference.
   - Also supports custom OpenAI-compatible OSS endpoints via `OPEN_SOURCE_BASE_URL` (Ollama, vLLM).

---

## 5. Decision Matrix & Defaults

| Modality | Default Model Identifier | Hosting | Fallback / Local Alternative |
| :--- | :--- | :--- | :--- |
| **Vision** | `Qwen/Qwen2-VL-2B-Instruct` | Hosted HF API | `HuggingFaceTB/SmolVLM-Instruct` (Local) |
| **Text Generation** | `Qwen/Qwen2.5-1.5B-Instruct` | Hosted HF API | `Qwen/Qwen2.5-1.5B-Instruct` (Local GGUF/CPU) |
| **Audio Transcription** | `openai/whisper-tiny` | Local CPU | `openai/whisper-large-v3-turbo` (Hosted) |
| **Video Understanding** | Composite Keyframe + VLM | Hosted / Local | Modular Frame Extraction Pipeline |
