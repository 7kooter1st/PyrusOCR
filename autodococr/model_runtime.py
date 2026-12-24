"""GPU model factories. Heavy libraries are imported only during API startup."""
import os
from contextlib import redirect_stdout

PROMPT = "Extract all visible text verbatim, preserving labels and table rows. No explanations or inferred values."


def load_runtime(kind, model_path, *, qwen_8bit=False, qwen_max_pixels=None,
                 num_predict=4096):
    if kind not in {"deepseek", "qwen"}:
        raise ValueError("Unsupported resident model")
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("An NVIDIA CUDA GPU is required")
    if kind == "deepseek":
        return _load_deepseek(torch, model_path)
    return _load_qwen(torch, model_path, qwen_8bit, qwen_max_pixels, num_predict)


def _load_deepseek(torch, model_path):
    from transformers import AutoModel, AutoTokenizer
    if not torch.cuda.is_bf16_supported():
        source = os.path.join(model_path, "modeling_deepseekocr2.py")
        with open(source, encoding="utf-8") as model_source:
            if "torch.bfloat16" in model_source.read():
                raise RuntimeError("T4 requires the prepared FP16 DeepSeek snapshot")
    tokenizer = AutoTokenizer.from_pretrained(
        model_path, trust_remote_code=True, local_files_only=True)
    model = AutoModel.from_pretrained(
        model_path, trust_remote_code=True, use_safetensors=True,
        local_files_only=True, _attn_implementation="eager",
        torch_dtype=torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16, low_cpu_mem_usage=True,
    ).eval().to("cuda")

    def infer(prompt, image, output):
        # eval_mode returns text without the upstream token streamer or annotations.
        # Suppress upstream diagnostic prints too; request data must not reach logs.
        with torch.inference_mode(), open(os.devnull, "w") as sink, redirect_stdout(sink):
            return model.infer(
                tokenizer, prompt="<image>\n" + prompt, image_file=str(image),
                output_path=str(output), base_size=1024, image_size=768,
                crop_mode=True, save_results=False, eval_mode=True)
    def recognize(image, output):
        return infer("Free OCR.", image, output)
    # DeepSeek's OCR interface requires the image; reuse it alongside OCR text.
    recognize.structure = infer
    return recognize


def _load_qwen(torch, model_path, qwen_8bit, qwen_max_pixels, num_predict):
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    processor = AutoProcessor.from_pretrained(model_path, local_files_only=True)
    if qwen_max_pixels is not None:
        processor.image_processor.size = {
            "shortest_edge": 65536, "longest_edge": qwen_max_pixels}
    placement = {}
    if qwen_8bit:
        from transformers import BitsAndBytesConfig
        placement["quantization_config"] = BitsAndBytesConfig(
            load_in_8bit=True, llm_int8_skip_modules=["model.visual", "lm_head"])
    # Explicit GPU placement: do not silently offload weights to host RAM.
    model = Qwen3VLForConditionalGeneration.from_pretrained(
        model_path, dtype="auto" if torch.cuda.is_bf16_supported() else torch.float16, device_map={"": 0}, local_files_only=True,
        **placement).eval()

    def generate(content, limit=num_predict):
        messages = [{"role": "user", "content": content}]
        with torch.inference_mode():
            inputs = processor.apply_chat_template(
                messages, tokenize=True, add_generation_prompt=True,
                return_dict=True, return_tensors="pt").to(model.device)
            generated = model.generate(**inputs, max_new_tokens=min(num_predict, limit), do_sample=False)
            trimmed = [out[len(src):] for src, out in zip(inputs.input_ids, generated)]
            return processor.batch_decode(
                trimmed, skip_special_tokens=True, clean_up_tokenization_spaces=False)[0]
    def recognize(image, output):
        return generate([{"type": "image", "image": str(image)},
                         {"type": "text", "text": PROMPT}])
    def query(image, prompt, limit):
        return generate([{"type": "image", "image": str(image)},
                         {"type": "text", "text": prompt}], limit)
    recognize.query = query
    recognize.structure = lambda prompt, image, output: generate([
        {"type": "text", "text": prompt}])
    return recognize
