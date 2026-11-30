import json
from pathlib import Path
from run.retry_nero_qwen import select_failed, publish_success


def test_selection_preserves_success_and_skips_duplicates(tmp_path):
    for name,state in [('one','ok'),('two','error')]:
        (tmp_path/name).mkdir()
        (tmp_path/name/'ocr.json').write_text(json.dumps({'status':state}))
    sources=[{'id':'one'},{'id':'two'},{'id':'three','duplicate_of':'two'}]
    assert [x['id'] for x in select_failed(tmp_path,sources)]==['two']


def test_only_successful_retry_replaces_error_and_archives_it(tmp_path):
    old,new,backup=[tmp_path/x for x in ['old','new','backup']]
    old.mkdir();new.mkdir()
    (old/'ocr.json').write_text('{"status":"error"}')
    (new/'ocr.json').write_text('{"status":"error"}')
    assert publish_success(old,new,backup) is False
    (new/'ocr.json').write_text('{"status":"ok","qwen_max_pixels":2097152}')
    (new/'raw.txt').write_text('Recovered OCR',encoding='utf-8')
    assert publish_success(old,new,backup)
    assert json.loads((backup/'ocr.json').read_text())['status']=='error'
    assert (old/'raw.txt').read_text()=='Recovered OCR'
    assert publish_success(old,new,backup) is False
