# Multimodal AI Platform: Open-Source Model Architecture & Benchmark Guide

## 1. Overview & Strategy

This platform implements a **hybrid open-source model inference architecture** for multimodal content understanding and grounded caption generation. This replaces closed proprietary APIs (Gemini, OpenAI) for evaluation benchmarking with verified open-weight models.

The system supports:
1. **Hosted Open-Source Execution (`hf-hosted`)**: High-performance inference via the Hugging Face Inference API / Routers or custom OpenAI-compatible OSS endpoints (Ollama, vLLM, TGI).
2. **Local On-Device Execution (`hf-local`)**: Local PyTorch/transformers inference with hardware checks, memory safeguards, and device mapping (`cpu` vs `cuda`).
3. **Unified Router (`open-source` / `huggingface`)**: Dynamic routing between hosted and local execution based on environment tokens, configuration, and hardware capabilities.

---

## 2. Model Portfolio & Modality Matrix

| Modality | Primary Hosted Model | Primary Local Model | License | Capabilities |
| :--- | :--- | :--- | :--- | :--- |
| **Vision (Image/Carousel)** | `Qwen/Qwen2-VL-2B-Instruct` | `HuggingFaceTB/SmolVLM-Instruct` | Apache 2.0 | Object detection, OCR, scene description, setting, mood |
| **Text Generation** | `Qwen/Qwen2.5-1.5B-Instruct` | `Qwen/Qwen2.5-1.5B-Instruct` (GGUF/fp16) | Apache 2.0 | Multi-variant caption synthesis, strict JSON format, claim attribution |
| **Speech-to-Text** | `openai/whisper-large-v3-turbo` | `openai/whisper-tiny` (39M) | MIT | Segment-level timestamping, multilingual speech transcription |
| **Audio Classification** | `MIT/ast-finetuned-audioset` | `MIT/ast-finetuned-audioset` | BSD-3-Clause | Speech detection, music detection, acoustic event identification |
| **Video Understanding** | Composite Keyframe + VLM + Whisper | Composite Keyframe + Local VLM | Mixed | Temporal scene understanding, event detection, transcription |

---

## 3. Host Hardware Profile & Resource Management

Target system hardware diagnostics:
- **CPU**: AMD Athlon Silver 7120U with Radeon Graphics (2 CPU cores, 2 threads)
- **RAM**: 5.82 GB total (~2.5–3.5 GB available)
- **GPU**: AMD Radeon 610M (integrated; no CUDA VRAM)
- **Torch/CUDA**: None (CPU-only execution for local models)

### Safeguards Implemented:
1. **Memory Budget Verification**: Local execution detects missing dependencies (`torch`, `transformers`) or insufficient memory and fails closed with actionable diagnostics rather than crashing or freezing the host system.
2. **Recommended Local Models**: Restricted to ultra-compact models (`SmolVLM-256M`, `SmolVLM-500M`, `whisper-tiny` @ 39M parameters).
3. **Hosted Inference Preference**: `HF_EXECUTION_MODE="auto"` routes to hosted endpoints when `HUGGINGFACE_API_KEY`, `HF_TOKEN`, or `OPEN_SOURCE_BASE_URL` is configured.

---

## 4. Configuration Reference

Set in `.env` or system environment:

```env
# Hugging Face / Open-Source Settings
HUGGINGFACE_API_KEY=hf_your_token_here
# or HF_TOKEN=hf_your_token_here

# Execution mode: "auto" (default) | "hosted" | "local"
HF_EXECUTION_MODE=auto

# Model Identifiers
HF_VISION_MODEL=Qwen/Qwen2-VL-2B-Instruct
HF_TEXT_MODEL=Qwen/Qwen2.5-1.5B-Instruct
HF_AUDIO_MODEL=openai/whisper-tiny

# Optional: Custom OpenAI-compatible open-source serving endpoint (e.g. Ollama or vLLM)
OPEN_SOURCE_BASE_URL=http://localhost:11434/v1

# Compute device: "cpu" | "cuda" | "auto"
OPEN_SOURCE_DEVICE=cpu
OPEN_SOURCE_PRECISION=float32
```

---

## 5. Verification & Operator PowerShell Scripts

### Configuration Check
Inspect currently configured credentials and model parameters (secrets remain masked):
```powershell
.\scripts\check_provider_config.ps1
```

### Run Real Sample Benchmark
Run a specific verified sample through open-source execution:
```powershell
# Mock simulation (deterministic baseline)
.\scripts\run_open_source_benchmark.ps1 -Provider "hf-hosted" -SampleId "REAL_IMG_001"

# Live execution with configured Hugging Face token
.\scripts\run_open_source_benchmark.ps1 -Provider "hf-hosted" -SampleId "REAL_IMG_001" -Live

# Local execution
.\scripts\run_open_source_benchmark.ps1 -Provider "hf-local" -SampleId "REAL_IMG_001"
```

### Provider Comparison
Compare evaluation results across multiple runs:
```powershell
.\scripts\compare_providers.ps1 -RunIds "run_mock_001", "run_oss_001"
```

---

## 6. Test Results Summary

- **Backend Unit & Integration Tests**: 221 passed, 1 skipped (`test_ffprobe.py` when ffprobe binary is not in PATH).
- **Phase 11 Open-Source Provider Tests**: 16 passed.
- **Frontend Vitest Tests**: 1 passed (`src/App.test.tsx`).
- **Frontend Production Build**: Passed (`built in 18.98s`, zero TypeScript errors).
- **Fail-Closed Safety**: Verified — live execution requires credentials; pending fixtures fail closed without mock substitution.
