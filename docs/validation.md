# Local validation status

- 102 unit/API/integration tests passed on Python 3.12 in the isolated .venv.
- Actual Uvicorn HTTP smoke checked health, masks, OpenAPI and invalid image rejection.
- No real document recognition/accuracy benchmark was performed.
- Native GPU model inference is not covered by the mocked adapter tests.
- The Pyrus integration renders PDF attachments; the single-image /v1/recognize endpoint still accepts images only.
- Pyrus reads/writes were checked with HTTP mocks, not against the closed network.
- PSM and Russian passport contracts and conservative extraction are implemented; real OCR quality remains unvalidated.
- Automatic perspective correction/cropping and rotation without EXIF remain extensions.
- Native workers reload weights per pass; persistent GPU workers remain an optimization.
- Local commits use the technical author AutoDocOCR automation.
