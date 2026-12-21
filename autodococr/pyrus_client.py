"""Pyrus v4 client. Credentials are supplied by environment, never by sample YAML."""
import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit
import httpx
from .contracts import PipelineError


@dataclass
class PyrusConfig:
    task_id: int
    auth_url: str = 'https://accounts.pyrus.com/api/v4/auth'
    api_url: str = 'https://api.pyrus.com/v4'
    login: str = field(default='', repr=False)
    security_key: str = field(default='', repr=False)
    access_token: str = field(default='', repr=False)
    files_url: str = ''
    attachment_codes: tuple[str, ...] = ('FilesForRecognition',)
    attachment_names: tuple[str, ...] = ('Паспорт/ПТС/ПСМ',)
    timeout: float = 60
    max_file_bytes: int = 20 * 1024 * 1024
    max_attachments: int = 20

    @classmethod
    def from_environment(cls, task_id=None):
        try:
            task_id = int(os.environ['PYRUS_TASK_ID'] if task_id is None else task_id)
            if task_id <= 0:
                raise ValueError()
        except (KeyError, ValueError):
            raise PipelineError('pyrus_not_configured', 'Задайте PYRUS_TASK_ID и авторизацию Pyrus', 503) from None
        return cls(task_id=task_id,
                   auth_url=os.getenv('PYRUS_AUTH_URL', cls.auth_url),
                   api_url=os.getenv('PYRUS_API_URL', cls.api_url),
                   login=os.getenv('PYRUS_LOGIN', ''), security_key=os.getenv('PYRUS_SECURITY_KEY', ''),
                   access_token=os.getenv('PYRUS_ACCESS_TOKEN', ''),
                   files_url=os.getenv('PYRUS_FILES_URL', ''),
                   attachment_codes=tuple(filter(None, os.getenv('PYRUS_ATTACHMENT_CODES', 'FilesForRecognition').split(','))),
                   attachment_names=tuple(filter(None, os.getenv('PYRUS_ATTACHMENT_NAMES', 'Паспорт/ПТС/ПСМ').split(','))))


class PyrusClient:
    def __init__(self, config: PyrusConfig, transport=None):
        self.config = config
        self.token = config.access_token
        self.api_url = config.api_url.rstrip('/')
        self.files_url = config.files_url.rstrip('/')
        self.http = httpx.Client(timeout=config.timeout, proxy=os.getenv("PYRUS_PROXY_URL") or None,
                                 trust_env=False, transport=transport, follow_redirects=False)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.http.close()

    def authenticate(self):
        if not self.config.login or not self.config.security_key:
            raise PipelineError('pyrus_not_configured', 'Задайте токен или логин и ключ Pyrus', 503)
        result = self._send('POST', self.config.auth_url,
                            json={'login': self.config.login, 'security_key': self.config.security_key})
        try:
            self.token = result['access_token']
            self.api_url = result.get('api_url', self.api_url).rstrip('/')
            self.files_url = result.get('files_url', '').rstrip('/')
            if not isinstance(self.token, str) or not self.token:
                raise ValueError()
            for url in filter(None, (self.api_url, self.files_url)):
                if urlsplit(url).scheme not in ('http', 'https') or not urlsplit(url).hostname:
                    raise ValueError()
        except (KeyError, TypeError, AttributeError, ValueError):
            raise PipelineError('pyrus_invalid_response', 'Некорректный ответ авторизации Pyrus', 502) from None

    def _send(self, method, url, **kwargs):
        try:
            response = self.http.request(method, url, **kwargs)
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict) or result.get('error'):
                raise ValueError()
            return result
        except (httpx.HTTPError, ValueError):
            raise PipelineError('pyrus_request_failed', 'Запрос Pyrus не выполнен; проверьте подключение и права', 502) from None

    def request(self, method, path, **kwargs):
        if not self.token:
            self.authenticate()
        # Only a 401 is retried; writes are never retried after timeouts or 5xx.
        url = self.api_url + '/' + path.lstrip('/')
        try:
            response = self.http.request(method, url, headers={'Authorization': 'Bearer ' + self.token}, **kwargs)
            if response.status_code == 401 and self.config.login and self.config.security_key:
                self.authenticate()
                response = self.http.request(method, self.api_url + '/' + path.lstrip('/'),
                                             headers={'Authorization': 'Bearer ' + self.token}, **kwargs)
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict) or result.get('error'):
                raise ValueError()
            return result
        except (httpx.HTTPError, ValueError):
            raise PipelineError('pyrus_request_failed', 'Запрос Pyrus не выполнен; результат записи при сетевом сбое может быть неизвестен', 502) from None

    def get_forms(self):
        return self.request('GET', 'forms')

    def get_form(self, form_id):
        result = self.request('GET', f'forms/{int(form_id)}')
        return result.get('form', result)

    def get_register(self, form_id, **params):
        return self.request('GET', f'forms/{int(form_id)}/register', params=params)

    def get_task(self):
        result = self.request('GET', f'tasks/{self.config.task_id}')
        task = result.get('task')
        if not isinstance(task, dict) or task.get('id') != self.config.task_id or not isinstance(task.get('fields'), list):
            raise PipelineError('pyrus_invalid_response', 'В ответе отсутствует ожидаемая задача', 502)
        return task

    def download(self, file_id):
        if not self.token:
            self.authenticate()
        # Build the URL from configuration, never fetch arbitrary URLs from task fields.
        url = self.api_url + f'/files/download/{int(file_id)}'
        allowed_origins = {self._origin(self.api_url)}
        if self.files_url:
            allowed_origins.add(self._origin(self.files_url))
        for attempt in range(5):
            try:
                with self.http.stream('GET', url, headers={'Authorization': 'Bearer ' + self.token}) as response:
                    if response.status_code == 401 and attempt == 0 and self.config.login and self.config.security_key:
                        self.authenticate()
                        url = self.api_url + f'/files/download/{int(file_id)}'
                        allowed_origins = {self._origin(self.api_url)}
                        if self.files_url:
                            allowed_origins.add(self._origin(self.files_url))
                        continue
                    if response.is_redirect:
                        location = response.headers.get('location')
                        destination = str(response.url.join(location)) if location else ''
                        if self._origin(destination) not in allowed_origins:
                            raise PipelineError('pyrus_download_redirect', 'Файловый сервер не совпадает с адресами авторизации Pyrus', 502)
                        url = destination
                        continue
                    response.raise_for_status()
                    chunks, size = [], 0
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        if size > self.config.max_file_bytes:
                            raise PipelineError('file_too_large', 'Превышен размер вложения', 413)
                        chunks.append(chunk)
                    return b''.join(chunks)
            except httpx.HTTPError:
                raise PipelineError('pyrus_download_failed', 'Не удалось скачать вложение Pyrus', 502) from None
        raise PipelineError('pyrus_download_failed', 'Слишком много перенаправлений файлового сервиса', 502)

    @staticmethod
    def _origin(url):
        parts = urlsplit(url)
        return parts.scheme, parts.hostname, parts.port

    def update_fields(self, body):
        return self.request('POST', f'tasks/{self.config.task_id}/comments', json=body)
