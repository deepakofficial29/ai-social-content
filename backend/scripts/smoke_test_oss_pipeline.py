"""Smoke test script for End-to-End Open-Source Pipeline Mechanics."""

import json
import sys
import tempfile
from pathlib import Path

backend_dir = str(Path(__file__).resolve().parents[1])
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.evaluation.real_runner import execute_real_sample
from app.database.models import Base
from app.schemas.evaluation import EvaluationConfig, EvaluationSample, EvaluationSource
from tests.conftest import TestingSessionLocal, test_engine, make_jpeg


def main():
    Base.metadata.create_all(bind=test_engine)
    tmp = Path(tempfile.gettempdir()) / "smoke_img.jpg"
    tmp.write_bytes(make_jpeg())

    sample = EvaluationSample(
        sample_id="OSS_SMOKE_001",
        media_type="image",
        media_reference="ref.jpg",
        fixture_path=str(tmp),
        license="CC0",
        source=EvaluationSource.EXTERNAL,
        observable_facts=["A geometric pattern is displayed."],
    )
    config = EvaluationConfig(
        provider="hf-hosted",
        model_id="Qwen/Qwen2.5-1.5B-Instruct",
        live=False,  # deterministic baseline
    )
    with TestingSessionLocal() as db:
        res = execute_real_sample(db, sample, config, tmp)
        print("=== Smoke Test Execution Result ===")
        print(f"Status:       {res.status}")
        print(f"Provider:     {res.provider}")
        print(f"Model ID:     {res.model_id}")
        print(f"Latency:      {res.latency_ms} ms")
        print(f"Variants ({len(res.generated_variants)}):")
        for v in res.generated_variants:
            print(f"  - [{v.get('approach')}]: {v.get('caption_text')}")
        print("\n=== Grounding & Quality Metrics ===")
        print(json.dumps(res.metrics.model_dump(), indent=2))


if __name__ == "__main__":
    main()
