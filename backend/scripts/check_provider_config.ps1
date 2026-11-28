$ErrorActionPreference = "Stop"

Set-Location (Split-Path -Parent $PSScriptRoot)
& .\.venv\Scripts\python.exe -c "
from app.core.config import get_settings
s = get_settings()
print({
    'gemini_configured': bool(s.GEMINI_API_KEY),
    'openai_configured': bool(s.OPENAI_API_KEY),
    'huggingface_configured': bool(s.hf_api_token),
    'open_source_endpoint': bool(s.OPEN_SOURCE_BASE_URL),
    'hf_execution_mode': s.HF_EXECUTION_MODE,
    'hf_vision_model': s.HF_VISION_MODEL,
    'hf_text_model': s.HF_TEXT_MODEL,
    'hf_audio_model': s.HF_AUDIO_MODEL,
    'mock_mode': s.MOCK_AI_PROVIDERS,
})
"
