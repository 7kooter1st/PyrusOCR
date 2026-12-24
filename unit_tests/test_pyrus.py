import copy
import io
import json
from pathlib import Path
import httpx
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from autodococr.adapters import OCRResult
from autodococr.api import create_app
from autodococr.contracts import PipelineError
from autodococr.pipeline import Pipeline
from autodococr.pyrus_client import PyrusClient, PyrusConfig
from autodococr.pyrus_mapping import plan_updates, walk_fields
from autodococr.pyrus_service import PyrusService, document_pages
from conftest import FakeBackend


@pytest.fixture
def form():
    return json.loads(Path('api/pyrus/form_fields.example.json').read_text(encoding='utf-8'))


def task_for(form):
    def fields(fs):
        return [dict(id=f['id'], type=f['type'], name=f['name'],
                     value={'fields': fields(f['info']['fields'])} if f['type'] == 'title' else None)
                for f in fs]
    return {'id': 42, 'form_id': form['id'], 'fields': fields(form['fields'])}


def doc(kind='pts', **fields):
    return {'document_type': kind, 'fields': fields}


def flattened(body):
    return flatten_updates(body['field_updates'])


def flatten_updates(fields):
    values = {}
    for f in fields:
        if isinstance(f['value'], dict):
            values.update(flatten_updates(f['value']['fields']))
        else:
            values[f['id']] = f['value']
    return values


@pytest.mark.parametrize('kind,fields,expected', [
    ('pts', {'vin_pin': 'ABC1234', 'manufacture_year': 2020}, {314: 'ABC1234', 319: '2020'}),
    ('epts', {'passport_number': '0000123', 'category_tr_ts': 'N3'}, {321: '0000123', 334: 'N3'}),
    ('sts', {'registration_number': 'А001АА77', 'certificate_number': '000123'}, {399: 'А001АА77', 398: '000123'}),
    ('psm', {'machine_number': '000444', 'issue_date': '2020-01-02'}, {364: '000444', 354: '2020-01-02'}),
    ('passport', {'series': '00 01', 'number': '000123', 'birth_date': '1990-01-01'}, {285: '00 01', 286: '000123', 310: '1990-01-01'}),
])
def test_five_distinct_payloads(form, kind, fields, expected):
    result = plan_updates(task_for(form), form, [doc(kind, **fields)])
    assert flattened(result['requests'][kind]['json']) == expected
    assert result['requests'][kind]['path'] == 'tasks/42/comments'
    assert not result['write_performed']
    # Title sections must wrap their fields, rather than flattening IDs.
    if kind != 'sts':
        assert any(isinstance(f['value'], dict) for f in result['requests'][kind]['json']['field_updates'])


@pytest.mark.parametrize('existing', ['OLD', '0', 0, False, [], {}])
def test_only_empty_fields(form, existing):
    task = task_for(form)
    next(f for f, _ in walk_fields(task['fields']) if f['id'] == 314)['value'] = existing
    result = plan_updates(task, form, [doc(vin_pin='NEW1234')])
    assert not result['combined_request']['json']['field_updates']
    assert result['skipped'][0]['reason'] == 'already_filled'


def test_conflicts_across_types_never_write(form):
    result = plan_updates(task_for(form), form, [doc(vin_pin='ABC1234'), doc('epts', vin_pin='XYZ1234')])
    assert result['conflicts'][0]['field_id'] == 314
    assert not result['combined_request']['json']['field_updates']


def test_renumbered_form_resolves_codes(form):
    for f, _ in walk_fields(form['fields']):
        f['id'] += 1000
        if f.get('info', {}).get('code') == 'VehiclePassportVIN':
            f['name'] = 'Changed display name'
        if f.get('type') == 'title':
            f['name'] = 'Changed section name'
    result = plan_updates(task_for(form), form, [doc(vin_pin='ABC1234')])
    assert flattened(result['combined_request']['json']) == {1314: 'ABC1234'}


