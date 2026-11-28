$ErrorActionPreference = "Stop"

Set-Location (Split-Path -Parent $PSScriptRoot)
& .\.venv\Scripts\python.exe -c "
from app.evaluation.runner import load_real_evaluation_dataset
samples = load_real_evaluation_dataset()
print('READY', len(samples))
"
