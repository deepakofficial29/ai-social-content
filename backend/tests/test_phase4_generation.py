"""Deterministic Phase 4 generation, grounding, quality and API tests."""

from unittest.mock import patch

from app.evidence.pipeline import build_unified_evidence
from app.generation.grounding import validate_caption
from app.generation.prompts import build_caption_prompt
from app.generation.quality import assess_caption_quality
from app.generation.strategy import build_generation_plan
from app.schemas.evidence import ConfidenceLevel, DetectedObject, ImageObservation, MediaEvidence
from app.schemas.generation import CaptionVariant, GenerationConfig, GroundingResult
from app.schemas.unified_evidence import EvidenceCategory, EvidenceItem, EvidenceSource, ObservationType, SourceModality


def make_package():
    source = MediaEvidence(
        collection_id="phase4-col",
        collection_type="single",
        image_observations=[
            ImageObservation(
                media_id="phase4-img",
                detected_objects=[
                    DetectedObject(label="red bicycle", confidence=ConfidenceLevel.HIGH)
                ],
                scene_description="A bicycle beside a wall",
                provider="mock",
                model_version="mock-1",
            )
        ],
        processing_status="complete",
        has_visual_evidence=True,
    )
    return build_unified_evidence(source)


def test_generation_config_validation():
    config = GenerationConfig(
        platform="instagram",
        objective="engagement",
        audience="general",
        tone="friendly",
        language="english",
        caption_length="medium",
        emoji_preference="minimal",
        hashtag_preference="relevant",
        variant_count=3,
    )
    assert config.variant_count == 3


def test_generation_config_requires_custom_description():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        GenerationConfig(platform="custom")


def test_strategy_uses_supported_evidence():
    package = make_package()
    plan = build_generation_plan(package, GenerationConfig())
    assert plan.evidence_ids
    assert plan.supported_facts
    assert "bicycle" in plan.main_content_angle.lower()


def test_caption_prompt_and_grounding_exclude_interpretations():
    package = make_package()
    direct_ids = {
        item.evidence_id for item in package.evidence_items
        if item.observation_type == ObservationType.DIRECT_OBSERVATION
    }
    interpretation = EvidenceItem(
        category=EvidenceCategory.SCENE,
        observation_type=ObservationType.INTERPRETATION,
        value="A dragon walks through a blue forest in Iceland.",
        source=EvidenceSource(
            media_id="phase4-img",
            collection_id="phase4-col",
            media_type="image",
            modality=SourceModality.IMAGE,
        ),
    )
    package.evidence_items.append(interpretation)
    config = GenerationConfig()
    plan = build_generation_plan(package, config)
    prompt = build_caption_prompt(package, plan, config)
    grounding = validate_caption(interpretation.value, package)

    assert interpretation.value not in prompt
    assert "Do not present model interpretations" in prompt
    assert not grounding.is_verified
    assert all(
        evidence_id in direct_ids
        for claim in grounding.claims
        for evidence_id in claim.evidence_ids
    )


def test_uncertain_direct_speech_cannot_support_a_caption():
    package = make_package()
    uncertain = EvidenceItem(
        category=EvidenceCategory.SPEECH,
        observation_type=ObservationType.DIRECT_OBSERVATION,
        value="QuickHub automates all business tasks.",
        uncertainty_note="Code-mixed speech; transcription accuracy may be reduced.",
        source=EvidenceSource(
            media_id="phase4-img",
            collection_id="phase4-col",
            media_type="video",
            modality=SourceModality.AUDIO_TRANSCRIPTION,
        ),
    )
    package.evidence_items.append(uncertain)
    config = GenerationConfig()
    plan = build_generation_plan(package, config)
    prompt = build_caption_prompt(package, plan, config)
    grounding = validate_caption(uncertain.value, package)

    assert uncertain.value not in prompt
    assert uncertain.evidence_id not in plan.evidence_ids
    assert all(uncertain.value not in fact for fact in plan.supported_facts)
    assert not grounding.is_verified
    assert uncertain.evidence_id not in {
        evidence_id
        for claim in grounding.claims
        for evidence_id in claim.evidence_ids
    }