def test_missing_ambiguous_changed_targets_and_unreadable_current_value(form):
    task = task_for(form)
    target = next(f for f, _ in walk_fields(form['fields']) if f['id'] == 314)
    target['type'] = 'number'
    result = plan_updates(task, form, [doc(vin_pin='ABC1234')])
    assert result['skipped'][0]['reason'] == 'target_type_changed'
    target['type'] = 'text'
    task['fields'] = []
    assert plan_updates(task, form, [doc(vin_pin='ABC1234')])['skipped'][0]['reason'] == 'current_value_unavailable'
    group = next(f for f in form['fields'] if f['id'] == 289)
    duplicate = copy.deepcopy(target)
    duplicate['id'] = 999
    group['info']['fields'].append(duplicate)
    assert plan_updates(task_for(form), form, [doc(vin_pin='ABC1234')])['skipped'][0]['reason'] == 'ambiguous_target'


def test_empty_null_unmapped_invalid_date_are_not_written(form):
    result = plan_updates(task_for(form), form, [doc('psm', issue_date='31.02.2020', engine_number=None),
                                              doc(engine_power_kw=100.0)])
    assert not result['combined_request']['json']['field_updates']
    assert {s['reason'] for s in result['skipped']} == {'invalid_date', 'unmapped_field'}


def test_pyrus_auth_reads_refresh_and_download_never_use_yaml(image_bytes):
    calls = []
    def handler(request):
        calls.append((request.method, request.url.path))
        if request.url.path == '/auth':
            assert json.loads(request.content) == {'login': 'test', 'security_key': 'secret'}
            return httpx.Response(200, json={'access_token': 'new', 'api_url': 'https://internal/v4/'})
        if request.headers.get('Authorization') == 'Bearer stale':
            return httpx.Response(401)
        if 'download' in request.url.path:
            return httpx.Response(200, content=image_bytes)
        return httpx.Response(200, json={'task': {'id': 42, 'form_id': 1, 'fields': []}})
    cfg = PyrusConfig(42, auth_url='https://internal/auth', api_url='https://internal/v4',
                      login='test', security_key='secret', access_token='stale')
    with PyrusClient(cfg, httpx.MockTransport(handler)) as client:
        assert client.get_task()['id'] == 42
        assert client.download(123) == image_bytes
    assert calls.count(('POST', '/auth')) == 1
    assert calls.count(('GET', '/v4/tasks/42')) == 2


def test_download_limit_and_no_write_retry():
    cfg = PyrusConfig(42, access_token='token', max_file_bytes=2)
    calls = []
    def handler(request):
        calls.append(request.method)
        if request.method == 'POST':
            raise httpx.ReadTimeout('secret must not escape')
        return httpx.Response(200, content=b'123')
    with PyrusClient(cfg, httpx.MockTransport(handler)) as client:
        with pytest.raises(PipelineError, match='Превышен'):
            client.download(1)
        with pytest.raises(PipelineError) as exc:
            client.update_fields({'field_updates': []})
        assert 'secret' not in str(exc.value)
    assert calls == ['GET', 'POST']


def service_client(form, image_bytes, change_before_apply=False):
    task = task_for(form)
    task['fields'].append({'id': 282, 'type': 'file', 'code': 'FilesForRecognition',
                           'value': [{'id': 123, 'name': 'misleading-passport.png', 'url': 'https://untrusted/file'}]})
    class Client:
        config = PyrusConfig(42)
        writes = []
        reads = 0
        def get_task(self):
            self.reads += 1
            if self.reads == 2 and change_before_apply:
                next(f for f, _ in walk_fields(task['fields']) if f['id'] == 314)['value'] = 'FILLED DURING OCR'
            return copy.deepcopy(task)
        def get_form(self, form_id):
            return copy.deepcopy(form)
        def download(self, file_id):
            return image_bytes
        def update_fields(self, body):
            self.writes.append(body)
            return {}
    return Client()


