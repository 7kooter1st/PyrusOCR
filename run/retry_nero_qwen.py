"""Retry failed Qwen-VL pages only; archive failures and preserve successful OCR."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from run.benchmark_nero_pts import read, write, reports
OUT=ROOT/'benchmark_output/nero_pts'


def select_failed(base,sources):
    result=[]
    for source in sources:
        if source.get('duplicate_of'):continue
        state=base/source['id']/'ocr.json'
        if not state.exists() or read(state).get('status')!='ok':result.append(source)
    return result


def publish_success(old,new,backup):
    state=read(new/'ocr.json')
    if state.get('status')!='ok':return False
    raw=new/'raw.txt'
    if not raw.is_file() or not raw.read_text(encoding='utf-8').strip():return False
    if (old/'ocr.json').exists() and read(old/'ocr.json').get('status')=='ok':return False
    backup.mkdir(parents=True,exist_ok=True)
    for name in ['ocr.json','raw.txt','api_result.json']:
        path=old/name
        if path.exists():
            shutil.copy2(path,backup/name)
    old.mkdir(parents=True,exist_ok=True)
    shutil.copy2(raw,old/'raw.txt')
    # A previous extraction must not be reused for new OCR text.
    if (old/'api_result.json').exists():(old/'api_result.json').unlink()
    state.update(retry=True,retry_output=str(new),previous_error_archive=str(backup))
    write(old/'ocr.json',state)
    return True


def main(args):
    sources=read(OUT/'protocol.json')['sources'];failed=select_failed(OUT/'qwen',sources)
    status=OUT/'qwen-retry-status.json'
    if not failed:
        write(status,{'status':'complete','retried':0,'message':'No failed unique images'});return
    lock=OUT/'qwen-retry.lock'
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,str(os.getpid()).encode());os.close(fd)
    try:
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        attempt=OUT/'qwen-retries'/stamp;attempt.mkdir(parents=True)
        shutil.copy2(ROOT/'autodococr/batch_worker.py',attempt/'batch_worker.py')
        cfg={'kind':'qwen','model_path':str(ROOT/'models/Qwen3-VL-8B-Instruct'),
             'qwen_8bit':True,'qwen_max_pixels':args.max_pixels,
             'jobs':[{'image':str(OUT/'input'/f'{s["id"]}.png'),'target':str(attempt/s['id'])} for s in failed]}
        write(attempt/'worker_config.json',cfg)
        write(attempt/'protocol.json',{'images':[s['id'] for s in failed],
            'input_sha256':{s['id']:hashlib.sha256((OUT/'input'/f'{s["id"]}.png').read_bytes()).hexdigest() for s in failed},
            'qwen_max_pixels':args.max_pixels,'quantization':'int8','max_new_tokens':4096,
            'prompt_unchanged':True,'original_images_unchanged':True})
        write(status,{'status':'running','attempt':str(attempt),'images':[s['id'] for s in failed],'qwen_max_pixels':args.max_pixels})
        env=dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8',HF_HOME=str(ROOT/'.cache/huggingface'),
                 HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',PYTHONPATH=str(ROOT),TEMP=str(ROOT/'.tmp'),TMP=str(ROOT/'.tmp'))
        with (attempt/'worker.log').open('w',encoding='utf-8') as log:
            try:
                worker=subprocess.run([str(ROOT/'qwen_env/Scripts/python.exe'),str(attempt/'batch_worker.py'),str(attempt/'worker_config.json')],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=10800)
                return_code=worker.returncode
            except subprocess.TimeoutExpired:return_code=-1
        promoted=[];still_failed=[]
        for source in failed:
            folder=attempt/source['id']
            if (folder/'ocr.json').exists() and publish_success(OUT/'qwen'/source['id'],folder,attempt/'previous'/source['id']):promoted.append(source['id'])
            else:still_failed.append(source['id'])
        reports(sources,Path(args.nero_root))
        write(status,{'status':'complete' if not still_failed else 'complete_with_errors','attempt':str(attempt),
            'retried':len(failed),'recovered':promoted,'still_failed':still_failed,'worker_return_code':return_code,
            'qwen_max_pixels':args.max_pixels,'successful_original_results_preserved':True})
    finally:lock.unlink(missing_ok=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--nero-root',required=True)
    parser.add_argument('--max-pixels',type=int,default=2097152)
    try:main(parser.parse_args())
    except BaseException:
        write(OUT/'qwen-retry-status.json',{'status':'failed','error':traceback.format_exc()});raise
