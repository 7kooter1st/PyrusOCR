"""Isolated native worker. Imported model code runs only in the selected environment."""
import json
import sys
from pathlib import Path

PROMPT = "Extract all visible text verbatim, preserving labels and table rows. No explanations or inferred values."

def main():
    cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    kind = cfg["kind"]
    if kind == "qwen":
        import torch
        from transformers import Qwen3VLForConditionalGeneration, AutoProcessor
        processor = AutoProcessor.from_pretrained(cfg["model_path"], local_files_only=True)
        model = Qwen3VLForConditionalGeneration.from_pretrained(cfg["model_path"],
            dtype="auto", device_map="auto", local_files_only=True).eval()
        def generate(prompt, image=None):
            content = [{"type": "text", "text": prompt}]
            if image:
                content.insert(0, {"type": "image", "image": image})
            messages = [{"role": "user", "content": content}]
            inputs = processor.apply_chat_template(messages, tokenize=True, add_generation_prompt=True,
                return_dict=True, return_tensors="pt").to(model.device)
            with torch.inference_mode():
                generated = model.generate(**inputs, max_new_tokens=4096, do_sample=False)
            trimmed = [out[len(src):] for src, out in zip(inputs.input_ids, generated)]
            return processor.batch_decode(trimmed, skip_special_tokens=True,
                clean_up_tokenization_spaces=False)[0]
        text = generate(PROMPT, cfg['image'])
    elif kind == "paddle":
        from paddleocr import PaddleOCRVL
        pipeline = PaddleOCRVL(pipeline_version="v1.6", device=cfg["device"])
        chunks = []
        for result in pipeline.predict(cfg["image"]):
            result.save_to_markdown(save_path=cfg["output"])
        for file in sorted(Path(cfg["output"]).rglob("*.md")):
            chunks.append(file.read_text(encoding="utf-8"))
        text = "\n".join(chunks)
    else:
        import torch
        from transformers import AutoModel, AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(cfg["model_path"], trust_remote_code=True,
            local_files_only=True)
        model = AutoModel.from_pretrained(cfg["model_path"], trust_remote_code=True,
            use_safetensors=True, local_files_only=True).eval().to(cfg["device"]).to(torch.bfloat16)
        output = model.infer(tokenizer, prompt="<image>\nFree OCR.", image_file=cfg["image"],
            output_path=cfg["output"], base_size=1024, image_size=768, crop_mode=True,
            save_results=True)
        chunks = []
        for file in sorted(Path(cfg["output"]).rglob("*")):
            if file.suffix in {".mmd", ".md", ".txt"}:
                chunks.append(file.read_text(encoding="utf-8"))
        text = "\n".join(chunks) or (output if isinstance(output, str) else "")
        def generate(prompt):
            with torch.inference_mode():
                return model.infer(tokenizer, prompt='<image>\n' + prompt,
                    image_file=cfg['image'], output_path=cfg['output'],
                    base_size=1024, image_size=768, crop_mode=True,
                    save_results=False, eval_mode=True)
    result = {'text': text}
    if cfg.get('structured_extraction') and kind != 'paddle' and text.strip():
        try:
            result['structured_text'] = generate(
                cfg['structuring_prompt_prefix'] + json.dumps(text, ensure_ascii=False))
        except Exception:
            pass  # The API process marks failed structuring and retains original OCR.
    Path(cfg["result"]).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")

if __name__ == "__main__":
    main()
