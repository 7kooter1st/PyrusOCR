"""Run real OCR on every dataset image, model by model, with resumable outputs."""
import argparse
import csv
import html
import json
import os
import re
import subprocess
import time
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent
ORDER = ["paddle", "deepseek", "qwen", "gemma", "qwen38"]
LM_KEYS = {"gemma": ("google/gemma-4-26b-a4b", "gemma4-ocr"), "qwen38": ("qwen/qwen3.8-27b", "qwen38-ocr")}

TRUTH_MAPPING = {
    "status": "electronic_passport_status", "issue_date": "electronic_passport_issue_date",
    "vin": "vin_pin", "purpose": "purpose_name", "brand": "make",
    "commercial_name": "commercial_name", "road_category": "category_convention",
    "tr_category": "category_tr_ts", "engine_number": "engine_number",
    "chassis_number": "chassis_number", "body_number": "body_number", "color": "body_color",
    "manufacture_year": "manufacture_year", "displacement_cm3": "engine_displacement_cm3",
    "ecological_class": "environmental_class", "maximum_mass_kg": "max_permissible_mass_kg",
}

def expected_common_fields(truth):
    """Use only unambiguous annotated fields; never provide truth to recognition."""
    from autodococr.normalization import normalize
    from autodococr.contracts import FieldState
    expected = {}
    for source, target in TRUTH_MAPPING.items():
        if source in truth:
            value, state, _ = normalize(target, str(truth[source]))
            if state in {FieldState.extracted, FieldState.not_present}:
                expected[target] = value
    # Dataset README explicitly defines this as kW followed by RPM in parentheses.
    power = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*\(\d+\)\s*", str(truth.get("power_kw_rpm", "")))
    if power:
        expected["engine_power_kw"] = float(power[1].replace(",", "."))
    if expected.get("make") and expected.get("commercial_name"):
        expected["description"] = expected["make"] + " " + expected["commercial_name"]
    return expected

class RecordedBackend:
    def __init__(self, name, text):
        self.name, self.text = name, text
    def recognize(self, image):
        from autodococr.adapters import OCRResult
        return OCRResult(text=self.text)

def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")

def run_native(model, images, target, env, timeout, qwen_8bit=False):
    cfg = {"kind": model, "jobs": [{"image": str(p), "target": str(target / p.stem)} for p in images]}
    if model == "qwen":
        cfg["qwen_8bit"] = qwen_8bit
    if model != "paddle":
        cfg["model_path"] = str(ROOT / "models" / ("DeepSeek-OCR-2" if model == "deepseek" else "Qwen3-VL-8B-Instruct"))
    cfg_path = target / "worker_config.json"
    dump(cfg_path, cfg)
    python = ROOT / (model + "_env") / "Scripts" / "python.exe"
    with (target / "worker.log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen([str(python), str(ROOT / "autodococr" / "batch_worker.py"), str(cfg_path)],
                                   cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=env)
        last_progress = time.monotonic()
        last_count = -1
        while process.poll() is None:
            count = sum((target / p.stem / "ocr.json").exists() for p in images)
            if count != last_count:
                print(model, f"{count}/{len(images)}", flush=True)
                last_count, last_progress = count, time.monotonic()
            if time.monotonic() - last_progress > timeout:
                process.kill()
                process.wait()
                break
            time.sleep(2)
        return_code = process.wait()
    for image in images:
        result_path = target / image.stem / "ocr.json"
        if not result_path.exists():
            dump(result_path, {"status": "error", "error": "Worker exited or timed out", "returncode": return_code})

