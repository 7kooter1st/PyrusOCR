import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
import pytest
import httpx
from autodococr.adapters import LMStudioAdapter, NativeAdapter, BackendError, decode_output

@pytest.mark.parametrize("text", ['{"fields":{"vin_pin":123}}', '{"fields":{"secret":"x"}}', '{broken'])
def test_malformed_structured_output_rejected(text):
    with pytest.raises(ValueError):
        decode_output(text)

def test_markdown_json_fences():
    result = decode_output('```json\n{"document_type":"sts","fields":{"vin_pin":"ABC1234"}}\n```')
    assert result.fields["vin_pin"] == "ABC1234"

def test_lmstudio_adapter_request(monkeypatch, image_bytes):
    def handler(request):
        body = json.loads(request.content)
        assert body["temperature"] == 0
        assert body["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"document_type":"sts","fields":{"vin_pin":"ABC1234"}}'}}]})
    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs))
    assert LMStudioAdapter("test").recognize(image_bytes).fields["vin_pin"] == "ABC1234"

def test_native_cleanup_success(monkeypatch, tmp_path, image_bytes):
    paths = []
    def run(args, **kwargs):
        config_path = Path(args[-1])
        config = json.loads(config_path.read_text())
        paths.append(config_path.parent)
        assert Path(config["image"]).exists()
        Path(config["result"]).write_text(json.dumps({"text": "recognized text"}))
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(subprocess, "run", run)
    result = NativeAdapter("qwen", "python", "model", temp_root=str(tmp_path)).recognize(image_bytes)
    assert result.text == "recognized text"
    assert paths and not paths[0].exists()
    assert not list(tmp_path.iterdir())

@pytest.mark.parametrize("failure", [subprocess.TimeoutExpired("worker", 1), subprocess.CalledProcessError(1, "worker")])
def test_native_cleanup_failure(monkeypatch, tmp_path, image_bytes, failure):
    def run(*args, **kwargs):
        raise failure
    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(BackendError):
        NativeAdapter("qwen", "python", "model", temp_root=str(tmp_path)).recognize(image_bytes)
    assert not list(tmp_path.iterdir())