def test_grounding_maps_each_fact_in_a_compound_list():
    package = make_package()
    audio_facts = [
        (EvidenceCategory.MUSIC, "Music present (genre: upbeat corporate pop)"),
        (EvidenceCategory.EVENT, "chime sound effects"),
        (EvidenceCategory.EVENT, "ui notification clicks"),
    ]
    for category, value in audio_facts:
        package.evidence_items.append(EvidenceItem(
            category=category,
            observation_type=ObservationType.DIRECT_OBSERVATION,
            value=value,
            source=EvidenceSource(
                media_id="phase4-img",
                collection_id="phase4-col",
                media_type="video",
                modality=SourceModality.AUDIO_UNDERSTANDING,
            ),
        ))

    caption = (
        "This clip features upbeat corporate pop music, chime sound effects, "
        "and UI notification clicks."
    )
    grounding = validate_caption(caption, package)
    supported_claims = [claim for claim in grounding.claims if claim.classification.value == "supported"]

    assert grounding.is_verified
    assert len(supported_claims) == 3
    assert all(claim.evidence_ids for claim in supported_claims)
    assert all(
        next(item for item in package.evidence_items if item.evidence_id == evidence_id).observation_type
        == ObservationType.DIRECT_OBSERVATION
        for claim in supported_claims
        for evidence_id in claim.evidence_ids
    )


def test_grounding_splits_alongside_without_approving_an_unsupported_clause():
    package = make_package()
    music = EvidenceItem(
        category=EvidenceCategory.MUSIC,
        observation_type=ObservationType.DIRECT_OBSERVATION,
        value="Music present (genre: upbeat corporate pop)",
        source=EvidenceSource(
            media_id="phase4-img",
            collection_id="phase4-col",
            media_type="video",
            modality=SourceModality.AUDIO_UNDERSTANDING,
        ),
    )
    chime = EvidenceItem(
        category=EvidenceCategory.EVENT,
        observation_type=ObservationType.DIRECT_OBSERVATION,
        value="chime sound effects",
        source=EvidenceSource(
            media_id="phase4-img",
            collection_id="phase4-col",
            media_type="video",
            modality=SourceModality.AUDIO_UNDERSTANDING,
        ),
    )
    package.evidence_items.extend([music, chime])

    grounding = validate_caption(
        "This audio presentation features upbeat corporate pop music "
        "alongside chime sound effects and guaranteed business growth.",
        package,
    )

    assert not grounding.is_verified
    assert {claim.claim for claim in grounding.claims if claim.classification.value == "supported"} == {
        "This audio presentation features upbeat corporate pop music",
        "chime sound effects",
    }
    assert grounding.unsupported_claims == ["guaranteed business growth."]


def test_grounding_supported_and_unsupported_claims():
    package = make_package()
    supported = validate_caption("A red bicycle is visible.", package)
    unsupported = validate_caption("A famous person won a million dollars in Paris.", package)
    overlap_only = validate_caption(
        "A red bicycle is ridden by a famous actor in Paris.",
        package,
    )
    assert supported.is_verified
    assert not unsupported.is_verified
    assert unsupported.unsupported_claims
    assert not overlap_only.is_verified
    assert overlap_only.unsupported_claims


def test_grounding_preserves_original_contradiction():
    package = make_package()
    package.conflicts = []
    result = validate_caption("The bicycle is outside.", package)
    assert isinstance(result.claims, list)


def test_quality_is_explainable_and_separate_from_grounding():
    package = make_package()
    grounding = validate_caption("A red bicycle is visible.", package)
    variant = CaptionVariant(
        approach="direct",
        caption_text="A red bicycle is visible.",
        platform="instagram",
        tone="friendly",
        content_angle="Confirmed visual content",
        evidence_ids=package.evidence_items[0].evidence_ids if hasattr(package.evidence_items[0], "evidence_ids") else [package.evidence_items[0].evidence_id],
    )
    quality = assess_caption_quality(variant, GenerationConfig(), grounding)
    assert "evidence_grounding" in quality.criteria
    assert quality.grounding_separate_status == grounding.status