def test_process_detects_content_preview_and_apply(form, image_bytes):
    pipeline = Pipeline([FakeBackend(OCRResult(text='Паспорт транспортного средства\nVIN: ABC1234'))])
    client = service_client(form, image_bytes)
    service = PyrusService(client, pipeline)
    result = service.process()
    assert not client.writes and not result['write_performed']
    assert result['files'][0]['document_type'] == 'pts'
    result = service.process('apply')
    assert result['write_performed']
    assert flattened(client.writes[0]) == {314: 'ABC1234'}


def test_apply_rechecks_empty_fields(form, image_bytes):
    pipeline = Pipeline([FakeBackend(OCRResult(text='Паспорт транспортного средства\nVIN: ABC1234'))])
    client = service_client(form, image_bytes, change_before_apply=True)
    result = PyrusService(client, pipeline).process('apply')
    assert not client.writes and not result['write_performed']


def test_failed_attachment_blocks_apply(form, image_bytes):
    client = service_client(form, image_bytes)
    def fail(*args):
        raise PipelineError('pyrus_download_failed', 'failed', 502)
    client.download = fail
    result = PyrusService(client, None).process('apply')
    assert result['apply_blocked'] and not client.writes


@pytest.mark.parametrize('kind,text,expected', [
    ('passport', 'Паспорт гражданина Российской Федерации\nФамилия: ТЕСТОВ\nСерия: 00 01\nНомер: 000123\nДата рождения: 01.02.1990', {'last_name': 'ТЕСТОВ', 'series': '00 01', 'number': '000123', 'birth_date': '1990-02-01'}),
    ('psm', 'Паспорт самоходной машины\nЗаводской № машины (рамы): 000123\nГод выпуска: 2020', {'machine_number': '000123', 'manufacture_year': 2020}),
])
def test_new_contracts_conservative_label_extraction(kind, text, expected, image_bytes):
    response = Pipeline([FakeBackend(OCRResult(text=text))]).run(image_bytes)
    assert response.document_type.value == kind
    assert response.status == 'processed'
    for key, value in expected.items():
        assert response.document.model_dump()[key] == value


def test_pdf_two_pages_and_limits():
    image = Image.new('RGB', (400, 600), 'white')
    out = io.BytesIO()
    image.save(out, format='PDF', save_all=True, append_images=[image])
    pages = list(document_pages(out.getvalue()))
    assert len(pages) == 2 and all(p.startswith(b'\x89PNG') for p in pages)
    with pytest.raises(PipelineError) as exc:
        list(document_pages(out.getvalue(), max_pages=1))
    assert exc.value.code == 'pdf_page_limit'
    with pytest.raises(PipelineError):
        list(document_pages(b'%PDFbroken'))


def test_pdf_continuation_and_page_conflicts(image_bytes):
    class Backend:
        name = 'pages'
        def __init__(self, results):
            self.results = iter(results)
        def recognize(self, _):
            return next(self.results)
    pipeline = Pipeline([Backend([OCRResult(text='Паспорт транспортного средства\nVIN: ABC1234'),
                                  OCRResult(text='Цвет кузова: красный')])])
    result = pipeline.run_pages([image_bytes, image_bytes])
    assert result.document_type.value == 'pts'
    assert result.document.body_color == 'красный'
    pipeline = Pipeline([Backend([OCRResult(document_type='pts', fields={'vin_pin': 'ABC1234'}),
                                  OCRResult(fields={'vin_pin': 'XYZ1234'})])])
    result = pipeline.run_pages([image_bytes, image_bytes])
    assert result.document.vin_pin is None
    assert result.document_field_status['vin_pin'].status.value == 'conflict'
    pipeline = Pipeline([Backend([OCRResult(document_type='pts'), OCRResult(document_type='passport')])])
    with pytest.raises(PipelineError) as exc:
        pipeline.run_pages([image_bytes, image_bytes])
    assert exc.value.code == 'mixed_document_pdf'


