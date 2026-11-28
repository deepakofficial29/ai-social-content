# Evaluation Dataset

`evaluation_dataset.json` contains 50 synthetic samples covering single images, OCR, carousels, people, events, video, audio and insufficient-evidence cases.

Each sample contains a unique ID, media type/reference, observable facts, contextual information, avoid-claims, expected objective/audience, evaluation notes, optional reference caption and provenance source.

Synthetic references are not substitute media files and must not be represented as legally sourced real media. Production evaluation should attach reviewed fixtures and source licenses or use internal media with appropriate permission.

## Real dataset

`evaluation_dataset_real.json` is a separate manifest. It must contain:

- a repository-relative `fixture_path` to an actual, locally stored media fixture;
- verified license or written usage permission;
- manually authored observable facts;
- avoid-claims;
- a reference caption where appropriate;
- independent human-review expectations.

The API rejects the current placeholder manifest because no verified real fixture or license is attached.
