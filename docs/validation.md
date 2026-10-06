# Local validation status

- 68 unit/API tests passed on Python 3.12 in the isolated .venv.
- Actual Uvicorn HTTP smoke checked health, masks, OpenAPI and invalid image rejection.
- No real document recognition/accuracy benchmark was performed.
- LM Studio HTTP port 1234 was not listening during validation.
- Native GPU model inference is not covered by the mocked adapter tests.
- PDF, automatic perspective correction/cropping and rotation without EXIF remain extensions.
- Native workers reload weights per pass; persistent GPU workers remain an optimization.
- GitHub origin is configured; SSH currently returns Permission denied (publickey).
- Local commits use the technical author AutoDocOCR automation.
