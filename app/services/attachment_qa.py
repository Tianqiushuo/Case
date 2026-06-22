"""MinerU 解析 + 与 content_baseline 四段相似度 QA。"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request
import zipfile
from difflib import SequenceMatcher
from pathlib import Path

import requests

from app.services.mineru_section_mapping import FIELD_LABELS, parse_sections_from_chunk

TEXT_FIELDS = ("project_scene", "requirements", "solution", "pain_points")
DEFAULT_THRESHOLD = 0.9
FIELD_FLOOR = 0.7


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _normalize_sim_text(text: str) -> str:
    t = (text or "").strip().lower()
    t = re.sub(r"[\s\*#_\-—]+", "", t)
    t = re.sub(r"[，,。．；;：:！？!?\"'（）()【】\[\]]+", "", t)
    return t


def field_similarity(left: str, right: str) -> float:
    a = _normalize_sim_text(left)
    b = _normalize_sim_text(right)
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def compare_to_baseline(
    parsed: dict[str, str],
    baseline: dict,
    *,
    threshold: float = DEFAULT_THRESHOLD,
    field_floor: float = FIELD_FLOOR,
) -> tuple[float, bool, dict[str, float]]:
    scores: dict[str, float] = {}
    weighted = 0.0
    total_w = 0.0
    for field in TEXT_FIELDS:
        base = (baseline.get(field) or "").strip()
        cand = (parsed.get(field) or "").strip()
        if not base and not cand:
            scores[field] = 1.0
            continue
        if not base:
            scores[field] = 1.0 if not cand else 0.5
        else:
            scores[field] = field_similarity(base, cand)
        w = max(len(base), 40)
        weighted += scores[field] * w
        total_w += w
    overall = weighted / total_w if total_w else 1.0
    passed = overall >= threshold and all(
        scores.get(f, 1.0) >= field_floor or not (baseline.get(f) or "").strip()
        for f in TEXT_FIELDS
    )
    return round(overall, 4), passed, scores


def upload_file_to_mineru(file_path: Path, case_key: str, customer_name: str) -> str | None:
    token = os.environ.get("MINERU_API_TOKEN", "").strip()
    base = os.environ.get("MINERU_API_BASE", "https://mineru.net/api/v4").rstrip("/")
    if not token:
        return None

    stem = re.sub(r"[^\w\-]+", "_", f"{case_key}_{customer_name}")[:80]
    upload_name = f"{stem}{file_path.suffix.lower()}"
    payload = {
        "files": [{"name": upload_name, "data_id": stem}],
        "model_version": "pipeline",
        "enable_formula": True,
        "enable_table": True,
        "language": "ch",
    }
    resp = requests.post(f"{base}/file-urls/batch", headers=_headers(token), json=payload, timeout=120)
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != 0:
        raise RuntimeError(data)
    batch_id = data["data"]["batch_id"]
    upload_url = data["data"]["file_urls"][0]
    put = requests.put(upload_url, data=file_path.read_bytes(), timeout=600)
    if put.status_code != 200:
        return None

    deadline = time.time() + 1800
    item = None
    while time.time() < deadline:
        poll = requests.get(
            f"{base}/extract-results/batch/{batch_id}",
            headers=_headers(token),
            timeout=120,
        ).json()
        results = poll.get("data", {}).get("extract_result") or []
        if results and all(r.get("state") in ("done", "failed") for r in results):
            item = results[0]
            break
        time.sleep(10)
    if not item or item.get("state") != "done":
        return None

    out_dir = file_path.parent / "mineru_qa"
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / "result.zip"
    urllib.request.urlretrieve(item["full_zip_url"], zip_path)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(out_dir)

    texts: list[str] = []
    for f in out_dir.iterdir():
        if "content_list" in f.name and f.suffix == ".json" and "v2" not in f.name:
            raw = json.loads(f.read_text(encoding="utf-8"))
            for block in raw:
                if isinstance(block, dict) and block.get("text"):
                    texts.append(str(block["text"]))
    if texts:
        return "\n".join(texts)
    full_md = out_dir / "full.md"
    if full_md.is_file():
        return full_md.read_text(encoding="utf-8")
    return None


def qa_native_attachment(
    file_path: Path,
    case_key: str,
    customer_name: str,
    baseline: dict,
    *,
    threshold: float = DEFAULT_THRESHOLD,
) -> dict:
    chunk = upload_file_to_mineru(file_path, case_key, customer_name)
    if not chunk:
        return {
            "ok": False,
            "error": "mineru_upload_failed",
            "overall": 0.0,
            "passed": False,
            "field_scores": {},
            "parsed_lengths": {},
        }
    sections, method, hits = parse_sections_from_chunk(chunk)
    overall, passed, field_scores = compare_to_baseline(sections, baseline, threshold=threshold)
    return {
        "ok": True,
        "parse_method": method,
        "mapping_hits": hits[:15],
        "overall": overall,
        "passed": passed,
        "field_scores": field_scores,
        "parsed_lengths": {FIELD_LABELS[k]: len(v) for k, v in sections.items() if v},
        "parsed": sections,
    }
