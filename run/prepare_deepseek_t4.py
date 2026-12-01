"""Prepare a separate FP16 DeepSeek snapshot for Tesla T4 (Linux hard links)."""
import hashlib
import os
import shutil
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
source = root / 'models/DeepSeek-OCR-2'
target = root / 'models/DeepSeek-OCR-2-T4'
model_file = source / 'modeling_deepseekocr2.py'
expected = '4166e8f014250143e257f48fb4eaa57a2ef49fa6ad375ecc016bc7d262fc7160'
if not model_file.is_file() or hashlib.sha256(model_file.read_bytes()).hexdigest() != expected:
    sys.exit('Unexpected DeepSeek source revision; download pinned snapshot first. No files changed.')
if target.exists():
    sys.exit('Destination already exists; preserve it and inspect before proceeding: ' + str(target))

def copy_snapshot(src, dst):
    if str(src).endswith('.py'):
        return shutil.copy2(src, dst)
    os.link(src, dst)
    return dst

try:
    shutil.copytree(source, target, copy_function=copy_snapshot,
                    ignore=shutil.ignore_patterns('.cache', '__pycache__'))
    patched = target / model_file.name
    text = patched.read_text(encoding='utf-8')
    if text.count('torch.bfloat16') != 6:
        raise RuntimeError('Unexpected DeepSeek BF16 occurrences')
    patched.write_text(text.replace('torch.bfloat16', 'torch.float16'), encoding='utf-8', newline='\n')
except Exception:
    print('Preparation failed. Inspect and remove only the incomplete destination before retry:', target, file=sys.stderr)
    raise
print('FP16 snapshot ready:', target)
print('Weight files are hard-linked to the original snapshot; do not modify them in place.')
