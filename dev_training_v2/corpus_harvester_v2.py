"""
Corpus Harvester V2 (Staging)
Scans local `references/` relative to repository root, extracts authentic
Bank Mandiri transaction descriptions, spatial coordinates, glyph widths
(TTInterphases-Regular 8.0 pt), and empirical width profiles per category.
"""

import json
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional
import pdfplumber

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dev_training_v2.syntax_rules_v2 import TransactionSyntaxRuleV2

REFERENCES_DIR = REPO_ROOT / "references"
MODULE_DIR = Path(__file__).resolve().parent


def discover_reference_pdfs(ref_dir: Path = REFERENCES_DIR) -> List[Path]:
    """Recursively discovers all reference PDFs under `references/`."""
    if not ref_dir.exists():
        return []
    pdfs: List[Path] = []
    for root, _, files in os.walk(ref_dir):
        for fn in sorted(files):
            if fn.lower().endswith(".pdf"):
                pdfs.append(Path(root) / fn)
    return sorted(pdfs)


def harvest_corpus_and_widths(
    ref_dir: Path = REFERENCES_DIR,
    corpus_out: Path = MODULE_DIR / "ground_truth_corpus_v2.json",
    widths_out: Path = MODULE_DIR / "char_widths.json",
    profile_out: Path = MODULE_DIR / "width_profile_v2.json",
) -> Dict[str, Any]:
    """
    Harvests all transactions from reference PDFs using relative paths.
    Safely skips overwriting existing artifacts if `references/` is absent or empty.
    """
    pdf_files = discover_reference_pdfs(ref_dir)
    if not pdf_files:
        print(f"[HarvesterV2] WARNING: No PDFs found in {ref_dir}. Existing corpus/widths preserved.")
        return {"status": "skipped", "pdf_count": 0}

    corpus: List[Dict[str, Any]] = []
    char_width_samples: Dict[str, List[float]] = defaultdict(list)

    for f_path in pdf_files:
        rel_name = str(f_path.relative_to(ref_dir))
        print(f"[HarvesterV2] Scanning {rel_name}...")
        with pdfplumber.open(str(f_path)) as pdf:
            for page_idx, page in enumerate(pdf.pages):
                # Collect TTInterphases-Regular 8.0pt glyph widths from page 1 of each PDF
                if page_idx == 0:
                    for ch in page.chars:
                        fontname = ch.get("fontname", "")
                        size = ch.get("size", 0)
                        txt = ch.get("text", "")
                        if "TTInterphases-Regular" in fontname and abs(size - 8.0) < 0.1 and txt:
                            w = float(ch.get("width", 0.0))
                            if w > 0:
                                char_width_samples[txt].append(w)

                words = page.extract_words()
                min_y = 320 if page_idx == 0 else 200
                max_y = 780
                table_words = [w for w in words if min_y <= w["top"] <= max_y]

                base_start = 343.92 if page_idx == 0 else 227.92
                max_rows = 10 if page_idx == 0 else 12

                for r_i in range(max_rows):
                    row_y = base_start + r_i * 46.00
                    row_words = [w for w in table_words if abs(w["top"] - row_y) < 22.0]
                    has_row_elem = any(
                        (w["x0"] < 35 and w["text"].isdigit())
                        or (w["x0"] >= 350 and (w["text"].startswith("+") or w["text"].startswith("-")))
                        for w in row_words
                    )
                    if not has_row_elem:
                        continue

                    row_desc_words = [w for w in row_words if 120 <= w["x0"] <= 365]
                    if not row_desc_words:
                        continue

                    nom_words = [w for w in row_words if 350 <= w["x0"] <= 450]
                    nom_str = nom_words[0]["text"] if nom_words else ""
                    tipe = "CR" if nom_str.startswith("+") else ("DB" if nom_str.startswith("-") else "UNKNOWN")

                    lines_map: Dict[float, List[Dict[str, Any]]] = {}
                    for w in row_desc_words:
                        matched = False
                        for y_k in lines_map:
                            if abs(w["top"] - y_k) < 3.0:
                                lines_map[y_k].append(w)
                                matched = True
                                break
                        if not matched:
                            lines_map[w["top"]] = [w]

                    line_strs: List[str] = []
                    line_bboxes: List[Dict[str, Any]] = []
                    for y_k in sorted(lines_map.keys()):
                        sw = sorted(lines_map[y_k], key=lambda x: x["x0"])
                        l_str = " ".join(w["text"] for w in sw)
                        x0 = min(w["x0"] for w in sw)
                        x1 = max(w["x1"] for w in sw)
                        top = min(w["top"] for w in sw)
                        bottom = max(w["bottom"] for w in sw)
                        line_strs.append(l_str)
                        line_bboxes.append({
                            "text": l_str,
                            "x0": round(x0, 2),
                            "x1": round(x1, 2),
                            "width": round(x1 - x0, 2),
                            "top": round(top, 2),
                            "bottom": round(bottom, 2),
                            "rel_y": round(top - row_y, 2),
                        })

                    if not line_strs:
                        continue

                    full_text = "\n".join(line_strs)
                    category = TransactionSyntaxRuleV2.identify_category(full_text).value

                    corpus.append({
                        "source_file": rel_name,
                        "page": page_idx + 1,
                        "row": r_i + 1,
                        "category": category,
                        "line_count": len(line_strs),
                        "full_text": full_text,
                        "lines": line_strs,
                        "line_details": line_bboxes,
                        "tipe": tipe,
                        "nominal": nom_str,
                        "row_base_y": round(row_y, 2),
                    })

    # Deduplicate by (category, full_text) while keeping full stats for width profile
    unique_corpus: List[Dict[str, Any]] = []
    seen = set()
    for item in corpus:
        key = (item["category"], item["full_text"])
        if key not in seen:
            seen.add(key)
            unique_corpus.append(item)

    # Build median/mean glyph width table
    char_widths = {
        ch: round(sum(ws) / len(ws), 4)
        for ch, ws in sorted(char_width_samples.items())
    }
    if " " not in char_widths:
        char_widths[" "] = 2.08

    # Build empirical width profile per category
    profile: Dict[str, Any] = {"total_raw_transactions": len(corpus), "total_unique": len(unique_corpus), "categories": {}}
    by_cat: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for item in corpus:
        by_cat[item["category"]].append(item)

    for cat, items in sorted(by_cat.items()):
        all_w = [d["width"] for it in items for d in it["line_details"]]
        all_x1 = [d["x1"] for it in items for d in it["line_details"]]
        by_line: Dict[str, List[float]] = defaultdict(list)
        for it in items:
            for idx, d in enumerate(it["line_details"], 1):
                by_line[str(idx)].append(d["width"])
        profile["categories"][cat] = {
            "count_raw": len(items),
            "min_width": round(min(all_w), 2),
            "avg_width": round(sum(all_w) / len(all_w), 2),
            "max_width": round(max(all_w), 2),
            "max_x1": round(max(all_x1), 2),
            "by_line": {
                k: {
                    "count": len(ws),
                    "min": round(min(ws), 2),
                    "avg": round(sum(ws) / len(ws), 2),
                    "max": round(max(ws), 2),
                }
                for k, ws in sorted(by_line.items())
            },
        }

    with open(corpus_out, "w", encoding="utf-8") as f:
        json.dump(unique_corpus, f, indent=2, ensure_ascii=False)
    with open(widths_out, "w", encoding="utf-8") as f:
        json.dump(char_widths, f, indent=2, ensure_ascii=False)
    with open(profile_out, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2, ensure_ascii=False)

    print(f"[HarvesterV2] Raw={len(corpus)}, Unique={len(unique_corpus)}, Glyphs={len(char_widths)}")
    return {"status": "ok", "pdf_count": len(pdf_files), "raw": len(corpus), "unique": len(unique_corpus)}


if __name__ == "__main__":
    harvest_corpus_and_widths()
