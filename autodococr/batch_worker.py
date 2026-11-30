"""Persistent native benchmark worker; isolated from the API's no-storage mode."""
import json
import logging
import sys
import time
import traceback
from pathlib import Path

PROMPT = "Perform OCR. Extract ALL visible text verbatim, preserving labels, rows, numbers and punctuation. No explanations or inferred values."

def load_model(cfg):
    kind = cfg["kind"]
    if kind == "paddle":
        from paddleocr import PaddleOCRVL
        pipeline = PaddleOCRVL(pipeline_version="v1.6", device="gpu:0")
        def recognize(image, output):
            for result in pipeline.predict(str(image)):
                result.save_to_markdown(save_path=str(output))
            return "\n".join(p.read_text(encoding="utf-8") for p in sorted(output.rglob("*.md")))
    elif kind == "deepseek":
        import torch
        from transformers import AutoModel, AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(cfg["model_path"], trust_remote_code=True, local_files_only=True)
        model = AutoModel.from_pretrained(cfg["model_path"], trust_remote_code=True,
            use_safetensors=True, local_files_only=True).eval().cuda().to(torch.bfloat16)
        def recognize(image, output):
            with torch.inference_mode():
                value = model.infer(tokenizer, prompt="<image>\n<|grounding|>Convert the document to markdown.",
                    image_file=str(image), output_path=str(output), base_size=1024,
                    image_size=768, crop_mode=True, save_results=True)
            text = "\n".join(p.read_text(encoding="utf-8") for p in sorted(output.rglob("*"))
                             if p.suffix in {".mmd", ".md", ".txt"})
            return text or (value if isinstance(value, str) else "")
    else:
        import torch
        from transformers import Qwen3VLForConditionalGeneration, AutoProcessor
        processor = AutoProcessor.from_pretrained(cfg["model_path"], local_files_only=True)
        if cfg.get("qwen_max_pixels") is not None:
            maximum = int(cfg["qwen_max_pixels"])
            if maximum < 65536:
                raise ValueError("qwen_max_pixels must be at least 65536")
            processor.image_processor.size = {"shortest_edge": 65536, "longest_edge": maximum}
            print("QWEN_IMAGE_MAX_PIXELS", maximum, flush=True)
        placement = {}
        if cfg.get("qwen_8bit"):
            from transformers import BitsAndBytesConfig
            class CastWarningFilter(logging.Filter):
                def filter(self, record):
                    # This expected conversion repeats for every token/layer.
                    return not record.getMessage().startswith("MatMul8bitLt: inputs will be cast")
            logging.getLogger("bitsandbytes.autograd._functions").addFilter(CastWarningFilter())
            placement["quantization_config"] = BitsAndBytesConfig(load_in_8bit=True,
                llm_int8_skip_modules=["model.visual", "lm_head"])
            print("QWEN_QUANTIZATION int8 (vision/lm_head retain source dtype)", flush=True)
        elif torch.cuda.is_available():
            free, _ = torch.cuda.mem_get_info()
            # Leave room for vision activations/KV cache on the 16GB GPU.
            placement["max_memory"] = {0: f"{max(1, int(free / 2**30) - 3)}GiB", "cpu": "20GiB"}
            print("QWEN_MEMORY_BUDGET", placement["max_memory"], flush=True)
        model = Qwen3VLForConditionalGeneration.from_pretrained(cfg["model_path"], dtype="auto",
            device_map="auto", local_files_only=True, **placement).eval()
        def recognize(image, output):
            messages = [{"role": "user", "content": [{"type": "image", "image": str(image)}, {"type": "text", "text": PROMPT}]}]
            inputs = processor.apply_chat_template(messages, tokenize=True, add_generation_prompt=True,
                return_dict=True, return_tensors="pt").to(model.device)
            with torch.inference_mode():
                generated = model.generate(**inputs, max_new_tokens=4096, do_sample=False)
            trimmed = [out[len(src):] for src, out in zip(inputs.input_ids, generated)]
            recognize.last_metadata = {"qwen_max_pixels": cfg.get("qwen_max_pixels"),
                "input_tokens": int(inputs.input_ids.shape[-1]),
                "generated_tokens": len(trimmed[0]),
                "hit_token_limit": len(trimmed[0]) >= 4096}
            return processor.batch_decode(trimmed, skip_special_tokens=True, clean_up_tokenization_spaces=False)[0]
    return recognize

def write(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)

def main():
    cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    start = time.perf_counter()
    recognize = load_model(cfg)
    load_seconds = time.perf_counter() - start
    print("MODEL_READY", cfg["kind"], round(load_seconds, 2), flush=True)
    for job in cfg["jobs"]:
        target = Path(job["target"])
        target.mkdir(parents=True, exist_ok=True)
        if (target / "ocr.json").exists():
            continue
        start = time.perf_counter()
        try:
            text = recognize(Path(job["image"]), target / "artifacts")
            if not isinstance(text, str) or not text.strip():
                raise RuntimeError("Empty OCR output")
            (target / "raw.txt").write_text(text, encoding="utf-8")
            result = {"status": "ok", "seconds": time.perf_counter() - start,
                      "load_seconds": load_seconds, "characters": len(text),
                      "quantization": "int8" if cfg.get("qwen_8bit") else "source",
                      **getattr(recognize, "last_metadata", {})}
        except Exception as exc:
            result = {"status": "error", "seconds": time.perf_counter() - start,
                      "error": str(exc), "traceback": traceback.format_exc()}
        if cfg["kind"] == "qwen":
            import gc
            import torch
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        write(target / "ocr.json", result)
        print("IMAGE_DONE", cfg["kind"], Path(job["image"]).name, result["status"], round(result["seconds"], 2), flush=True)

if __name__ == "__main__":
    main()
