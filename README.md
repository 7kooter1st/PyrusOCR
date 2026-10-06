# AutoDocOCR

Python pipeline for vehicle document recognition (PTS, EPTS, STS).
Implementation follows plan.md. Existing test_*.py are legacy manual model launchers,
not unit tests; automated tests will live in tests/.

## Dependencies

requirements.txt: API and pipeline.
requirements-dev.txt: development and unit tests.
requirements/: separate optional model environments.
*-installed.txt: package-version snapshots of existing working environments;
CUDA wheels require the appropriate vendor index. Qwen currently uses a development
Transformers build, so the version snapshot alone does not reproduce its source commit.
LM Studio adapters use its local HTTP server and need no Python model runtime.

## Excluded local assets

Model weights, environments, images, OCR outputs and logs are ignored by Git.
They remain on disk. No model weights belong in requirements.txt.
Existing download_lmstudio_models.cmd contains the existing LM Studio download commands.
Local model paths are currently in the legacy launch scripts.
