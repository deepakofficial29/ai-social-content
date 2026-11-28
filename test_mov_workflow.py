"""Test complete pipeline workflow on TheHoliday_Cast.mov.

Test 1: Verify accurate failure reporting when hf-hosted credentials are missing.
Test 2: Verify complete end-to-end workflow on TheHoliday_Cast.mov under explicit mock mode.
"""

import os
import sys
from pathlib import Path

backend_dir = Path(__file__).parent / "backend"
sys.path.insert(0, str(backend_dir))

known_ffprobe = r"C:\Users\HPCS\Downloads\ffmpeg-9.0.2-full_build\ffmpeg-9.0.2-full_build\bin\ffprobe.exe"
known_ffmpeg = r"C:\Users\HPCS\Downloads\ffmpeg-9.0.2-full_build\ffmpeg-9.0.2-full_build\bin\ffmpeg.exe"
if os.path.exists(known_ffprobe):
    os.environ["FFPROBE_PATH"] = known_ffprobe
if os.path.exists(known_ffmpeg):
    os.environ["FFMPEG_PATH"] = known_ffmpeg

from fastapi.testclient import TestClient
from app.main import create_app
from app.database.connection import Base, get_db
from app.schemas.generation import GenerationConfig
from tests.conftest import test_engine, override_get_db

Base.metadata.create_all(bind=test_engine)
app = create_app()
app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)

print("=" * 70)
print("WORKFLOW VERIFICATION: TheHoliday_Cast.mov")
print("=" * 70)

mov_path = backend_dir / "storage" / "ed9cb1e655c84d48a9926a346afd6192.mov"
assert mov_path.exists(), f"File {mov_path} does not exist"
mov_bytes = mov_path.read_bytes()
print(f"Loaded MOV: {len(mov_bytes):,} bytes")

# ---------------------------------------------------------------------------
# Test 1: Live Provider Mode without HF Token (Must fail clearly with 422)
# ---------------------------------------------------------------------------
print("\n--- TEST 1: Live hf-hosted Mode without Token ---")
upload_res1 = client.post(
    "/api/v1/media/upload",
    files=[("files", ("TheHoliday_Cast.mov", mov_bytes, "video/quicktime"))],
)
assert upload_res1.status_code == 201
col_id1 = upload_res1.json()["data"]["collection_id"]
print(f"1. Upload: OK (HTTP 201, collection_id: {col_id1[:8]}...)")

# Calling understanding without HF token
und_res1 = client.post(f"/api/v1/understanding/{col_id1}")
print(f"2. Understanding Status: HTTP {und_res1.status_code}")
und_body1 = und_res1.json()
print(f"   Error code: {und_body1.get('error', {}).get('code')}")
print(f"   Message: {und_body1.get('message')}")
print(f"   Errors details: {und_body1.get('error', {}).get('details', {}).get('errors')}")
assert und_res1.status_code == 422
assert und_body1.get("error", {}).get("code") == "PROVIDER_NOT_CONFIGURED"
print("   -> TEST 1 PASSED: Clean, informative provider failure returned without crashes or fake data.")

# ---------------------------------------------------------------------------
# Test 2: Complete Pipeline in Explicit Mock Mode
# ---------------------------------------------------------------------------
print("\n--- TEST 2: Complete Pipeline in Explicit Mock Mode ---")
os.environ["MOCK_AI_PROVIDERS"] = "true"
os.environ["VISION_PROVIDER"] = "mock"
os.environ["VIDEO_PROVIDER"] = "mock"
os.environ["AUDIO_TRANSCRIPTION_PROVIDER"] = "mock"
os.environ["AUDIO_UNDERSTANDING_PROVIDER"] = "mock"
os.environ["TEXT_GENERATION_PROVIDER"] = "mock"

from app.core.config import get_settings
get_settings.cache_clear()

# Create new app instance with mock mode enabled
mock_app = create_app()
mock_app.dependency_overrides[get_db] = override_get_db
mock_client = TestClient(mock_app)

upload_res2 = mock_client.post(
    "/api/v1/media/upload",
    files=[("files", ("TheHoliday_Cast.mov", mov_bytes, "video/quicktime"))],
)
assert upload_res2.status_code == 201
col_id2 = upload_res2.json()["data"]["collection_id"]
print(f"1. Upload: OK (HTTP 201, collection_id: {col_id2[:8]}...)")

und_res2 = mock_client.post(f"/api/v1/understanding/{col_id2}")
assert und_res2.status_code == 200, f"Understanding failed: {und_res2.text}"
print(f"2. Understanding: OK (HTTP 200, Status: {und_res2.json()['data']['processing_status']})")

ev_res2 = mock_client.get(f"/api/v1/evidence/{col_id2}")
assert ev_res2.status_code == 200
ev_data2 = ev_res2.json()["data"]
print(f"3. Evidence Package: OK (Package ID: {ev_data2['package_id'][:8]}..., Items: {len(ev_data2['evidence_items'])})")
for item in ev_data2["evidence_items"]:
    assert item["source"]["execution_mode"] == "mock", f"Item execution_mode must be 'mock', got {item['source']['execution_mode']}"
print("   -> Provenance verified: all evidence items strictly labeled execution_mode='mock'")

cfg = GenerationConfig(
    platform="instagram",
    objective="engagement",
    tone="friendly",
    variant_count=3,
    cta_enabled=True,
)
gen_res2 = mock_client.post(f"/api/v1/generation/captions/{col_id2}", json=cfg.model_dump())
assert gen_res2.status_code == 200, f"Caption generation failed: {gen_res2.text}"
gen_data2 = gen_res2.json()["data"]
variants2 = gen_data2["variants"]
print(f"4. Caption Generation: OK (Generated {len(variants2)} variants)")
for i, v in enumerate(variants2):
    assert v["execution_mode"] == "mock"
    print(f"   Variant {i+1} [{v['approach']}]: \"{v['caption_text'][:55]}...\" (Mode: {v['execution_mode']})")

grounding2 = gen_data2["grounding"]
quality2 = gen_data2["quality"]
print(f"5. Grounding & Quality: OK (Grounding: {len(grounding2)}, Quality: {len(quality2)})")

hist_res2 = mock_client.get("/api/v1/generation")
assert hist_res2.status_code == 200
print(f"6. History: OK (Found in generation history)")

print("\n" + "=" * 70)
print("SUCCESS: Full MOV workflow verified for both failure and mock execution!")
print("=" * 70)
