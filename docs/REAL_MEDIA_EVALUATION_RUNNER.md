# Real-Media Evaluation Runner & Live Provider Execution Guide

## 1. Overview & Architecture

The Real-Media Evaluation Runner provides an end-to-end evaluation layer that connects genuine media files to the multimodal AI understanding, evidence construction, caption generation, factual grounding, quality evaluation, and database persistence pipelines.

```
┌────────────────────────┐
│ Verified Media Fixture │
└───────────┬────────────┘
            │ 1. Validate sample, license, and fixture path
            ▼
┌────────────────────────┐
│   Media Ingestion &    │
│  Deep Byte Inspection  │ (Image / Video / Audio / Carousel)
└───────────┬────────────┘
            │ 2. Store in LocalStorage + DB Collection / Asset
            ▼
┌────────────────────────┐
│  Media Understanding   │ (Vision / Video / Transcription / Acoustic)
└───────────┬────────────┘
            │ 3. Extract observations, OCR, transcripts
            ▼
┌────────────────────────┐
│ Evidence Construction  │
│      & Provenance      │ (UnifiedMediaEvidence: Normalization & Fusion)
└───────────┬────────────┘
            │ 4. Build generation plan
            ▼
┌────────────────────────┐
│   Caption Generation   │ (Gemini / OpenAI / Mock provider adapter)
└───────────┬────────────┘
            │ 5. Validate factual claims & assess quality
            ▼
┌────────────────────────┐
│ Grounding & Quality    │ (Grounding rate, hallucination rate,
│       Metrics          │  semantic relevance, context, adherence)
└───────────┬────────────┘
            │ 6. Persist complete run, samples, and comparisons
            ▼
┌────────────────────────┐
│ Database & Human Review│ (SQLite / Postgres repo + Human review workflow)
└────────────────────────┘
```

---

## 2. Supported Modalities per Provider

| Provider | Image | Carousel | Video | Audio (Speech) | Audio (Acoustic Scene) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Gemini** | Supported (`GeminiVisionProvider`) | Supported (`GeminiVisionProvider`) | Supported (`GeminiVideoProvider`) | Supported (`GeminiTranscriptionProvider`) | Supported (`GeminiAudioUnderstandingProvider`) |
| **OpenAI** | Supported (`OpenAIVisionProvider`) | Supported (`OpenAIVisionProvider`) | **Unsupported** (Explicitly flagged) | Supported (`OpenAIWhisperProvider`) | **Unsupported** (Explicitly flagged) |
| **Mock** | Supported (Deterministic test) | Supported (Deterministic test) | Supported (Deterministic test) | Supported (Deterministic test) | Supported (Deterministic test) |

> **Modality Safety Rule**: If a provider does not support a modality (such as OpenAI on video), the runner records the sample status as `unsupported` with the exact rationale. It never fabricates outputs or silently switches providers.

---

## 3. Sample Execution States

The runner tracks explicit execution states for every sample:

- `pending`: Registered in the dataset, awaiting processing.
- `running`: Actively undergoing media understanding or caption generation.
- `completed`: Successfully processed through understanding, caption generation, grounding, and evaluation.
- `failed`: Terminated with an error (e.g. corrupt fixture, provider timeout, invalid credentials, persistence failure).
- `skipped`: Intentionally bypassed due to unverified license or operator filter.
- `unsupported`: The requested AI provider lacks capabilities for this modality.

Failed and unsupported samples are **never dropped** from aggregate reports; they are explicitly counted and reported with full error diagnostics.

---

## 4. Operator Commands (PowerShell)

All commands should be executed from the `ai-social-content/backend` directory.

### A. Provider Configuration Check
```powershell
.\scripts\check_provider_config.ps1
```

### B. Validate Real Dataset Readiness
```powershell
.\scripts\validate_real_dataset.ps1
```

### C. One-Sample Execution Workflow
Run a specific verified sample using mock execution (deterministic dry run):
```powershell
.\scripts\run_real_sample.ps1 -SampleId "REAL_IMG_001" -Provider "mock"
```

Run a specific sample using live Gemini execution (requires `GEMINI_API_KEY` in `.env`):
```powershell
.\scripts\run_real_sample.ps1 -SampleId "REAL_IMG_001" -Provider "gemini" -Live
```

Run a specific sample with single-variant captioning (disabling multi-variant generation):
```powershell
.\scripts\run_real_sample.ps1 -SampleId "REAL_IMG_001" -Provider "mock" -DisableVariants
```

Run against a custom real dataset manifest:
```powershell
.\scripts\run_real_sample.ps1 -SampleId "REAL_IMG_001" -Provider "mock" -DatasetPath "path\to\custom_dataset.json"
```

### D. Full Dataset Evaluation
Run all verified samples in the real dataset using mock execution:
```powershell
.\scripts\run_real_evaluation.ps1 -Provider "mock"
```

Run all verified samples using live Gemini:
```powershell
.\scripts\run_real_evaluation.ps1 -Provider "gemini" -Live
```

### E. Cross-Provider Comparison
Compare two or more completed evaluation runs by Run ID:
```powershell
.\scripts\compare_providers.ps1 -RunIds "run-uuid-1", "run-uuid-2"
```

---

## 5. REST API Interface

### Run Real Evaluation Benchmark
- **Endpoint**: `POST /api/v1/evaluation/real-runs`
- **Query Parameters**:
  - `sample_ids` (optional): list of sample IDs to evaluate
  - `dataset_path` (optional): path to custom dataset JSON
- **Body**:
  ```json
  {
    "provider": "mock",
    "model_id": "mock-v1",
    "live": false,
    "platform": "instagram",
    "objective": "engagement",
    "audience": "general",
    "tone": "friendly",
    "variant_count": 3
  }
  ```

### Run Exactly One Sample
- **Endpoint**: `POST /api/v1/evaluation/real-runs/one?sample_id=REAL_IMG_001`
- **Body**: Same `EvaluationConfig` JSON.

### Compare Provider Runs
- **Endpoint**: `POST /api/v1/evaluation/compare`
- **Body**: `["run-uuid-1", "run-uuid-2"]`
- **Returns**: Deep comparison comparing media understanding, evidence items, grounding rate, hallucination rate, semantic relevance, instruction adherence, human review ratings, latency, and token usage.

---

## 6. Live Execution Safety & Guardrails

1. **Explicit `-Live` / `live: true` Requirement**: Live API calls are never made unless explicitly requested. Default is mock execution.
2. **Pre-flight Credential Verification**: If live mode is enabled without the required `GEMINI_API_KEY` or `OPENAI_API_KEY`, execution halts immediately with a clear error.
3. **No Automatic Provider Switching**: If a provider fails or lacks a modality, the system never silently redirects the request to another provider.
4. **No Credential Leakage**: API keys are sanitized from error messages and logs using `safe_provider_message`.
5. **No Synthetic Fallback in Live Mode**: Live execution strictly rejects synthetic evaluation samples.

---

## 7. Failure Recovery

- **Missing Fixture**: Check the sample's `fixture_path` in `evaluation_dataset_real.json` and ensure the file exists.
- **Provider Timeout**: Network latency or provider queuing triggers a timeout error recorded on the sample result. Re-running the sample with `run_real_sample.ps1` produces a new independent execution record.
- **Rate Limit (HTTP 429)**: The provider adapter marks the error as retryable; wait for the rate limit reset window or adjust concurrency.
- **Database Persistence**: Runs and samples use atomic SQLite / PostgreSQL transactions; failed requests roll back storage and records cleanly.
