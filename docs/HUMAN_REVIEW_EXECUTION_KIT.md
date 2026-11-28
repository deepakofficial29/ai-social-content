# Human Review Execution Kit

## Reviewer procedure

For each generated variant:

1. Inspect the original media fixture.
2. Inspect the supporting evidence package.
3. Mark any unsupported identity, location, object, activity, event or number.
4. Score factual correctness, readability, naturalness, usefulness and brand suitability from 1 to 5.
5. List unsupported claims.
6. Add comments and submit independently.

## Scoring

- 5: Strong/accurate
- 4: Mostly strong, minor issue
- 3: Mixed
- 2: Weak or materially uncertain
- 1: Incorrect or unusable

Human evaluation is authoritative for this review, while automated metrics remain estimates.

## Submit a review

Replace placeholders:

```powershell
$body = @{
  reviewer_id = "reviewer-1"
  factual_correctness = 5
  grounding = 5
  semantic_relevance = 4
  context_relevance = 4
  instruction_adherence = 5
  readability = 5
  naturalness = 4
  usefulness = 5
  brand_suitability = 4
  unsupported_claims = @()
  notes = "Independent review"
} | ConvertTo-Json

Invoke-RestMethod -Method Post `
  -Uri "http://localhost:8000/api/v1/evaluation/runs/<run-id>/samples/<sample-id>/human-review" `
  -ContentType "application/json" `
  -Body $body
```
