# Multimodal AI Caption Generation Platform — Project Handover & Release Candidate Report

**Document Version:** 1.0.0-RC  
**Date:** November 2026  
**Status:** Release Candidate (RC) — Ready for Controlled Single-Tenant Deployment  
**Audience:** Engineering Leadership, ML/Platform Engineers, Operations  

---

## 1. Executive Summary & Verification State

The Multimodal AI Caption Generation Platform has completed its final engineering closure audit, validation, and hardening. All pipeline stages—from media ingestion and metadata validation through evidence construction, caption generation, grounding verification, and evaluation—have been reviewed and tested.

### Verification Summary
- **Backend Test Suite:** `225 passed, 1 skipped` (31.77s execution time across all modules).
- **Frontend Unit Tests:** `1 passed` (Vitest/JSDOM component tests).
- **Frontend Production Build:** Passed (`tsc -b && vite build`, bundle gzip: 128.12 kB JS, 4.32 kB CSS).
- **Open-Source Model Integration:** Validated across unified router (`hf-hosted`, `hf-local`, `open-source`, `huggingface`).
- **Hardware Preflight Safeguards:** Hardware-aware memory and platform checks enforced. Low-memory environments (e.g. AMD Athlon Silver with <1 GB available RAM) safely fail-closed with actionable diagnostics.
- **Inference Integrity & Attribution Hardened:**
  - Mock executions explicitly marked with `execution_mode: "mock"`, `actual_provider: "mock"`, `actual_model: "mock-v1"`.
  - Fallback executions stamped as `execution_mode: "fallback"`, `provider: "fallback"`, `model_id: "deterministic-grounded-fallback"`.
  - No synthetic/deterministic output is ever stamped as genuine live model inference.
  - Evaluation metric disclaimers rendered in the UI explaining that grounding verification is deterministic while semantic/context relevance are lexical heuristics.

---

## 2. Complete Architecture & Tech Stack

```
                          +------------------------+
                          |   React + TypeScript   |
                          |   Vite / Tailwind CSS  |
                          +-----------+------------+
                                      | HTTP / REST
                                      v
                          +------------------------+
                          |     FastAPI Backend    |
                          | (Pydantic v2 / AnyIO)  |
                          +-----------+------------+
                                      |
         +----------------------------+----------------------------+
         |                            |                            |
         v                            v                            v
+------------------+        +-------------------+        +--------------------+
|  Media Pipeline  |        | Evidence Engine   |        | AI Generation &    |
| - FFmpeg/FFprobe |        | - Direct Observ.  |        | Verification       |
| - EXIF & Metadata|        | - OCR / Detected  |        | - Hugging Face     |
| - Local Storage  |        | - Contradictions  |        | - Open-Source Ctx  |
+------------------+        | - Versioned Pkgs  |        | - Grounding / NLI  |
                            +-------------------+        | - Quality Metrics  |
                                                         +--------------------+
                                      |
                                      v
                          +------------------------+
                          |   SQLite Repository    |
                          |  (WAL Mode / ACID)     |
                          +------------------------+
```

### Core Technologies
- **Backend:** Python 3.10+, FastAPI 0.115+, Pydantic v2, SQLAlchemy 2.0, AnyIO, HTTPX.
- **Frontend:** React 18, TypeScript 5, Vite 5, Tailwind CSS, TanStack React Query, Lucide Icons.
- **Storage & Database:** SQLite with WAL (Write-Ahead Logging), local file storage backend with UUID hashing.
- **Media Engine:** FFmpeg & FFprobe (configurable paths via environment variables).
- **Inference Architecture:**
  - **Hosted OSS:** Hugging Face Router (`https://router.huggingface.co/hf-inference/models` & `/v1/chat/completions`) and compatible OpenAI-style local servers (vLLM, Ollama, TGI).
  - **Local OSS:** PyTorch + Transformers on-device inference (`SmolVLM-Instruct`, `Qwen2.5-1.5B-Instruct`) with strict memory preflight checks (`MEMORYSTATUSEX` on Windows, `sysconf` on POSIX).
  - **Mock / Baseline:** Deterministic offline execution for zero-credential CI/CD and reproducible testing.

---

## 3. Supported Media Types & Understanding Pipeline

| Media Type | Processing Pipeline | Output Extracted |
| :--- | :--- | :--- |
| **Single Image** | EXIF extraction, dimension normalization, vision analysis | Dominant colors, objects, environment, setting, style, camera metadata |
| **Multi-Image / Carousel** | Per-slide inspection, order preservation, cross-slide continuity | Sequential narrative, cross-slide transitions, progressive evidence |
| **Video with Audio** | FFprobe stream separation, keyframe extraction, audio transcription | Visual scenes, speech transcript, acoustic events (music/speech), temporal sync |
| **Silent Video** | Visual stream analysis, motion detection, silent flag tagging | Visual scene sequence, pacing, silence tag (avoids hallucinated audio claims) |
| **Standalone Audio** | Audio format decoding, Whisper transcription, music/speech tagging | Spoken dialogue, transcript confidence, background music, sound classifications |

---

## 4. End-to-End Pipeline Workflow

