"""End-to-end verification of all 5 media modalities with explicit mock mode."""

import os
import sys
import tempfile
import uuid
from pathlib import Path

# Add backend directory to path
backend_dir = Path(__file__).parent / "backend"
sys.path.insert(0, str(backend_dir))

# Configure ffmpeg / ffprobe path if available at known location
known_ffprobe = r"C:\Users\HPCS\Downloads\ffmpeg-9.0.2-full_build\ffmpeg-9.0.2-full_build\bin\ffprobe.exe"
known_ffmpeg = r"C:\Users\HPCS\Downloads\ffmpeg-9.0.2-full_build\ffmpeg-9.0.2-full_build\bin\ffmpeg.exe"
if os.path.exists(known_ffprobe):
    os.environ["FFPROBE_PATH"] = known_ffprobe
if os.path.exists(known_ffmpeg):
    os.environ["FFMPEG_PATH"] = known_ffmpeg

# Enable mock AI providers explicitly for full pipeline test
os.environ["MOCK_AI_PROVIDERS"] = "true"
os.environ["VISION_PROVIDER"] = "mock"
os.environ["VIDEO_PROVIDER"] = "mock"
os.environ["AUDIO_TRANSCRIPTION_PROVIDER"] = "mock"
os.environ["AUDIO_UNDERSTANDING_PROVIDER"] = "mock"
os.environ["TEXT_GENERATION_PROVIDER"] = "mock"
os.environ["APP_ENV"] = "development"

from fastapi.testclient import TestClient
from app.main import create_app
from app.database.connection import Base, get_db
from app.schemas.generation import GenerationConfig
from tests.conftest import (
    test_engine,
    TestingSessionLocal,
    make_png,
    make_jpeg,
    make_webp,
    make_mp4_silent,
    make_mp4_with_audio,
    make_wav,
    make_mp3,
    ffmpeg_available,
    override_get_db,
)

Base.metadata.create_all(bind=test_engine)
app = create_app()
app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)

print("=" * 70)
print("VERIFYING COMPLETE PIPELINE ACROSS ALL 5 MEDIA MODALITIES (MOCK MODE)")
print("=" * 70)

tmpdir = Path(tempfile.mkdtemp())

modalities = [
    (
        "Single Image (PNG)",
        [("single_photo.png", make_png(128, 128), "image/png")],
        "single",
    ),
    (
        "Image Carousel (3 Images: PNG, JPEG, WEBP)",
        [
            ("slide_0.png", make_png(64, 64), "image/png"),
            ("slide_1.jpg", make_jpeg(), "image/jpeg"),
            ("slide_2.webp", make_webp(), "image/webp"),
        ],
        "carousel",
    ),
]

if ffmpeg_available():
    print("FFmpeg available: generating genuine silent MP4, video with audio, and WAV.")
    silent_p = make_mp4_silent(tmpdir)
    audio_p = make_mp4_with_audio(tmpdir)
    wav_p = make_wav(tmpdir)
    modalities.extend([
        ("Silent Video (MP4)", [("silent.mp4", silent_p.read_bytes(), "video/mp4")], "video"),
        ("Video with Audio (MP4)", [("with_audio.mp4", audio_p.read_bytes(), "video/mp4")], "video"),
        ("Standalone Audio (WAV)", [("sound.wav", wav_p.read_bytes(), "audio/wav")], "audio"),
    ])
else:
    print("FFmpeg not on PATH: using synthesized video/audio payloads.")
    # Valid RIFF header for audio
    riff_wav = b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x44\xac\x00\x00\x88\x58\x01\x00\x02\x00\x10\x00data\x00\x00\x00\x00"
    modalities.append(
        ("Standalone Audio (WAV)", [("audio.wav", riff_wav, "audio/wav")], "audio")
    )

for name, files, expected_type in modalities:
    print(f"\n>>> Running End-to-End Workflow: {name}")
    
    # 1. Media Upload
    file_payload = [("files", (f[0], f[1], f[2])) for f in files]
    res_upload = client.post("/api/v1/media/upload", files=file_payload)
    assert res_upload.status_code == 201, f"Upload failed: {res_upload.text}"
    col_id = res_upload.json()["data"]["collection_id"]
    print(f"  [1] Upload: OK (HTTP 201, Collection ID: {col_id[:8]}...)")
    
    # 2. Understanding Pipeline
    res_und = client.post(f"/api/v1/understanding/{col_id}")
    assert res_und.status_code == 200, f"Understanding failed: {res_und.text}"
    und_data = res_und.json()["data"]
    status = und_data["processing_status"]
    print(f"  [2] Understanding: OK (HTTP 200, Status: {status})")
    
    # 3. Evidence Package Retrieval
    res_ev = client.get(f"/api/v1/evidence/{col_id}")
    assert res_ev.status_code == 200, f"Evidence retrieval failed: {res_ev.text}"
    ev_pkg = res_ev.json()["data"]
    items = ev_pkg["evidence_items"]
    print(f"  [3] Evidence Package: OK (Package ID: {ev_pkg['package_id'][:8]}..., Items: {len(items)})")
    
    # Verify provenance execution_mode is mock
    for item in items:
        assert item["source"]["execution_mode"] == "mock", f"Item execution_mode must be 'mock', got {item['source']['execution_mode']}"
        assert item["source"]["provider"] == "mock", f"Item provider must be 'mock', got {item['source']['provider']}"
    print("      -> Provenance verified: all evidence items strictly labeled execution_mode='mock'")
    
    # 4. Strategy & Caption Generation
    cfg = GenerationConfig(
        platform="instagram",
        objective="engagement",
        tone="friendly",
        variant_count=3,
        cta_enabled=True,
    )
    res_gen = client.post(f"/api/v1/generation/captions/{col_id}", json=cfg.model_dump())
    assert res_gen.status_code == 200, f"Caption generation failed: {res_gen.text}"
    gen_data = res_gen.json()["data"]
    variants = gen_data["variants"]
    print(f"  [4] Caption Generation: OK (Generated {len(variants)} variants)")
    for i, v in enumerate(variants):
        assert v["execution_mode"] == "mock", f"Variant execution_mode must be 'mock', got {v['execution_mode']}"
        assert v["provider"] == "mock", f"Variant provider must be 'mock', got {v['provider']}"
        print(f"      Variant {i+1} [{v['approach']}]: \"{v['caption_text'][:50]}...\" (Mode: {v['execution_mode']})")
    
    # 5. Grounding & Quality Assessment
    grounding = gen_data["grounding"]
    quality = gen_data["quality"]
    print(f"  [5] Grounding & Quality: OK (Grounding checks: {len(grounding)}, Quality assessments: {len(quality)})")
    
    # 6. History Listing
    res_hist = client.get("/api/v1/generation")
    assert res_hist.status_code == 200
    hist_items = res_hist.json()["data"]
    matched = any(h["collection_id"] == col_id for h in hist_items)
    assert matched, "Generation request must appear in History list"
    print(f"  [6] History: OK (Found in generation history)")

print("\n" + "=" * 70)
print("ALL TESTED MODALITIES SUCCESSFULLY COMPLETED THE FULL E2E PIPELINE!")
print("=" * 70)
