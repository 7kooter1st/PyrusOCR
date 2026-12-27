from unittest.mock import Mock

import pytest
from PIL import Image

from autodococr.contracts import Options
from autodococr.direct import groups, read_page
from autodococr.images import PreparedImage
from autodococr.masks import DOCUMENT_FIELDS
from autodococr.orientation import correct_orientation
from autodococr.pipeline import Pipeline
from autodococr.resident import ResidentAdapter


@pytest.mark.parametrize("kind", DOCUMENT_FIELDS)
def test_templates(kind):
    chunks = list(groups(kind))
    assert all(0 < len(chunk) <= 20 for chunk in chunks)
    keys = sum(chunks, [])
    assert len(set(keys)) == len(keys)
    assert set(keys) == set(DOCUMENT_FIELDS[kind]) - ({"make_model"} if kind == "pts" else set())


def test_direct(monkeypatch, tmp_path):
    monkeypatch.setenv("PYRUSOCR_DIRECT_JSON", "true")
    runtime = Mock()
    runtime.query.side_effect = [
        '```json\n{"document_type":"pts"}\n```',
        '{"fields":{"make":"ABC","model":{},"wrong":"x","owner_name":"wrong group"}}',
        '{"fields":{"owner_name":"Bank","sale_date":" null "}}']
    adapter = ResidentAdapter("qwen", tmp_path, loader=lambda *a, **kw: runtime)
    adapter.start()
    result = adapter.recognize(b"page")
    assert result.fields == {"make": "ABC", "owner_name": "Bank"}
    assert [c.args[-1] for c in runtime.query.call_args_list] == [64, 1024, 1024]
    runtime.assert_not_called()


def test_hint(monkeypatch, tmp_path):
    monkeypatch.setenv("PYRUSOCR_DIRECT_JSON", "true")
    runtime = Mock()
    runtime.query.return_value = '{"fields":{"series":"0012"}}'
    adapter = ResidentAdapter("qwen", tmp_path, loader=lambda *a, **kw: runtime)
    adapter.start()
    pipeline = Pipeline([adapter], preprocessor=Mock())
    pipeline.preprocessor.prepare.return_value = PreparedImage(b"x", 10, 10, [])
    result = pipeline.run(b"x", Options(document_type="passport"))
    assert result.document.series == "0012"
    assert runtime.query.call_count == 1


def test_bad_structure():
    with pytest.raises(ValueError):
        read_page(lambda *_: '{"document_type":"sts","fields":{}}', "passport")


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
def test_orientation(monkeypatch, angle):
    monkeypatch.setenv("PYRUSOCR_ORIENTATION", "paddle")
    monkeypatch.setattr("autodococr.paddle_orientation.angle", lambda _: angle)
    image = Image.new("RGB", (4, 8))
    image.putpixel((0, 0), (1, 2, 3))
    fixed, issues = correct_orientation(image.rotate(-angle, expand=True))
    assert fixed.tobytes() == image.tobytes()
    assert bool(issues) == bool(angle)


def test_osd_fallback(monkeypatch):
    monkeypatch.setenv("PYRUSOCR_ORIENTATION", "paddle")
    monkeypatch.setattr("autodococr.paddle_orientation.angle", Mock(side_effect=RuntimeError))
    monkeypatch.setattr("autodococr.orientation.osd", lambda im: (im, []))
    assert correct_orientation(None)[1] == ["paddle_fallback"]