```
[Media Upload]
      │
      ▼
[Validation & Metadata Extraction] ──> Enforces mime-types, size limits, EXIF/FFprobe checks
      │
      ▼
[Modality Understanding] ────────────> Vision, Audio, Video, or Carousel analyzers
      │
      ▼
[Unified Evidence Construction] ────> Produces structured observations (Direct, Inferred, OCR)
      │                                Detects internal contradictions across modalities
      ▼
[Human Review & Override] ───────────> (Optional) User adjusts or approves extracted evidence
      │
      ▼
[Content Strategy Plan] ─────────────> Builds angle, core message, audience focus, prohibited claims
      │
      ▼
[Caption Generation] ────────────────> Executes configured AI Provider (Hosted OSS / Local / Mock)
      │                                Implements deterministic fallback if provider offline
      ▼
[Grounding Validation] ──────────────> Compares claims against approved evidence package
      │                                Classifies into Supported, Unsupported, Contradicted
      ▼
[Quality Assessment] ────────────────> Evaluates instruction adherence, length, tone, hashtags, CTA
      │
      ▼
[Persistence & History] ─────────────> ACID persistence in SQLite; accessible in Dashboard
```

---

## 5. Model Provider Setup & Configuration

### A. Environment Configuration (`.env`)
```bash
# Core Application
APP_ENV=production
DEBUG=false
DATABASE_URL=sqlite:///./caption_generator.db
STORAGE_DIR=./storage
CORS_ORIGINS=["http://localhost:8080","http://localhost:5173"]

# Open-Source Inference Configuration
HF_EXECUTION_MODE=hosted                      # "hosted" or "local"
HF_TOKEN=hf_your_actual_token_here            # Hugging Face User Access Token
HUGGINGFACE_API_KEY=hf_your_actual_token_here

# Hosted / Router Models
HF_VISION_MODEL=google/siglip-base-patch16-224
HF_TEXT_MODEL=Qwen/Qwen2.5-1.5B-Instruct
HF_AUDIO_MODEL=openai/whisper-tiny

# Custom Open-Source Endpoints (vLLM, Ollama, TGI)
OPEN_SOURCE_BASE_URL=                         # e.g. "http://localhost:11434/v1"

# External Legacy Adapters (Excluded from OSS benchmark)
GEMINI_API_KEY=
OPENAI_API_KEY=
```

### B. Hardware Requirements for Local Inference (`hf-local`)
- **Minimum RAM for `SmolVLM` / `Qwen2.5-1.5B`:** 8.0 GB Physical RAM with ≥4.0 GB free memory.
- **GPU:** CUDA-compatible NVIDIA GPU with ≥6 GB VRAM recommended for reasonable generation speeds; CPU execution is functional but high-latency (10–60s/variant).
- **Low-Memory Devices:** Systems with ≤6 GB total RAM (or <2 GB free) will be halted by `_check_local_environment()` to prevent system Out-Of-Memory thrashing or OS freezing. Use `hf-hosted` mode on constrained machines.

---

## 6. Real-Media Evaluation & Benchmark Reproducibility

### A. Dataset Setup
1. Dataset manifest is located at `backend/app/evaluation/real_dataset.json`.
2. Fixture files must be placed in `backend/fixtures/` and verified with genuine CC/public-domain licenses (`CC0`, `CC-BY-4.0`, `CC-BY-SA-4.0`, or `Public Domain`).
3. To validate all real fixtures and licenses before running benchmarks:
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe scripts/validate_real_dataset.py
   ```

### B. Execution Modes & CLI Runners
- **Run Full Benchmark (Mock Baseline):**
  ```powershell
  .\.venv\Scripts\python.exe -m app.evaluation.real_runner --provider mock
  ```
- **Run One Sample (Hosted OSS Live):**
  ```powershell
  .\.venv\Scripts\python.exe -m app.evaluation.real_runner --provider hf-hosted --sample-id REAL_IMG_001 --live
  ```
- **Compare Model Runs:**
  ```powershell
  .\.venv\Scripts\python.exe -m app.evaluation.real_runner --compare <RUN_ID_1> <RUN_ID_2>
  ```

---

## 7. Known Operational Boundaries & Deployment Scope

### Deployment Target
- **Intended Scope:** Single-tenant / controlled workgroup deployment.
- **Multi-Tenant RBAC:** True multi-tenant user isolation, role-based access control (RBAC), and user login flows are **out of scope** for this release. All uploaded assets and evaluation runs are shared within the single deployment workspace.
- **Network Boundaries:** In sandboxed Windows environments, ensure local loopback networking is permitted if hosting behind an internal reverse proxy.

---

## 8. Release Candidate Handover Checklist

- [x] All 225 backend unit and integration tests passing.
- [x] Frontend unit tests passing and production build verified.
- [x] Docker compose configuration updated with all open-source inference variables.
- [x] Attribution integrity verified: No mock or fallback output misattributed to live models.
- [x] Fail-closed validation for real-media benchmarks and API token preflights.
- [x] Lexical heuristics disclaimer surfaced in Evaluation Dashboard.
- [x] Complete documentation and handover guide published.
