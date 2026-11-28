# Real Provider Configuration

Configuration is server-side. Never put provider keys in frontend environment variables or API request bodies.

## Gemini

Set a key in the current PowerShell process:

```powershell
$env:GEMINI_API_KEY = Read-Host "Enter Gemini API key"
$env:GEMINI_VISION_MODEL = "gemini-2.0-flash"
$env:GEMINI_VIDEO_MODEL = "gemini-2.0-flash"
$env:GEMINI_AUDIO_MODEL = "gemini-2.0-flash"
$env:GEMINI_TEXT_MODEL = "gemini-2.0-flash"
$env:TEXT_GENERATION_PROVIDER = "gemini"
```

Validate without printing the key:

```powershell
cd .\backend
.\scripts\check_provider_config.ps1
```

## OpenAI

```powershell
$env:OPENAI_API_KEY = Read-Host "Enter OpenAI API key"
$env:OPENAI_WHISPER_MODEL = "whisper-1"
$env:OPENAI_VISION_MODEL = "gpt-4o-mini"
$env:OPENAI_TEXT_MODEL = "gpt-4o-mini"
$env:TEXT_GENERATION_PROVIDER = "openai"
```

Validate:

```powershell
cd ..\backend
.\scripts\check_provider_config.ps1
```

## Disable live execution

```powershell
$env:GEMINI_API_KEY = ""
$env:OPENAI_API_KEY = ""
$env:MOCK_AI_PROVIDERS = "true"
```

Live calls are still blocked by the evaluation runner until real-media fixture execution is implemented.
