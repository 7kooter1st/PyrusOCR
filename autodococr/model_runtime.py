"""GPU model factories. Heavy libraries are imported only during API startup."""
PROMPT = "Extract all visible text verbatim, preserving labels and table rows. No explanations or inferred values."


def load_runtime(kind, model_path, *, qwen_8bit=False, qwen_max_pixels=None,
                 num_predict=4096):
    if kind != "qwen":
        raise ValueError("Unsupported resident model")
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("An NVIDIA CUDA GPU is required")
    return _load_qwen(torch, model_path, qwen_8bit, qwen_max_pixels, num_predict)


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
