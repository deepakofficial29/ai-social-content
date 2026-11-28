"""Phase 9 reproducible AI evaluation APIs."""

from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.core.exceptions import EvaluationNotFoundError
from app.database import repository as repo
from app.evaluation.real_runner import (
    compare_evaluation_runs,
    execute_one_sample,
    run_real_evaluation,
)
from app.evaluation.runner import (
    evaluation_statistics,
    load_evaluation_dataset,
    load_real_evaluation_dataset,
    run_evaluation,
)
from app.schemas.common import APIResponse
from app.schemas.evaluation import (
    EvaluationConfig,
    EvaluationComparison,
    EvaluationRun,
    EvaluationSample,
    EvaluationSampleResult,
    HumanReview,
)

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


@router.get("/dataset", response_model=APIResponse[list[EvaluationSample]])
def get_dataset():
    return APIResponse.ok("Evaluation dataset retrieved", data=load_evaluation_dataset())


@router.get("/real-dataset", response_model=APIResponse[list[EvaluationSample]])
def get_real_dataset():
    try:
        samples = load_real_evaluation_dataset()
    except ValueError as exc:
        from app.core.exceptions import AppError
        return APIResponse.fail(
            "Real evaluation dataset is not ready",
            "REAL_DATASET_NOT_READY",
            {"reason": str(exc)},
        )
    return APIResponse.ok("Real evaluation dataset retrieved", data=samples)


@router.post("/runs", response_model=APIResponse[EvaluationRun])
def start_run(
    config: EvaluationConfig,
    sample_ids: Optional[List[str]] = Query(default=None),
    db: Session = Depends(get_db),
):
    run = run_evaluation(db, config, sample_ids)
    return APIResponse.ok("Evaluation run completed", data=run)


@router.get("/runs", response_model=APIResponse[list[EvaluationRun]])
def list_runs(db: Session = Depends(get_db)):
    return APIResponse.ok("Evaluation runs retrieved", data=repo.list_evaluation_runs(db))


@router.get("/runs/{run_id}", response_model=APIResponse[EvaluationRun])
def get_run(run_id: str, db: Session = Depends(get_db)):
    run = repo.get_evaluation_run(db, run_id)
    if not run:
        raise EvaluationNotFoundError(f"Evaluation run '{run_id}' not found.")
    return APIResponse.ok("Evaluation run retrieved", data=run)


@router.get("/runs/{run_id}/statistics", response_model=APIResponse[dict])
def get_statistics(run_id: str, db: Session = Depends(get_db)):
    run = repo.get_evaluation_run(db, run_id)
    if not run:
        raise EvaluationNotFoundError(f"Evaluation run '{run_id}' not found.")
    return APIResponse.ok("Evaluation statistics retrieved", data=evaluation_statistics(run))


@router.get("/runs/{run_id}/samples", response_model=APIResponse[list[EvaluationSampleResult]])
def get_samples(run_id: str, db: Session = Depends(get_db)):
    if not repo.get_evaluation_run(db, run_id):
        raise EvaluationNotFoundError(f"Evaluation run '{run_id}' not found.")
    return APIResponse.ok(
        "Evaluation sample results retrieved",
        data=repo.list_evaluation_samples(db, run_id),
    )


@router.post("/runs/{run_id}/samples/{sample_id}/human-review", response_model=APIResponse[EvaluationRun])
def add_human_review(
    run_id: str,
    sample_id: str,
    review: HumanReview,
    db: Session = Depends(get_db),
):
    run = repo.get_evaluation_run(db, run_id)
    if not run:
        raise EvaluationNotFoundError(f"Evaluation run '{run_id}' not found.")
    for sample in run.sample_results:
        if sample.sample_id == sample_id:
            sample.metrics.human_reviews.append(review)
            repo.save_evaluation_run(db, run)
            db.commit()
            return APIResponse.ok("Human evaluation review saved", data=run)
    raise EvaluationNotFoundError(
        f"Evaluation sample '{sample_id}' not found in run '{run_id}'."
    )


@router.post("/real-runs", response_model=APIResponse[EvaluationRun])
def start_real_run(
    config: EvaluationConfig,
    sample_ids: Optional[List[str]] = Query(default=None),
    dataset_path: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        ds_path = Path(dataset_path) if dataset_path else None
        run = run_real_evaluation(db, config, sample_ids, dataset_path=ds_path)
        return APIResponse.ok("Real evaluation run completed", data=run)
    except ValueError as exc:
        return APIResponse.fail(str(exc), "REAL_EVALUATION_ERROR", {"error": str(exc)})


@router.post("/real-runs/one", response_model=APIResponse[EvaluationRun])
def start_real_sample_run(
    sample_id: str,
    config: EvaluationConfig,
    dataset_path: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        ds_path = Path(dataset_path) if dataset_path else None
        run = execute_one_sample(db, sample_id, config, dataset_path=ds_path)
        return APIResponse.ok(f"Real evaluation sample '{sample_id}' completed", data=run)
    except ValueError as exc:
        return APIResponse.fail(str(exc), "REAL_SAMPLE_EVALUATION_ERROR", {"error": str(exc)})


@router.post("/compare", response_model=APIResponse[EvaluationComparison])
def compare_runs(
    run_ids: List[str],
    db: Session = Depends(get_db),
):
    try:
        comparison = compare_evaluation_runs(db, run_ids)
        return APIResponse.ok("Evaluation provider comparison created", data=comparison)
    except ValueError as exc:
        return APIResponse.fail(str(exc), "COMPARISON_INVALID_ERROR", {"error": str(exc)})
