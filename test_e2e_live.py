import urllib.request
import json
import uuid
import sys
import os

sys.path.insert(0, os.path.abspath("backend"))

from tests.conftest import make_png, make_mp3, make_mp4_silent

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

print("--- Testing Live Backend Pipeline ---")
# 1. Health
s, d = get_json('http://127.0.0.1:8000/api/v1/health')
print(f"Health: status={s}, data={d}")

# 2. Upload Single Image
png_bytes = make_png(128, 128)
s, d = post_multipart('http://127.0.0.1:8000/api/v1/media/upload', [('sample_photo.png', png_bytes, 'image/png')])
print(f"Upload Image: status={s}, collection_id={d['data']['collection_id']}")
img_col_id = d['data']['collection_id']

# 3. Call Understanding (Expected 422 because Gemini is unconfigured)
s, d = post_json(f'http://127.0.0.1:8000/api/v1/understanding/{img_col_id}')
print(f"Understanding (Unconfigured Gemini): status={s}, error_code={d.get('error', {}).get('code')}, message={d.get('message')}")
print(f"Errors list: {d.get('error', {}).get('details', {}).get('errors')}")

print("\n--- Pipeline Verification Successfully Executed ---")
