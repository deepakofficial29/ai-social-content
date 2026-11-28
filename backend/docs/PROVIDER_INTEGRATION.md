# Provider Integration

## Provider support

### Gemini

The Gemini implementation supports configured vision, video, transcription, audio-understanding and text-generation models through the `google-genai==1.0.0` SDK. All modalities use `google.genai.Client` and `client.models.generate_content`; the legacy `google-generativeai` SDK is not used. Verify the selected model's supported input modalities before configuring it; `gemini-3.8-flash` supports text, image, audio and video input.

Temporary 429, 5xx and network-timeout failures receive at most two retries with exponential backoff. Invalid credentials, unsupported models, and explicit exhausted-quota responses are not retried. Provider failures preserve their sanitized message, HTTP status, retryability and affected modality in evidence/API responses.

### OpenAI

OpenAI supports:

- Whisper transcription.
- Text generation through Chat Completions.
- Single and multiple image vision through Chat Completions base64 image inputs.
- No direct video provider is registered. Video is handled by Gemini or preprocessing plus another supported modality.

OpenAI does not currently register a direct video or general audio-understanding provider.

## Credentials

Set credentials only in server environment variables:

```text
GEMINI_API_KEY=
OPENAI_API_KEY=
```

Models are configured with `GEMINI_*_MODEL`, `OPENAI_WHISPER_MODEL`, `OPENAI_VISION_MODEL` and `OPENAI_TEXT_MODEL`.

## Mock mode

Set `MOCK_AI_PROVIDERS=true` only for local or test execution. Production configuration rejects mock mode. Mock providers must never be presented as real provider output.

## Live testing

Ordinary tests never make paid provider calls. An opt-in live test gate exists and is skipped unless `RUN_LIVE_PROVIDER_TESTS=1` plus credentials are configured:

```powershell
$env:RUN_LIVE_PROVIDER_TESTS="1"
$env:GEMINI_API_KEY="..."
python -m pytest tests/test_phase8_providers.py -q
```
