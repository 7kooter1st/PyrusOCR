"""Local Ollama backend using the existing OCRResult/BackendError contract."""
import base64
from urllib.parse import urlsplit
import httpx
from .adapters import OCRResult, BackendError

PROMPT = "Perform OCR. Extract ALL visible text verbatim, preserving labels, rows, numbers and punctuation. No explanations or inferred values."


def validate_local_url(value):
    parsed = urlsplit(value)
    if (parsed.scheme != 'http' or parsed.hostname not in {'127.0.0.1','localhost','::1'}
            or parsed.username or parsed.password or parsed.path not in {'','/'} or parsed.query or parsed.fragment):
        raise ValueError('Ollama base_url must be a loopback HTTP server root')
    return value.rstrip('/')


class OllamaAdapter:
    def __init__(self, model, base_url='http://127.0.0.1:11434', timeout=1800, num_ctx=8192, num_predict=4096,
                 structured_extraction=True):
        if not model or not model.strip():raise ValueError('Ollama model tag required')
        self.model, self.base_url = model, validate_local_url(base_url)
        self.timeout, self.num_ctx, self.num_predict = timeout, num_ctx, num_predict
        self.name = 'ollama:' + model
        self.structured_extraction = structured_extraction

    def recognize(self, image):
        payload = {'model':self.model,'stream':False,'think':False,
                   'keep_alive':'5m' if self.structured_extraction else 0,
                   'messages':[{'role':'user','content':PROMPT,'images':[base64.b64encode(image).decode('ascii')]}],
                   'options':{'temperature':0,'num_ctx':self.num_ctx,'num_predict':self.num_predict}}
        try:
            with httpx.Client(base_url=self.base_url, timeout=self.timeout, trust_env=False, follow_redirects=False) as client:
                response=client.post('/api/chat',json=payload)
                response.raise_for_status()
                result=response.json()
            text=result['message']['content']
            if result.get('error') or result.get('done') is not True or not isinstance(text,str) or not text.strip():
                raise ValueError('Incomplete or empty OCR response')
            recognized = OCRResult(text=text)
            if self.structured_extraction:
                from .structuring import enrich
                def generate(prompt):
                    structured_payload = dict(payload, format='json', keep_alive=0, messages=[
                        {'role': 'user', 'content': prompt}])
                    with httpx.Client(base_url=self.base_url, timeout=self.timeout, trust_env=False, follow_redirects=False) as client:
                        response = client.post('/api/chat', json=structured_payload)
                        response.raise_for_status()
                        result = response.json()
                    if result.get('error') or result.get('done') is not True or result.get('done_reason') == 'length':
                        raise ValueError('Incomplete structured response')
                    return result['message']['content']
                recognized = enrich(recognized, generate)
            return recognized
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            # Do not expose HTTP response bodies containing document text.
            raise BackendError('Local Ollama backend failed') from exc
