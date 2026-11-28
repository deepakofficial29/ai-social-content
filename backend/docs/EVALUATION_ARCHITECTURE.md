# AI Evaluation Architecture

Phase 9 separates automated estimates from human review and generation provenance.

- `app/evaluation/metrics.py` computes independently measurable metrics.
- `app/evaluation/runner.py` loads the dataset and executes sample evaluations.
- `app/schemas/evaluation.py` defines runs, samples, raw evidence and human reviews.
- `app/database/models.py` persists evaluation runs and sample results.
- `app/api/routes/evaluation.py` exposes dataset, run and sample APIs.

Mock runs are labelled `mock`. Live runs are labelled `real` only by explicit opt-in configuration and real provider execution.
