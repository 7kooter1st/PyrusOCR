"""Sequential local OCR benchmark; concurrent download does not load an Ollama model."""
import argparse
import csv
import hashlib
import html
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
OUT=ROOT/'benchmark_output/nero_pts'


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');temporary.replace(path)


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(8*1024*1024),b''):h.update(block)
    return h.hexdigest()


def reports(sources,nero):
    from autodococr.pipeline import Pipeline
    from autodococr.adapters import OCRResult
    class Recorded:
        def __init__(self,name,text):self.name,self.text=name,text
        def recognize(self,image):return OCRResult(text=self.text)
    entries=[];csv_rows=[];summary={m:{'ok':0,'errors':0,'pending':0,'unique_ok':0} for m in ('deepseek','qwen')}
    for item in sources:
        image_id=item['id'];canonical=item.get('duplicate_of',image_id);texts={};metadata={}
        for model in summary:
            folder=OUT/model/canonical;status=folder/'ocr.json'
            if not status.exists():texts[model]='Ожидает распознавания';summary[model]['pending']+=1;continue
            state=read(status);metadata[model]=state
            if state['status']!='ok':texts[model]='ОШИБКА: '+state.get('error','unknown');summary[model]['errors']+=1;continue
            summary[model]['ok']+=1;summary[model]['unique_ok']+=not item.get('duplicate_of')
            texts[model]=(folder/'raw.txt').read_text(encoding='utf-8')
            if not (folder/'api_result.json').exists():
                try:
                    result=Pipeline([Recorded(model,texts[model])],max_attempts=1).run((OUT/'input'/f'{canonical}.png').read_bytes())
                    write(folder/'api_result.json',result.model_dump(mode='json'))
                except Exception as exc:write(folder/'api_result.json',{'analysis_error':str(exc)})
        trocr='\n'.join(p['text'] for p in read(nero/'runs/pts-v3'/image_id/'predictions.json')['predictions'])
        detail=OUT/'pages'/f'{image_id}.html';detail.parent.mkdir(exist_ok=True)
        columns=['<td><h2>'+model+'</h2>'+('<p>?????? ? ???????????? ?????: '+str(metadata[model]['qwen_max_pixels'])+' ????????; ???????? ???? ????????.</p>' if metadata.get(model,{}).get('qwen_max_pixels') else '')+('<p>????????? ????? 4096 ???????: ????? ????? ???? ???????.</p>' if metadata.get(model,{}).get('hit_token_limit') else '')+'<pre>'+html.escape(texts[model])+'</pre>'+(
            f'<a href="../{model}/{canonical}/api_result.json">Результат штатного извлечения полей</a>' if metadata.get(model,{}).get('status')=='ok' else '')+'</td>' for model in summary]
        columns.append('<td><h2>TrOCR v3 control (готовый прогон)</h2><pre>'+html.escape(trocr)+'</pre></td>')
        detail.write_text('<!doctype html><html lang="ru"><meta charset="utf-8"><title>OCR '+image_id+'</title><style>body{font:16px system-ui;margin:20px}td{vertical-align:top;border:1px solid #ccc;padding:12px;min-width:350px;max-width:600px}pre{white-space:pre-wrap;overflow-wrap:anywhere}img{max-width:100%;max-height:700px}</style><a href="../index.html">Все документы</a><h1>'+html.escape(item['source'])+'</h1><a href="../input/'+canonical+'.png"><img src="../input/'+canonical+'.png"></a><p>DeepSeek и Qwen читают целую страницу; TrOCR — сохранённые автоматические кропы. Это разные пайплайны. Эталона нет, CER/WER и победитель не определяются.</p><table><tr>'+''.join(columns)+'</tr></table></html>',encoding='utf-8')
        entries.append(f'<li><a href="pages/{image_id}.html">{html.escape(item["source"])}</a>'+(' — дубликат '+canonical if item.get('duplicate_of') else '')+'</li>')
        csv_rows.append({'id':image_id,'source':item['source'],'duplicate_of':item.get('duplicate_of',''),**texts,'trocr_v3':trocr})
    with (OUT/'comparison.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=['id','source','duplicate_of','deepseek','qwen','trocr_v3']);writer.writeheader();writer.writerows(csv_rows)
    write(OUT/'summary.json',{'models':summary,'images':len(sources),'unique_images':sum(not s.get('duplicate_of') for s in sources),'reference_available':False,'accuracy_measured':False})
    (OUT/'index.html').write_text('<!doctype html><html lang="ru"><meta charset="utf-8"><title>ПТС: DeepSeek и Qwen</title><body style="font:16px system-ui;margin:24px"><h1>ПТС: DeepSeek-OCR-2 и Qwen3-VL-8B</h1><p>Локальный прогон, без обучения. Qwen работает в INT8, как существующий benchmark проекта. Эталон отсутствует: автоматического рейтинга точности нет.</p><p><a href="status.json">Статус</a> · <a href="summary.json">Сводка</a> · <a href="comparison.csv">CSV</a> · <a href="../ollama-setup/status.json">Установка Ollama/Qwen3.8</a></p><ul>'+''.join(entries)+'</ul></body></html>',encoding='utf-8')


def native(model,sources,env):
    jobs=[{'image':str(OUT/'input'/f'{s["id"]}.png'),'target':str(OUT/model/s['id'])} for s in sources if not s.get('duplicate_of')]
    cfg={'kind':model,'model_path':str(ROOT/'models'/('DeepSeek-OCR-2' if model=='deepseek' else 'Qwen3-VL-8B-Instruct')),'jobs':jobs}
    if model=='qwen':cfg['qwen_8bit']=True
    folder=OUT/model;folder.mkdir(exist_ok=True);write(folder/'worker_config.json',cfg)
    if all((Path(j['target'])/'ocr.json').exists() for j in jobs):return
    with (folder/'worker.log').open('a',encoding='utf-8') as log:
        try:
            result=subprocess.run([str(ROOT/(model+'_env/Scripts/python.exe')),str(ROOT/'autodococr/batch_worker.py'),str(folder/'worker_config.json')],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=7200)
            failure=f'Worker exited {result.returncode}'
        except subprocess.TimeoutExpired:failure='Worker timed out after 7200 seconds'
    for job in jobs:
        target=Path(job['target']);target.mkdir(exist_ok=True)
        if not (target/'ocr.json').exists():write(target/'ocr.json',{'status':'error','error':failure})


def main(args):
    from autodococr.images import ImagePreprocessor
    nero=Path(args.nero_root).resolve();sources=read(nero/'runs/pts-v3/sources.json')
    OUT.mkdir(parents=True,exist_ok=True);(OUT/'input').mkdir(exist_ok=True)
    fingerprint={'sources':sources,'batch_worker_sha256':sha(ROOT/'autodococr/batch_worker.py'),'qwen_quantization':'int8','training':False}
    if (OUT/'protocol.json').exists() and read(OUT/'protocol.json')!=fingerprint:raise RuntimeError('Benchmark inputs or worker changed; refusing mixed results')
    write(OUT/'protocol.json',fingerprint)
    for item in sources:
        source=nero/item['image']
        if sha(source)!=item['sha256']:raise RuntimeError('Nero input image changed')
        if item.get('duplicate_of'):continue
        prepared=ImagePreprocessor().prepare(source.read_bytes())
        (OUT/'input'/f'{item["id"]}.png').write_bytes(prepared.data)
    env=dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8',HF_HOME=str(ROOT/'.cache/huggingface'),HF_HUB_OFFLINE='1',
             TRANSFORMERS_OFFLINE='1',TEMP=str(ROOT/'.tmp'),TMP=str(ROOT/'.tmp'),PYTHONPATH=str(ROOT))
    (ROOT/'.tmp').mkdir(exist_ok=True)
    reports(sources,nero)
    setup_env={k:v for k,v in env.items() if k not in {'HF_HUB_OFFLINE','TRANSFORMERS_OFFLINE'}}
    with (OUT/'ollama-setup.log').open('a',encoding='utf-8') as log:
        setup=subprocess.Popen([sys.executable,str(ROOT/'run/setup_ollama.py'),'--skip-smoke'],cwd=ROOT,env=setup_env,stdout=log,stderr=subprocess.STDOUT)
        for model in ('deepseek','qwen'):
            write(OUT/'status.json',{'status':'running','phase':'ocr','model':model})
            native(model,sources,env);reports(sources,nero)
        write(OUT/'status.json',{'status':'running','phase':'waiting_for_ollama_install'})
        setup_code=setup.wait()
        if setup_code==0:
            write(OUT/'status.json',{'status':'running','phase':'ollama_vision_smoke'})
            try:
                smoke=subprocess.run([sys.executable,str(ROOT/'run/setup_ollama.py'),'--smoke-only'],cwd=ROOT,env=setup_env,stdout=log,stderr=subprocess.STDOUT,timeout=2100)
                setup_code=smoke.returncode
            except subprocess.TimeoutExpired:setup_code=-1
    reports(sources,nero)
    summary=read(OUT/'summary.json')
    write(OUT/'status.json',{'status':'complete' if setup_code==0 else 'completed_with_setup_error',
        'ollama_exit_code':setup_code,'ocr_summary':summary,'reference_available':False,'accuracy_measured':False})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--nero-root',required=True)
    try:main(parser.parse_args())
    except BaseException:
        write(OUT/'status.json',{'status':'failed','error':traceback.format_exc()});raise
