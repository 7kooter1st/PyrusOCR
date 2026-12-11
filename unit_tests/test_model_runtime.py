import sys
from contextlib import nullcontext
from types import SimpleNamespace

from autodococr.model_runtime import _load_deepseek, _load_qwen


def test_deepseek_reuses_weights_and_disables_document_streaming(monkeypatch, tmp_path, capsys):
    loads, calls = [], []
    class Model:
        def eval(self): return self
        def to(self, device): return self
        def infer(self, tokenizer, **kwargs):
            calls.append(kwargs)
            print("PRIVATE_STREAM")
            return "text"
    def load(*args, **kwargs):
        loads.append(kwargs)
        return Model()
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(
        AutoModel=SimpleNamespace(from_pretrained=load),
        AutoTokenizer=SimpleNamespace(from_pretrained=lambda *a, **k: object())))
    torch = SimpleNamespace(bfloat16="bf16", float16="fp16", cuda=SimpleNamespace(is_bf16_supported=lambda: True), inference_mode=nullcontext)
    recognize = _load_deepseek(torch, "weights")
    assert recognize(tmp_path / "input.png", tmp_path) == "text"
    assert recognize(tmp_path / "input.png", tmp_path) == "text"
    assert len(loads) == 1 and len(calls) == 2
    assert recognize.structure('STRUCTURE OCR TEXT', tmp_path / 'input.png', tmp_path) == 'text'
    assert len(loads) == 1 and len(calls) == 3
    assert calls[-1]['prompt'] == '<image>\nSTRUCTURE OCR TEXT'
    assert loads[0]["local_files_only"] and loads[0]["_attn_implementation"] == "eager"
    assert loads[0]["torch_dtype"] == "bf16" and loads[0]["low_cpu_mem_usage"]
    assert all(c["eval_mode"] and not c["save_results"] for c in calls)
    assert "PRIVATE_STREAM" not in capsys.readouterr().out


def test_qwen_reuses_weights_and_applies_int8_and_generation_limits(monkeypatch, tmp_path):
    loads, calls, messages = [], [], []
    class Inputs(dict):
        input_ids = [[1, 2]]
        def to(self, device): return self
    class Model:
        device = "cuda:0"
        def eval(self): return self
        def generate(self, **kwargs):
            calls.append(kwargs)
            return [[1, 2, 3, 4]]
    class Processor:
        image_processor = SimpleNamespace(size={})
        def apply_chat_template(self, *args, **kwargs):
            messages.append(args[0])
            return Inputs()
        def batch_decode(self, trimmed, **kwargs):
            assert trimmed == [[3, 4]]
            return ["text"]
    processor = Processor()
    def load(*args, **kwargs):
        loads.append(kwargs)
        return Model()
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(
        AutoProcessor=SimpleNamespace(from_pretrained=lambda *a, **k: processor),
        Qwen3VLForConditionalGeneration=SimpleNamespace(from_pretrained=load),
        BitsAndBytesConfig=lambda **kwargs: kwargs))
    recognize = _load_qwen(SimpleNamespace(inference_mode=nullcontext, float16="fp16", cuda=SimpleNamespace(is_bf16_supported=lambda: False)), "weights", True, 1048576, 123)
    for _ in range(2):
        assert recognize(tmp_path / "input.png", tmp_path) == "text"
    assert len(loads) == 1 and len(calls) == 2
    assert recognize.structure('STRUCTURE OCR TEXT', tmp_path / 'input.png', tmp_path) == 'text'
    assert len(loads) == 1 and len(calls) == 3
    assert messages[-1] == [{'role': 'user', 'content': [
        {'type': 'text', 'text': 'STRUCTURE OCR TEXT'}]}]
    assert loads[0]["device_map"] == {"": 0} and loads[0]["dtype"] == "fp16"
    assert loads[0]["quantization_config"]["load_in_8bit"]
    assert processor.image_processor.size["longest_edge"] == 1048576
    assert all(c["max_new_tokens"] == 123 and not c["do_sample"] for c in calls)
