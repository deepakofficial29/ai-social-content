# Real Validation Execution Sequence

## 1. Validate the dataset

```powershell
cd .\backend
.\scripts\validate_real_dataset.ps1
```

The current placeholder is expected to return a license or fixture failure.

## 2. Add one real image

Place one licensed file under `backend\fixtures\real\image\`, update `evaluation_dataset_real.json`, and run the validator.

## 3. Run provider configuration checks

```powershell
.\scripts\check_provider_config.ps1
```

Do not print credential values.

## 4. Start the application

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## 5. Check the real dataset API

```powershell
Invoke-RestMethod "http://localhost:8000/api/v1/evaluation/real-dataset"
```

## 6. Inspect evidence manually

Use `/api/v1/evidence/{collection_id}` after uploading the real fixture through `/api/v1/media/upload`.

## 7. Submit human reviews

Use the procedure in `HUMAN_REVIEW_EXECUTION_KIT.md`.

## 8. Persist and compare

```powershell
Invoke-RestMethod "http://localhost:8000/api/v1/evaluation/runs"
Invoke-RestMethod "http://localhost:8000/api/v1/evaluation/runs/<run-id>/statistics"
```

## 9. Expand gradually

Add 10 verified fixtures, then 30–50 fixtures. Do not proceed with a provider benchmark until all fixtures have verified licenses and facts.