def test_safe_file_redirect_and_reject_external_server(image_bytes):
    def handler(request):
        if 'download' in request.url.path:
            return httpx.Response(302, headers={'location': 'https://untrusted/file'})
        return httpx.Response(200, content=image_bytes)
    with PyrusClient(PyrusConfig(42, access_token='token'), httpx.MockTransport(handler)) as client:
        with pytest.raises(PipelineError) as exc:
            client.download(123)
        assert exc.value.code == 'pyrus_download_redirect'


def test_http_process_full_cycle(form, image_bytes, monkeypatch):
    monkeypatch.setenv('PYRUS_TASK_ID', '42')
    monkeypatch.setenv('PYRUS_ACCESS_TOKEN', 'test-token')
    monkeypatch.delenv('PYRUS_MAPPING_PATH', raising=False)
    task = task_for(form)
    task['fields'].append({'id': 282, 'type': 'file', 'code': 'FilesForRecognition', 'value': [{'id': 123}]})
    writes = []
    def handler(request):
        assert request.headers['Authorization'] == 'Bearer test-token'
        if request.method == 'POST':
            assert request.url.path == '/v4/tasks/42/comments'
            writes.append(json.loads(request.content))
            return httpx.Response(200, json={'task': task})
        if '/download/' in request.url.path:
            return httpx.Response(200, content=image_bytes)
        if '/forms/' in request.url.path:
            return httpx.Response(200, json=form)
        return httpx.Response(200, json={'task': task})
    factory = lambda config: PyrusClient(config, httpx.MockTransport(handler))
    pipeline = Pipeline([FakeBackend(OCRResult(text='Паспорт транспортного средства\nVIN: ABC1234'))])
    api = TestClient(create_app(pipeline=pipeline, pyrus_client_factory=factory))
    assert not api.post('/v1/pyrus/process', json={}).json()['write_performed']
    assert not writes
    result = api.post('/v1/pyrus/process', json={'mode': 'apply'})
    assert result.status_code == 200 and result.json()['write_performed']
    assert flattened(writes[0]) == {314: 'ABC1234'}


def test_offline_api_never_creates_client(form):
    def forbidden(*args):
        raise AssertionError('offline preview created a network client')
    api = TestClient(create_app(pyrus_client_factory=forbidden))
    response = api.post('/v1/pyrus/preview', json={'task': task_for(form), 'form': form,
                       'documents': [doc('passport', series='00 01', number='000123')]})
    assert response.status_code == 200
    assert flattened(response.json()['combined_request']['json']) == {285: '00 01', 286: '000123'}
    assert api.post('/v1/pyrus/preview', json={'task': {}, 'form': {}, 'documents': [doc(unknown='x')]}).status_code == 422


def test_process_requires_explicit_configuration(monkeypatch):
    monkeypatch.delenv('PYRUS_TASK_ID', raising=False)
    api = TestClient(create_app())
    result = api.post('/v1/pyrus/process', json={})
    assert result.status_code == 503
    assert result.json()['error']['code'] == 'pyrus_not_configured'


def test_login_without_manual_token(monkeypatch):
    monkeypatch.delenv("PYRUS_ACCESS_TOKEN", raising=False)
    monkeypatch.setenv("PYRUS_LOGIN", "user")
    monkeypatch.setenv("PYRUS_SECURITY_KEY", "key")
    def handler(request):
        if request.method == "POST":
            assert json.loads(request.content) == {"login": "user", "security_key": "key"}
            return httpx.Response(200, json={"access_token": "temporary"})
        assert request.headers["Authorization"] == "Bearer temporary"
        return httpx.Response(200, json={"task": {"id": 42, "fields": []}})
    with PyrusClient(PyrusConfig.from_environment(42), httpx.MockTransport(handler)) as client:
        assert client.get_task()["id"] == 42