def run_lmstudio(model, images, target, env, timeout):
    from lmstudio_ocr import DEFAULT_PROMPT
    lms = Path(os.environ["USERPROFILE"]) / ".lmstudio" / "bin" / "lms.exe"
    key, identifier = LM_KEYS[model]
    with (target / "worker.log").open("w", encoding="utf-8") as log:
        for args in (["daemon", "up"], ["unload", "--all"],
                     ["load", key, "--identifier", identifier, "--context-length", "8192", "--parallel", "1", "--yes"],
                     ["server", "start", "--port", "1234", "--bind", "127.0.0.1"]):
            subprocess.run([str(lms), *args], check=True, timeout=timeout, stdout=log, stderr=log, env=env)
    try:
        for index, image in enumerate(images):
            output = target / image.stem
            output.mkdir(exist_ok=True)
            if (output / "ocr.json").exists():
                continue
            start = time.perf_counter()
            try:
                # Same raw-OCR objective as native models; API mask formed afterwards.
                import httpx
                import base64
                from autodococr.images import ImagePreprocessor
                data = ImagePreprocessor().prepare(image.read_bytes()).data
                with httpx.Client(timeout=timeout, trust_env=False) as client:
                    response = client.post("http://127.0.0.1:1234/v1/chat/completions", json={
                        "model": identifier, "temperature": 0, "max_tokens": 4096,
                        "messages": [{"role": "user", "content": [
                            {"type": "text", "text": DEFAULT_PROMPT},
                            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(data).decode()}}]}]})
                    response.raise_for_status()
                    body = response.json()
                    text = body["choices"][0]["message"]["content"]
                if not isinstance(text, str) or not text.strip():
                    raise ValueError("Empty output")
                (output / "raw.txt").write_text(text, encoding="utf-8")
                result = {"status": "ok", "seconds": time.perf_counter() - start, "characters": len(text),
                          "finish_reason": body["choices"][0].get("finish_reason")}
            except Exception as exc:
                result = {"status": "error", "error": str(exc), "seconds": time.perf_counter() - start}
            dump(output / "ocr.json", result)
            print(model, f"{index + 1}/{len(images)}", result["status"], flush=True)
    finally:
        subprocess.run([str(lms), "unload", "--all"], timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)

