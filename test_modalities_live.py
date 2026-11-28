import urllib.request
import json
import uuid
import sys
import os
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.abspath("backend"))

from tests.conftest import make_png, make_jpeg, make_webp

def post_multipart(url, files_data):
    boundary = uuid.uuid4().hex
    body = bytearray()
    for filename, content, mime_type in files_data:
        body.extend(
            f'--{boundary}\r\n'
            f'Content-Disposition: form-data; name="files"; filename="{filename}"\r\n'
            f'Content-Type: {mime_type}\r\n\r\n'.encode('utf-8')
        )
        body.extend(content)
        body.extend(b'\r\n')
    body.extend(f'--{boundary}--\r\n'.encode('utf-8'))
    
    req = urllib.request.Request(
        url,
        data=bytes(body),
        headers={
            'Content-Type': f'multipart/form-data; boundary={boundary}',
            'Origin': 'http://localhost:5173'
        }
    )
    with urllib.request.urlopen(req) as response:
        return response.status, json.loads(response.read().decode())

def post_json(url, data=None):
    body = json.dumps(data).encode('utf-8') if data is not None else b''
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            'Content-Type': 'application/json',
            'Origin': 'http://localhost:5173'
        }
    )
    try:
        with urllib.request.urlopen(req) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

def get_json(url):
    req = urllib.request.Request(
        url,
        headers={
            'Origin': 'http://localhost:5173'
        }
    )
    try:
        with urllib.request.urlopen(req) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

print("=== VERIFYING MEDIA MODALITIES IN INGESTION & PIPELINE ===")

modalities = [
    ("Single Image (PNG)", [("photo1.png", make_png(64, 64), "image/png")]),
    ("Carousel (3 Images: PNG, JPEG, WEBP)", [
        ("slide1.png", make_png(64, 64), "image/png"),
        ("slide2.jpg", make_jpeg(), "image/jpeg"),
        ("slide3.webp", make_webp(), "image/webp"),
    ]),
    ("Standalone Audio (WAV Payload)", [("sample.wav", b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x44\xac\x00\x00\x88\x58\x01\x00\x02\x00\x10\x00data\x00\x00\x00\x00", "audio/wav")]),
]

results = []
for name, files in modalities:
    print(f"\n--- Testing: {name} ---")
    s, d = post_multipart('http://127.0.0.1:8000/api/v1/media/upload', files)
    print(f"Upload: status={s}, data keys={list(d.get('data', {}).keys())}")
    col_id = d['data']['collection_id']
    media_items = d['data'].get('media', [])
    print(f"Assets uploaded: {len(media_items)}")
    
    # Run understanding endpoint
    s_und, d_und = post_json(f'http://127.0.0.1:8000/api/v1/understanding/{col_id}')
    print(f"Understanding: status={s_und}, message={d_und.get('message')}, code={d_und.get('error', {}).get('code')}")
    results.append({
        "modality": name,
        "upload_status": s,
        "collection_id": col_id,
        "asset_count": len(media_items),
        "understanding_status": s_und,
        "error_code": d_und.get('error', {}).get('code'),
        "errors": d_und.get('error', {}).get('details', {}).get('errors', [])
    })

print("\n=== SUMMARY OF MODALITIES TESTED ===")
for r in results:
    print(f"OK: {r['modality']} -> Assets: {r['asset_count']}, Upload: HTTP {r['upload_status']}, Understanding: HTTP {r['understanding_status']} (Code: {r['error_code']})")