def page_service(form, monkeypatch, *results):
    from unittest.mock import Mock
    image = Image.new("RGB", (410, 600), "white")
    buf = io.BytesIO()
    image.save(buf, format="PDF", save_all=True, append_images=[image] * (len(results)-1))
    client = service_client(form, buf.getvalue())
    backend = Mock()
    backend.name = "qwen"
    backend.recognize.side_effect = results
    monkeypatch.setenv("PYRUSOCR_ORIENTATION", "paddle")
    monkeypatch.setattr("autodococr.paddle_orientation.angle", lambda im: 270)
    monkeypatch.setattr("autodococr.images.deskew", lambda im: (im, []))
    return PyrusService(client, Pipeline([backend]))


def test_pts_and_empty_epts(form, monkeypatch):
    from autodococr.masks import DOCUMENT_FIELDS
    fields = {k: "2020-01-02" if k.endswith("_date") else "TEXT"
              for k in list(DOCUMENT_FIELDS["pts"])[:33]}
    fields.update(vin_pin="ABC1234", manufacture_year="2020", engine_power_kw="100",
                  engine_power_hp="136", engine_displacement_cm3="1800",
                  max_permissible_mass_kg="2000", curb_mass_kg="1400")
    service = page_service(form, monkeypatch, OCRResult(document_type="pts", fields=fields),
                           OCRResult(document_type="epts"))
    report = service.process("apply")
    assert report["write_performed"] and report["partial"]
    assert flattened(service.client.writes[0])[314] == "ABC1234"
    pages = report["files"][0]["pages"]
    assert [p["extracted_count"] for p in pages] == [33, 0]
    assert [p["document_type"] for p in pages] == ["pts", "epts"]
    assert all(p["rotation_clockwise"] == 90 and p["duration_ms"] > 0 for p in pages)
    assert "no_extracted_fields" in pages[1]["issues"]


def test_error_then_conflicting_vins_and_passport(form, monkeypatch):
    from autodococr.adapters import BackendError
    service = page_service(form, monkeypatch, BackendError("private"),
        OCRResult(document_type="pts", fields={"vin_pin":"ABC1234", "manufacture_year":"2020"}),
        OCRResult(document_type="sts", fields={"vin_pin":"XYZ1234"}),
        OCRResult(document_type="passport", fields={"number":"000123"}))
    report = service.process("apply")
    assert report["errors"][0]["page"] == 1
    assert report["files"][0]["pages"][0]["rotation_clockwise"] == 90
    assert report["conflicts"][0]["scope"] == "vehicle"
    assert flattened(service.client.writes[0]) == {286:"000123"}
    assert "private" not in json.dumps(report)


def test_same_vin_different_year(form, monkeypatch):
    service = page_service(form, monkeypatch, *[
        OCRResult(document_type="pts", fields={"vin_pin":"ABC1234", "manufacture_year":year})
        for year in ("2020", "2021")])
    report = service.process("apply")
    assert report["conflicts"][0]["field_id"] == 319
    assert len(service.client.writes) == 1
    assert flattened(service.client.writes[0]) == {314:"ABC1234"}


def test_different_people_preview(form, monkeypatch):
    service = page_service(form, monkeypatch,
        OCRResult(document_type="passport", fields={"number":"000123"}),
        OCRResult(document_type="passport", fields={"number":"000124"}),
        OCRResult(document_type="pts", fields={"vin_pin":"ABC1234"}))
    report = service.process("preview")
    assert report["conflicts"][0]["scope"] == "person"
    assert flattened(report["combined_request"]["json"]) == {314:"ABC1234"}
    assert not service.client.writes


def test_unlinked_source(form, monkeypatch):
    service = page_service(form, monkeypatch,
        OCRResult(document_type="pts", fields={"vin_pin":"ABC1234"}),
        OCRResult(document_type="sts", fields={"registration_number":"А001АА77"}))
    report = service.process("apply")
    assert report["conflicts"][0]["reason"] == "identity_unverified"
    assert flattened(service.client.writes[0]) == {314:"ABC1234"}
