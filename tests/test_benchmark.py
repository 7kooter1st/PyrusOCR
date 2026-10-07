import json
import sys
from pathlib import Path
from benchmark_dataset import summarize
from autodococr import batch_worker

def test_saved_ocr_report_includes_errors_and_pipeline_result(tmp_path, image_bytes):
    dataset = tmp_path / "dataset"
    dataset.mkdir()
    images = [dataset / "one.jpg", dataset / "two.jpg"]
    for image in images:
        image.write_bytes(image_bytes)
    (dataset / "ground_truth.json").write_text(json.dumps({"records": [
        {"image": "one.jpg", "fields": {"vin": "ABC1234567890"}}]}), encoding="utf-8")
    output = tmp_path / "output"
    good = output / "paddle" / "one"
    bad = output / "paddle" / "two"
    good.mkdir(parents=True)
    bad.mkdir(parents=True)
    (good / "ocr.json").write_text(json.dumps({"status": "ok", "seconds": 5.0}), encoding="utf-8")
    (good / "raw.txt").write_text("Свидетельство о регистрации транспортного средства\nVIN: ABC1234567890", encoding="utf-8")
    (bad / "ocr.json").write_text(json.dumps({"status": "error", "error": "failure"}), encoding="utf-8")
    result = summarize(images, ["paddle"], output, dataset)["paddle"]
    assert result["ok"] == 1 and result["errors"] == 1 and result["mean_seconds"] == 5.0
    assert result["truth_values_found"] == 1
    response = json.loads((good / "api_result.json").read_text(encoding="utf-8"))
    assert response["vehicle"]["vin_pin"] == "ABC1234567890"
    assert (output / "report.md").exists()

def test_worker_resume_skips_finished_image(monkeypatch, tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    (old / "ocr.json").write_text('{"status":"ok"}', encoding="utf-8")
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"kind": "paddle", "jobs": [
        {"image": "one.jpg", "target": str(old)}, {"image": "two.jpg", "target": str(new)}]}), encoding="utf-8")
    calls = []
    def recognize(image, output):
        calls.append(image.name)
        return "recognized"
    monkeypatch.setattr(batch_worker, "load_model", lambda cfg: recognize)
    monkeypatch.setattr(sys, "argv", ["worker", str(config)])
    batch_worker.main()
    assert calls == ["two.jpg"]
    assert json.loads((new / "ocr.json").read_text())["status"] == "ok"