def test_generation_pipeline_with_mock_provider(client):
    from tests.conftest import TestingSessionLocal
    from app.database import repository as repo
    from app.generation.pipeline import run_generation_pipeline

    with TestingSessionLocal() as db:
        collection = repo.create_collection(db, "single")
        db.flush()
        package = make_package()
        package.collection_id = collection.id
        for item in package.evidence_items:
            item.source.collection_id = collection.id
            item.source.media_id = "phase4-img"
        repo.save_evidence_package(db, package)
        db.commit()
        package = repo.load_evidence_package(db, collection.id)

        provider = type("MockProvider", (), {
            "generate": lambda self, prompt: (
                '{"variants":[{"approach":"direct","caption_text":"A red bicycle is visible.",'
                '"hashtags":["bicycle"],"cta":"Take a closer look.","evidence_ids":[]},'
                '{"approach":"storytelling","caption_text":"A red bicycle is beside a wall.",'
                '"hashtags":[],"cta":null,"evidence_ids":[]}]}'
            )
        })()

        with patch("app.generation.generator.get_text_generation_provider", return_value=provider):
            with patch("app.generation.generator.get_settings") as settings:
                settings.return_value.TEXT_GENERATION_PROVIDER = "mock"
                settings.return_value.GEMINI_TEXT_MODEL = "mock-text"
                request = run_generation_pipeline(
                    db,
                    collection.id,
                    package,
                    GenerationConfig(variant_count=2),
                )

        assert len(request.variants) == 2
        assert request.grounding
        assert request.quality
        assert request.execution_mode == "mock"
        assert repo.get_generation_request(db, request.request_id) is not None


def test_generation_pipeline_persists_live_mode_and_grounded_correction(client):
    from tests.conftest import TestingSessionLocal
    from app.database import repository as repo
    from app.generation.pipeline import run_generation_pipeline

    with TestingSessionLocal() as db:
        collection = repo.create_collection(db, "single")
        db.flush()
        package = make_package()
        package.collection_id = collection.id
        for item in package.evidence_items:
            item.source.collection_id = collection.id
            item.source.media_id = "phase4-img"
        repo.save_evidence_package(db, package)
        db.commit()
        package = repo.load_evidence_package(db, collection.id)
        variant = CaptionVariant(
            approach="direct",
            caption_text=(
                "A red bicycle is visible. A famous actor rides it in Paris."
            ),
            platform="instagram",
            tone="friendly",
            content_angle="Confirmed visual content",
            evidence_ids=[item.evidence_id for item in package.evidence_items],
            provider="gemini",
            model_id="gemini-test",
            execution_mode="hosted",
        )

        with patch(
            "app.generation.pipeline.generate_variants",
            return_value=([variant], "gemini", "gemini-test", []),
        ):
            request = run_generation_pipeline(
                db,
                collection.id,
                package,
                GenerationConfig(variant_count=1),
            )

        persisted = repo.get_generation_request(db, request.request_id)
        assert request.execution_mode == "hosted"
        assert persisted.execution_mode == "hosted"
        assert request.variants[0].caption_text == "A red bicycle is visible."
        assert request.grounding[variant.variant_id].is_verified
        assert request.grounding[variant.variant_id].corrected_caption == "A red bicycle is visible."


def test_generation_api_no_evidence(client):
    response = client.post(
        "/api/v1/generation/captions/missing-collection",
        json={"platform": "instagram", "variant_count": 3},
    )
    assert response.status_code == 404


def test_generation_api_missing_package(client):
    from tests.conftest import TestingSessionLocal
    from app.database import repository as repo

    with TestingSessionLocal() as db:
        collection = repo.create_collection(db, "single")
        db.commit()
        collection_id = collection.id

    response = client.post(
        f"/api/v1/generation/captions/{collection_id}",
        json={"platform": "instagram", "variant_count": 3},
    )
    assert response.status_code == 404
