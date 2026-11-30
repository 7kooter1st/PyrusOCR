"""Install the official project-local Windows Ollama runtime and pull its pinned model."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile

ROOT=Path(__file__).resolve().parents[1]
RUNTIME=ROOT/'runtime/ollama'
VERSION='v0.40.16'
URL=f'https://github.com/ollama/ollama/releases/download/{VERSION}/ollama-windows-amd64.zip'
SHA256='50fcf5ad54277f2fa5d173ebfc93bcb017adbc0c9ef2314daabc96ca9e6aa64e'
MODEL='qwen3.8:27b'
API='http://127.0.0.1:11434'
STATE=ROOT/'benchmark_output/ollama-setup'


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(8*1024*1024),b''):h.update(block)
    return h.hexdigest()


def api(path,payload=None,timeout=30):
    data=json.dumps(payload).encode() if payload is not None else None
    req=urllib.request.Request(API+path,data=data,headers={'Content-Type':'application/json'})
    # Ignore system proxies for local document traffic.
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=timeout) as response:
        return json.load(response)


def install():
    marker=RUNTIME/'install.json'
    if marker.exists():
        metadata=json.loads(marker.read_text(encoding='utf-8'))
        if metadata.get('archive_sha256')!=SHA256 or not (RUNTIME/'ollama.exe').exists():
            raise RuntimeError('Existing runtime does not match the pinned install')
        return
    cache=ROOT/'.downloads';cache.mkdir(exist_ok=True)
    archive=cache/f'ollama-{VERSION}-windows-amd64.zip'
    if not archive.exists():
        partial=archive.with_suffix('.zip.part');offset=partial.stat().st_size if partial.exists() else 0
        request=urllib.request.Request(URL,headers={'User-Agent':'AutoDocOCR-local-setup',**({'Range':f'bytes={offset}-'} if offset else {})})
        with urllib.request.urlopen(request,timeout=120) as response:
            append=offset and response.status==206
            if not append:offset=0
            with partial.open('ab' if append else 'wb') as stream:
                total=int(response.headers.get('Content-Length',0))+offset;written=offset;last=0
                while True:
                    block=response.read(4*1024*1024)
                    if not block:break
                    stream.write(block);written+=len(block)
                    if time.monotonic()-last>15:
                        write(STATE/'status.json',{'status':'running','phase':'download_runtime','downloaded_bytes':written,'total_bytes':total});last=time.monotonic()
        partial.replace(archive)
    if digest(archive)!=SHA256:raise RuntimeError('Ollama download SHA256 mismatch; refusing extraction')
    RUNTIME.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        for member in z.infolist():
            target=(RUNTIME/member.filename).resolve()
            if not target.is_relative_to(RUNTIME.resolve()):raise RuntimeError('Unsafe archive member')
        z.extractall(RUNTIME)
    if not (RUNTIME/'ollama.exe').exists():raise RuntimeError('Runtime executable missing after extraction')
    write(marker,{'version':VERSION,'archive_url':URL,'archive_sha256':SHA256,'model':MODEL})


def start_server():
    pid_file=RUNTIME/'server.pid'
    try:
        api('/api/version')
        if not pid_file.exists():raise RuntimeError('Another Ollama server owns port 11434; project server was not started')
        return
    except (urllib.error.URLError,TimeoutError):pass
    env=dict(os.environ,OLLAMA_MODELS=str(ROOT/'models/ollama'),OLLAMA_HOST='127.0.0.1:11434',
             OLLAMA_MAX_LOADED_MODELS='1',OLLAMA_NUM_PARALLEL='1',OLLAMA_NO_CLOUD='1')
    with (RUNTIME/'server.log').open('a',encoding='utf-8') as log:
        process=subprocess.Popen([str(RUNTIME/'ollama.exe'),'serve'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,
                                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    pid_file.write_text(str(process.pid))
    for _ in range(60):
        if process.poll() is not None:raise RuntimeError('Ollama server exited during startup; inspect server.log')
        try:api('/api/version');return
        except (urllib.error.URLError,TimeoutError):time.sleep(1)
    raise RuntimeError('Ollama startup timeout')


def pull():
    existing=api('/api/tags').get('models',[])
    if any(m.get('name')==MODEL for m in existing):return
    request=urllib.request.Request(API+'/api/pull',data=json.dumps({'model':MODEL,'stream':True}).encode(),headers={'Content-Type':'application/json'})
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request,timeout=7200) as response:
        for line in response:
            item=json.loads(line)
            if item.get('error'):raise RuntimeError(item['error'])
            write(STATE/'status.json',{'status':'running','phase':'pull_model','model':MODEL,'progress':item})
    if not any(m.get('name')==MODEL for m in api('/api/tags').get('models',[])):raise RuntimeError('Pulled model is missing from Ollama tags')


def smoke():
    from PIL import Image,ImageDraw,ImageFont
    image=Image.new('RGB',(700,130),'white')
    try:font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',60)
    except OSError:font=ImageFont.load_default()
    ImageDraw.Draw(image).text((20,25),'OCR TEST 12345',fill='black',font=font)
    data=io.BytesIO();image.save(data,format='PNG')
    result=api('/api/chat',{'model':MODEL,'stream':False,'think':False,'keep_alive':0,
        'messages':[{'role':'user','content':'Read the image. Return only the visible text.','images':[base64.b64encode(data.getvalue()).decode('ascii')]}],
        'options':{'temperature':0,'num_ctx':2048,'num_predict':128}},timeout=1800)
    text=result.get('message',{}).get('content','')
    if not result.get('done') or not text.strip():raise RuntimeError('Vision smoke returned no complete text')
    write(STATE/'vision-smoke.json',{'expected':'OCR TEST 12345','actual':text,'contains_digits': '12345' in text,'done_reason':result.get('done_reason')})


def main(args):
    STATE.mkdir(parents=True,exist_ok=True)
    if args.smoke_only:
        smoke()
        write(STATE/'status.json',{'status':'complete','model':MODEL,'vision_smoke':True,'server':api('/api/version')})
        return
    write(STATE/'status.json',{'status':'running','phase':'install_runtime'})
    install();start_server();pull()
    write(STATE/'model.json',api('/api/show',{'model':MODEL}))
    if not args.skip_smoke:
        write(STATE/'status.json',{'status':'running','phase':'vision_smoke','model':MODEL})
        smoke()
    write(STATE/'status.json',{'status':'complete','model':MODEL,'vision_smoke':not args.skip_smoke,'runtime':str(RUNTIME),'models_root':str(ROOT/'models/ollama'),'server':api('/api/version')})


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--skip-smoke',action='store_true')
    mode.add_argument('--smoke-only',action='store_true')
    try:main(parser.parse_args())
    except BaseException:
        import traceback
        write(STATE/'status.json',{'status':'failed','error':traceback.format_exc()});raise