def summarize(images, models, output, dataset):
    from autodococr.pipeline import Pipeline
    ground_truth_path = dataset / "ground_truth.json"
    ground_truth = json.loads(ground_truth_path.read_text(encoding="utf-8-sig")) if ground_truth_path.exists() else {}
    truth_by_image = {Path(r["image"]).name: r["fields"] for r in ground_truth.get("records", [])}
    summary = {}
    for model in models:
        rows = []
        for image in images:
            target = output / model / image.stem
            info_path = target / "ocr.json"
            if not info_path.exists():
                continue
            row = {"image": image.name, **json.loads(info_path.read_text(encoding="utf-8"))}
            if row["status"] == "ok":
                text = (target / "raw.txt").read_text(encoding="utf-8")
                compact = " ".join(html.unescape(text).casefold().split())
                truth = truth_by_image.get(image.name, {})
                matches = {key: " ".join(str(value).casefold().split()) in compact for key, value in truth.items() if value not in (None, "")}
                row["truth_values_found"] = sum(matches.values())
                row["truth_values_total"] = len(matches)
                dump(target / "truth_matches.json", matches)
                try:
                    response = Pipeline([RecordedBackend(model, text)]).run(image.read_bytes())
                    dump(target / "api_result.json", response.model_dump(mode="json"))
                    row["pipeline_status"] = response.status
                    row["filled_fields"] = sum(v is not None for v in response.vehicle.model_dump().values())
                    from autodococr.evaluation import compare
                    metrics = compare(expected_common_fields(truth), response.vehicle.model_dump())
                    dump(target / "field_evaluation.json", metrics)
                    row["field_metrics"] = {key: sum(m[key] for m in metrics.values()) for key in
                        ("labelled", "accepted", "correct_accepted", "wrong_accepted", "missed_present", "filled_absent")}
                except Exception as exc:
                    row["pipeline_error"] = str(exc)
            rows.append(row)
        good = [r for r in rows if r["status"] == "ok"]
        field_metrics = {key: sum(r.get("field_metrics", {}).get(key, 0) for r in good) for key in
            ("labelled", "accepted", "correct_accepted", "wrong_accepted", "missed_present", "filled_absent")}
        field_metrics["accepted_precision"] = (field_metrics["correct_accepted"] / field_metrics["accepted"]
            if field_metrics["accepted"] else None)
        summary[model] = {"total": len(images), "completed": len(rows), "ok": len(good), "errors": len(rows) - len(good),
                          "mean_seconds": mean(r["seconds"] for r in good) if good else None,
                          "truth_values_found": sum(r.get("truth_values_found", 0) for r in good),
                          "truth_values_total": sum(r.get("truth_values_total", 0) for r in good),
                          "quantization_modes": sorted({r.get("quantization", "source") for r in good}),
                          "field_metrics": field_metrics, "images": rows}
    dump(output / "summary.json", summary)
    lines = ["# OCR benchmark", "", "Exact truth-value presence in OCR text is a diagnostic, not field extraction accuracy.", "",
             "| Model | OK | Errors | Mean seconds | Truth values found |", "|---|---:|---:|---:|---:|"]
    for model, stats in summary.items():
        seconds = f'{stats["mean_seconds"]:.1f}' if stats["mean_seconds"] is not None else "—"
        lines.append(f'| {model} | {stats["ok"]}/{stats["total"]} | {stats["errors"]} | {seconds} | {stats["truth_values_found"]}/{stats["truth_values_total"]} |')
    for model, stats in summary.items():
        if model == "qwen" and stats["quantization_modes"]:
            lines += ["", "Local Qwen precision modes: " + ", ".join(stats["quantization_modes"]) + "."]
    lines += ["", "## Structured pipeline (unambiguously annotated common fields)", "",
              "| Model | Correct accepted | Wrong accepted | Missed present | Labelled |",
              "|---|---:|---:|---:|---:|"]
    for model, stats in summary.items():
        metrics = stats["field_metrics"]
        lines.append(f'| {model} | {metrics["correct_accepted"]} | {metrics["wrong_accepted"]} | {metrics["missed_present"]} | {metrics["labelled"]} |')
    lines += ["", "Classification failures count as missed fields. Fields without unambiguous truth are excluded.",
              "The statement number is not assumed to be the passport number. Combined engine make/type is not split."]
    (output / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with (output / "summary.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        columns = ["model", "image", "status", "seconds", "characters", "pipeline_status", "filled_fields", "error"]
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for model, stats in summary.items():
            for row in stats["images"]:
                writer.writerow({"model": model, **row})
    return summary

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=ROOT / "ocr_dataset_20")
    parser.add_argument("--output", type=Path, default=ROOT / "benchmark_output" / "ocr_dataset_20")
    parser.add_argument("--models", nargs="+", choices=ORDER, default=ORDER)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--qwen-8bit", action="store_true", help="Use bitsandbytes int8 for local Qwen")
    parser.add_argument("--retry-errors", action="store_true", help="Retry failed images without repeating successful images")
    parser.add_argument("--summarize-only", action="store_true", help="Rebuild report from saved OCR; never invoke models")
    args = parser.parse_args()
    images = sorted(p.resolve() for p in args.dataset.rglob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"})
    if not images:
        raise SystemExit("No images found")
    args.output.mkdir(parents=True, exist_ok=True)
    if args.summarize_only:
        summarize(images, args.models, args.output, args.dataset)
        return
    if args.retry_errors:
        for model in args.models:
            for image in images:
                checkpoint = args.output / model / image.stem / "ocr.json"
                if checkpoint.exists() and json.loads(checkpoint.read_text(encoding="utf-8"))["status"] == "error":
                    checkpoint.unlink()
    scratch = ROOT / ".tmp"
    scratch.mkdir(exist_ok=True)
    modules_cache = ROOT / ".cache" / "transformers_modules"
    modules_cache.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONUTF8="1", PYTHONUNBUFFERED="1", TEMP=str(scratch), TMP=str(scratch),
               TRANSFORMERS_MODULES_CACHE=str(modules_cache), PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True")
    print("Images:", len(images), "Models:", ", ".join(args.models), flush=True)
    for model in args.models:
        target = args.output / model
        target.mkdir(exist_ok=True)
        if all((target / image.stem / "ocr.json").exists() for image in images):
            print("SKIP completed", model, flush=True)
            summarize(images, args.models, args.output, args.dataset)
            continue
        print("START", model, flush=True)
        try:
            if model in {"paddle", "deepseek", "qwen"}:
                run_native(model, images, target, env, args.timeout, args.qwen_8bit)
            else:
                run_lmstudio(model, images, target, env, args.timeout)
        except Exception as exc:
            dump(target / "model_error.json", {"error": str(exc)})
            for image in images:
                if not (target / image.stem / "ocr.json").exists():
                    dump(target / image.stem / "ocr.json", {"status": "error", "error": str(exc)})
        summarize(images, args.models, args.output, args.dataset)
        print("FINISH", model, flush=True)
    print("Report:", args.output / "report.md", flush=True)

if __name__ == "__main__":
    main()
