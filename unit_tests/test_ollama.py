import base64
import json
import httpx
import pytest
from pydantic import ValidationError
from autodococr import ollama_adapter
from autodococr.adapters import BackendError
from autodococr.config import Settings


def install_transport(monkeypatch, handler):
    real_client=httpx.Client
    monkeypatch.setattr(ollama_adapter.httpx,'Client',lambda **kw:real_client(transport=httpx.MockTransport(handler),**kw))


def test_vision_request_and_contract(monkeypatch,image_bytes):
    def handler(request):
        assert request.url.host=='127.0.0.1' and request.url.path=='/api/chat'
        body=json.loads(request.content)
        assert base64.b64decode(body['messages'][0]['images'][0])==image_bytes
        assert body['keep_alive']==0 and body['think'] is False and body['stream'] is False
        assert body['options']['temperature']==0
        return httpx.Response(200,json={'done':True,'message':{'content':'Паспорт транспортного средства'}})
    install_transport(monkeypatch,handler)
    backend=ollama_adapter.OllamaAdapter('qwen3.8:27b', structured_extraction=False)
    assert backend.recognize(image_bytes).text=='Паспорт транспортного средства'


@pytest.mark.parametrize('response',[{'done':False,'message':{'content':'partial'}},{'done':True,'message':{'content':''}},{'error':'private document text'}])
def test_bad_responses_are_backend_errors(monkeypatch,image_bytes,response):
    install_transport(monkeypatch,lambda request:httpx.Response(200,json=response))
    with pytest.raises(BackendError,match='Local Ollama backend failed'):
        ollama_adapter.OllamaAdapter('qwen3.8:27b').recognize(image_bytes)


def test_connection_error_is_backend_error(monkeypatch,image_bytes):
    def handler(request):raise httpx.ConnectError('unavailable',request=request)
    install_transport(monkeypatch,handler)
    with pytest.raises(BackendError):ollama_adapter.OllamaAdapter('qwen3.8:27b').recognize(image_bytes)


def test_ollama_config_needs_no_native_python():
    settings=Settings.model_validate({'backends':[{'kind':'ollama','model':'qwen3.8:27b'}]})
    assert settings.build_pipeline().backends[0].name=='ollama:qwen3.8:27b'


@pytest.mark.parametrize('url',['https://example.com','http://192.168.1.1:11434','http://localhost:11434/api','http://user:pass@localhost:11434'])
def test_nonlocal_or_invalid_urls_rejected(url):
    with pytest.raises(ValidationError):
        Settings.model_validate({'backends':[{'kind':'ollama','model':'qwen3.8:27b','base_url':url}]})


def test_multiple_ollama_tags_are_distinct():
    Settings.model_validate({'backends':[{'kind':'ollama','model':'one'},{'kind':'ollama','model':'two'}]})
    with pytest.raises(ValidationError):Settings.model_validate({'backends':[{'kind':'ollama','model':'one'},{'kind':'ollama','model':'one'}]})
