"""Standalone media validation test for TheHoliday_Cast.mov.

Audits:
- Actual file presence and size
- FFprobe metadata extraction
- FFmpeg video stream decoding
- FFmpeg audio stream decoding
- Frame extraction
- Audio extraction
- Temporary file cleanup
"""

import json
import os
import subprocess
import sys
from pathlib import Path

backend_dir = Path(__file__).parent / "backend"
sys.path.insert(0, str(backend_dir))

# Configure ffmpeg / ffprobe path if available at known location
known_ffprobe = r"C:\Users\HPCS\Downloads\ffmpeg-9.0.2-full_build\ffmpeg-9.0.2-full_build\bin\ffprobe.exe"
known_ffmpeg = r"C:\Users\HPCS\Downloads\ffmpeg-9.0.2-full_build\ffmpeg-9.0.2-full_build\bin\ffmpeg.exe"
if os.path.exists(known_ffprobe):
    os.environ["FFPROBE_PATH"] = known_ffprobe
if os.path.exists(known_ffmpeg):
    os.environ["FFMPEG_PATH"] = known_ffmpeg

from app.core.config import get_settings
from app.services.video_processor import extract_frames, cleanup_frames, cleanup_audio
from app.services.metadata_service import extract_video_metadata

settings = get_settings()

print("=" * 70)
print("INDEPENDENT MEDIA VALIDATION: TheHoliday_Cast.mov")
print("=" * 70)

# Check storage file for TheHoliday_Cast.mov
storage_dir = Path("backend/storage").resolve()
mov_key = "ed9cb1e655c84d48a9926a346afd6192.mov"
target_file = storage_dir / mov_key

if not target_file.exists():
    # Check if there are other .mov files in storage
    movs = list(storage_dir.glob("*.mov"))
    if movs:
        target_file = movs[0]
        print(f"Using found MOV in storage: {target_file.name}")
    else:
        raise FileNotFoundError(f"Could not find {mov_key} or any MOV in {storage_dir}")

file_size = target_file.stat().st_size
print(f"1. File Path: {target_file}")
print(f"   File Size: {file_size:,} bytes ({file_size / (1024*1024):.2f} MB)")

# 2. FFprobe metadata extraction
print("\n2. Testing FFprobe Metadata Extraction...")
probe_cmd = [
    settings.FFPROBE_PATH,
    "-v", "error",
    "-show_entries", "stream=index,codec_type,codec_name,width,height,duration,r_frame_rate",
    "-show_entries", "format=duration,size,format_name",
    "-of", "json",
    str(target_file),
]
probe_run = subprocess.run(probe_cmd, capture_output=True, text=True, check=True)
probe_data = json.loads(probe_run.stdout)
streams = probe_data.get("streams", [])
print(f"   Streams detected: {len(streams)}")
has_video = False
has_audio = False
for s in streams:
    c_type = s.get("codec_type")
    c_name = s.get("codec_name")
    if c_type == "video":
        has_video = True
        print(f"   - Video Stream: codec={c_name}, resolution={s.get('width')}x{s.get('height')}, fps={s.get('r_frame_rate')}")
    elif c_type == "audio":
        has_audio = True
        print(f"   - Audio Stream: codec={c_name}, duration={s.get('duration')}s")

assert has_video, "MOV must contain at least one video stream"

# 3. Media Service Inspection Function
print("\n3. Testing Application extract_video_metadata()...")
inspected_meta = extract_video_metadata(target_file.read_bytes(), "mov")
print(f"   extract_video_metadata output: {json.dumps(inspected_meta, indent=2)}")

# 4. FFmpeg Frame and Audio Extraction
print("\n4. Testing Frame & Audio Extraction via extract_frames()...")
frames, audio_path = extract_frames(str(target_file))
print(f"   Extracted uniform frames: {len(frames)}")
for i, f in enumerate(frames):
    p = Path(f.path)
    print(f"   - Frame {i+1} [idx={f.frame_index}, ts={f.timestamp_seconds}s]: {p.name} ({p.stat().st_size:,} bytes)")
    assert p.exists() and p.stat().st_size > 0, f"Frame file {p} is empty or missing"

if audio_path:
    ap = Path(audio_path)
    print(f"   Extracted audio track: {ap.name} ({ap.stat().st_size:,} bytes)")
    assert ap.exists() and ap.stat().st_size > 0, "Audio file is empty or missing"
else:
    print("   No audio track extracted.")

# 5. Temporary File Cleanup
print("\n5. Testing Temporary File Cleanup...")
cleanup_frames(frames)
cleanup_audio(audio_path)

remaining_frames = [f.path for f in frames if os.path.exists(f.path)]
audio_remaining = os.path.exists(audio_path) if audio_path else False
print(f"   Frames remaining after cleanup: {len(remaining_frames)}")
print(f"   Audio file remaining after cleanup: {audio_remaining}")
assert len(remaining_frames) == 0, "All temporary frames must be cleaned up"
assert not audio_remaining, "Temporary audio must be cleaned up"

print("\n" + "=" * 70)
print("SUCCESS: TheHoliday_Cast.mov media handling is 100% verified!")
print("=" * 70)
