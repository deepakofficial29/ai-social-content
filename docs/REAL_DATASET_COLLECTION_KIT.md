# Real Dataset Collection Kit

## Structure

Create media and metadata under:

```text
backend/
  fixtures/
    real/
      image/
      carousel/
      ocr/
      product/
      event/
      video/
      audio/
```

Edit `backend/evaluation_dataset_real.json` using `backend/evaluation_real_template.json` as the format reference.

## Recommended composition

Target 30–50 samples:

- 8–10 single images
- 4–6 image carousels
- 4–6 images containing text
- 4–6 product images
- 4–6 event/activity images
- 4–6 videos with audio
- 2–4 silent videos
- 4–6 standalone audio files

## Per-sample record

Every sample needs:

- unique `sample_id`
- `media_type`
- `fixture_path`
- exact `license` or written permission
- `media_reference`
- manually verified `observable_facts`
- `avoid_claims`
- `expected_objective`
- `expected_audience`
- `evaluation_notes`
- optional reference caption

Do not add a fixture until its source and license are verified.
