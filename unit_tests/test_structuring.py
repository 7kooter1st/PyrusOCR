import json
import runpy
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from autodococr.adapters import OCRResult
from autodococr.api import create_app
from autodococr.pipeline import Pipeline
from autodococr.resident import ResidentAdapter
from autodococr.structuring import build_prompt, enrich
from autodococr.ollama_adapter import OllamaAdapter
from unit_tests.test_ollama import install_transport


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


def test_ollama_uses_same_model_for_text_json_pass(monkeypatch, image_bytes):
    requests = []
    def handler(request):
        body = json.loads(request.content)
        requests.append(body)
        if len(requests) == 1:
            assert body['messages'][0]['images']
            return httpx.Response(200, json={'done': True, 'message': {'content': RAW}})
        assert body['format'] == 'json'
        assert all('images' not in message for message in body['messages'])
        assert body['model'] == requests[0]['model']
        return httpx.Response(200, json={'done': True, 'message': {'content': STRUCTURED}})
    install_transport(monkeypatch, handler)
    result = OllamaAdapter('test-model').recognize(image_bytes)
    assert len(requests) == 2 and not result.structuring_failed
    assert result.text == RAW and result.fields['manufacture_year'] == '2020'


def test_disabled_structuring_makes_only_ocr_call(tmp_path, image_bytes):
    def recognize(image, output): return RAW
    def unexpected(*args): pytest.fail('Second pass disabled')
    recognize.structure = unexpected
    backend = ResidentAdapter('qwen', str(tmp_path), structured_extraction=False,
                              loader=lambda *a, **k: recognize)
    backend.start()
    assert backend.recognize(image_bytes).text == RAW
    backend.close()


@pytest.mark.parametrize('kind', ['qwen', 'deepseek'])
def test_native_worker_reuses_model_for_second_pass(monkeypatch, tmp_path, kind):
    calls, loads = [], []
    class Inputs(dict):
        input_ids = [[1]]
        def to(self, device): return self
    class Model:
        device = 'cuda'
        def eval(self): return self
        def to(self, device): return self
        def generate(self, **kwargs):
            calls.append(kwargs)
            return [[1, 2]]
        def infer(self, tokenizer, **kwargs):
            calls.append(kwargs)
            return RAW if len(calls) == 1 else STRUCTURED
    class Processor:
        def apply_chat_template(self, *args, **kwargs): return Inputs()
        def batch_decode(self, *args, **kwargs):
            return [RAW if len(calls) == 1 else STRUCTURED]
    def load(*args, **kwargs):
        loads.append(1)
        return Model()
    monkeypatch.setitem(sys.modules, 'torch', SimpleNamespace(
        inference_mode=nullcontext, bfloat16='bf16'))
    monkeypatch.setitem(sys.modules, 'transformers', SimpleNamespace(
        Qwen3VLForConditionalGeneration=SimpleNamespace(from_pretrained=load),
        AutoProcessor=SimpleNamespace(from_pretrained=lambda *a, **k: Processor()),
        AutoModel=SimpleNamespace(from_pretrained=load),
        AutoTokenizer=SimpleNamespace(from_pretrained=lambda *a, **k: object())))
    cfg = {'kind': kind, 'model_path': 'weights', 'device': 'cuda',
           'image': str(tmp_path / 'input.png'), 'output': str(tmp_path / 'output'),
           'result': str(tmp_path / 'result.json'), 'structured_extraction': True,
           'structuring_prompt_prefix': build_prompt('')[:-2]}
    config_path = tmp_path / 'config.json'
    config_path.write_text(json.dumps(cfg), encoding='utf-8')
    monkeypatch.setattr(sys, 'argv', ['native_worker.py', str(config_path)])
    runpy.run_path(str(Path(__file__).parents[1] / 'autodococr/native_worker.py'), run_name='__main__')
    result = json.loads((tmp_path / 'result.json').read_text(encoding='utf-8'))
    assert result == {'text': RAW, 'structured_text': STRUCTURED}
    assert len(loads) == 1 and len(calls) == 2
