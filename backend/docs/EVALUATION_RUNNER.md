# Evaluation Runner

Start the mock 50-sample run:

```powershell
Invoke-RestMethod -Method Post `
  -Uri "http://localhost:8000/api/v1/evaluation/runs" `
  -ContentType "application/json" `
  -Body '{"provider":"mock","model_id":"mock-v1","platform":"instagram","objective":"engagement","audience":"general","tone":"friendly","language":"english","variant_count":3,"live":false}'
```

Dataset:

```powershell
Invoke-RestMethod "http://localhost:8000/api/v1/evaluation/dataset"
```

Provider live calls require explicit credentials and must set `"live": true` only after provider configuration is reviewed. Ordinary tests never call paid providers.

Live real-dataset validation is opt-in:

```powershell
$env:GEMINI_API_KEY="<server-only credential>"
$env:OPENAI_API_KEY="<server-only credential>"
$env:RUN_LIVE_PROVIDER_TESTS="1"
```

Do not set `"live": true` until a real fixture dataset passes license and fixture validation. Credentials must remain in server environment variables and never be passed in API bodies or frontend configuration.
