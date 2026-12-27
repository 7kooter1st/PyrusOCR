import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from autodococr.adapters import OCRResult
from autodococr.api import create_app
from autodococr.pipeline import Pipeline
from autodococr.resident import ResidentAdapter
from autodococr.structuring import build_prompt, enrich


RAW = 'Паспорт транспортного средства\nМарка и модель автомобиля TOYOTA CAMRY\nГод изготовления автомобиля 2020'
STRUCTURED = json.dumps({'document_type': 'pts', 'fields': {
    'make_model': 'TOYOTA CAMRY', 'manufacture_year': '2020'}}, ensure_ascii=False)


def test_second_pass_recovers_fields_missing_from_label_parser(tmp_path, image_bytes):
    calls = []
    def recognize(image, output):
        calls.append('ocr')
        return RAW
    def structure(prompt, image, output):
        assert RAW in json.loads(prompt.split('OCR text (JSON string): ')[1])
        calls.append('structure')
        return STRUCTURED
    recognize.structure = structure
    backend = ResidentAdapter('qwen', str(tmp_path), loader=lambda *a, **k: recognize)
    with TestClient(create_app(Pipeline([backend]))) as client:
        response = client.post('/v1/recognize', files={'file': ('input.png', image_bytes)})
        assert response.status_code == 200
        data = response.json()
        assert data['vehicle']['description'] == 'TOYOTA CAMRY'
        assert data['vehicle']['manufacture_year'] == 2020
        assert data['document']['make_model'] == 'TOYOTA CAMRY'
        assert data['attempts'] == ['qwen']
    assert calls == ['ocr', 'structure']


@pytest.mark.parametrize('content', ['plain text', '{broken', '[]',
    '{"document_type":"pts","fields":{"make":123}}',
    '{"document_type":"pts","fields":{"invented":"value"}}'])
def test_invalid_json_keeps_original_ocr(content):
    result = enrich(OCRResult(text=RAW), lambda _: content)
    assert result.structuring_failed and result.text == RAW and not result.fields


def test_generation_failure_is_reported_without_losing_ocr(tmp_path, image_bytes):
    def recognize(image, output):
        return 'Паспорт транспортного средства\nГод выпуска: 2020'
    def fail(*args):
        raise RuntimeError('PRIVATE_DOCUMENT')
    recognize.structure = fail
    backend = ResidentAdapter('qwen', str(tmp_path), loader=lambda *a, **k: recognize)
    backend.start()
    response = Pipeline([backend]).run(image_bytes)
    assert response.vehicle.manufacture_year == 2020
    assert 'structuring_failed' in [issue.code for issue in response.issues]
    assert 'PRIVATE_DOCUMENT' not in response.model_dump_json()
    backend.close()


def test_disabled_structuring_makes_only_ocr_call(tmp_path, image_bytes):
    def recognize(image, output): return RAW
    def unexpected(*args): pytest.fail('Second pass disabled')
    recognize.structure = unexpected
    backend = ResidentAdapter('qwen', str(tmp_path), structured_extraction=False,
                              loader=lambda *a, **k: recognize)
    backend.start()
    assert backend.recognize(image_bytes).text == RAW
    backend.close()
