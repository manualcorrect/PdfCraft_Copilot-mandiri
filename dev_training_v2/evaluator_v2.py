"""
Evaluator V2 (Staging)
Benchmarks DescriptionModelEngineV2 against ground_truth_corpus_v2.json
using flattened single-line inputs, checks width & cross-column consistency,
runs expanded regression tests (including remark_mode), and executes a live
PDF round-trip positioning test via PdfCraftClient + pdfplumber.
"""

import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
import pdfplumber

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from dev_training_v2.description_model_v2 import DescriptionModelEngineV2
from pdfcraft_client import PdfCraftClient
from src.financial_audit_validator import run_financial_zero_offset_regression

MODULE_DIR = Path(__file__).resolve().parent
LOGS_DIR = MODULE_DIR / "logs"


class EvaluatorV2:
    """Comprehensive staging evaluator for V2 rules and PDF positioning."""

    def __init__(self, corpus_path: Optional[Path] = None):
        self.corpus_path = corpus_path or (MODULE_DIR / "ground_truth_corpus_v2.json")
        self.history_file = LOGS_DIR / "training_history_v2.jsonl"
        self.report_file = LOGS_DIR / "LATEST_TRAINING_REPORT_V2.md"

    def run_corpus_benchmark(self) -> Dict[str, Any]:
        if not self.corpus_path.exists():
            raise FileNotFoundError(f"Corpus V2 not found: {self.corpus_path}")

        with open(self.corpus_path, "r", encoding="utf-8") as f:
            corpus: List[Dict[str, Any]] = json.load(f)

        total = len(corpus)
        cat_matches = 0
        line_count_matches = 0
        exact_lines_matches = 0
        height_safe = 0
        width_safe = 0
        consistency_pass = 0
        breakdown: Dict[str, Dict[str, int]] = {}
        mismatches_sample: List[Dict[str, Any]] = []
        consistency_warnings: List[Dict[str, Any]] = []

        for item in corpus:
            gt_cat = item["category"]
            gt_lines = item["lines"]
            gt_lc = item["line_count"]
            flat_input = " ".join(gt_lines)

            pred = DescriptionModelEngineV2.format(flat_input, remark_mode="keep")

            cm = pred["category"] == gt_cat
            lcm = pred["line_count"] == gt_lc
            elm = pred["lines"] == gt_lines

            if cm:
                cat_matches += 1
            if lcm:
                line_count_matches += 1
            if elm:
                exact_lines_matches += 1
            else:
                if len(mismatches_sample) < 25:
                    mismatches_sample.append({
                        "file": item["source_file"],
                        "gt_cat": gt_cat,
                        "pred_cat": pred["category"],
                        "gt_lines": gt_lines,
                        "pred_lines": pred["lines"],
                    })

            if pred["is_height_safe"]:
                height_safe += 1
            if pred["is_width_safe"]:
                width_safe += 1

            cons = DescriptionModelEngineV2.validate_transaction_consistency(
                item["full_text"], item.get("tipe", ""), item.get("nominal", "")
            )
            if cons["valid"]:
                consistency_pass += 1
            else:
                if len(consistency_warnings) < 15:
                    consistency_warnings.append({
                        "file": item["source_file"],
                        "lines": gt_lines,
                        "tipe": item.get("tipe"),
                        "nominal": item.get("nominal"),
                        "warnings": cons["warnings"],
                    })

            if gt_cat not in breakdown:
                breakdown[gt_cat] = {
                    "total": 0,
                    "cat_matched": 0,
                    "line_count_matched": 0,
                    "exact_lines_matched": 0,
                }
            breakdown[gt_cat]["total"] += 1
            if cm:
                breakdown[gt_cat]["cat_matched"] += 1
            if lcm:
                breakdown[gt_cat]["line_count_matched"] += 1
            if elm:
                breakdown[gt_cat]["exact_lines_matched"] += 1

        edge_results = self.run_regression_cases()
        pdf_roundtrip = self.run_pdf_roundtrip_test()
        financial_regression = run_financial_zero_offset_regression()

        summary = {
            "timestamp": datetime.now().isoformat(),
            "total_unique_samples": total,
            "category_accuracy_pct": round(cat_matches / total * 100, 2) if total else 0.0,
            "line_count_accuracy_pct": round(line_count_matches / total * 100, 2) if total else 0.0,
            "exact_lines_accuracy_pct": round(exact_lines_matches / total * 100, 2) if total else 0.0,
            "height_safety_pct": round(height_safe / total * 100, 2) if total else 0.0,
            "width_safety_pct": round(width_safe / total * 100, 2) if total else 0.0,
            "consistency_pass_pct": round(consistency_pass / total * 100, 2) if total else 0.0,
            "category_matches": cat_matches,
            "line_count_matches": line_count_matches,
            "exact_lines_matches": exact_lines_matches,
            "breakdown": breakdown,
            "edge_cases": edge_results,
            "pdf_roundtrip": pdf_roundtrip,
            "financial_regression": financial_regression,
            "mismatches_sample": mismatches_sample,
            "consistency_warnings": consistency_warnings,
        }

        self._save_logs(summary)
        return summary

    def run_regression_cases(self) -> List[Dict[str, Any]]:
        cases = [
            # Original 9 regression tests + V2 real reference & remark_mode tests
            {
                "id": "TC-01-PAYROLL-BIC",
                "input": "Transfer BI Fast Dari BCA PT BENDI NASHA NIAGA INDUSTRI 5411078192 (CENAIDJA)",
                "remark_mode": "omit",
                "expected_cat": "PAYROLL_CORPORATE",
                "expected_lines": [
                    "Transfer BI Fast",
                    "Dari BCA",
                    "PT BENDI NASHA NIAGA INDUSTRI 5411078192",
                    "(CENAIDJA)",  # BIC preserved even when remark_mode='omit'
                ],
            },
            {
                "id": "TC-02-BIFAST-SEABANK",
                "input": "Transfer BI Fast Dari SEABANK INDONESIA LILIS JUNIARSIH 901369433222",
                "remark_mode": "omit",
                "expected_cat": "BI_FAST",
                "expected_lines": [
                    "Transfer BI Fast",
                    "Dari SEABANK INDONESIA",
                    "LILIS JUNIARSIH 901369433222",
                ],
            },
            {
                "id": "TC-03-BIFAST-REMARK-OMIT",
                "input": "Transfer BI Fast Ke BRI WAWAN SETIAWAN 802001015314531 Sisanya Nyusul Cash yah",
                "remark_mode": "omit",
                "expected_cat": "BI_FAST",
                "expected_lines": [
                    "Transfer BI Fast",
                    "Ke BRI",
                    "WAWAN SETIAWAN 802001015314531",
                ],
            },
            {
                "id": "TC-04-BIFAST-REMARK-DASH",
                "input": "Transfer BI Fast Ke BRI WAWAN SETIAWAN 802001015314531 Sisanya Nyusul Cash yah",
                "remark_mode": "dash",
                "expected_cat": "BI_FAST",
                "expected_lines": [
                    "Transfer BI Fast",
                    "Ke BRI",
                    "WAWAN SETIAWAN 802001015314531",
                    "-",
                ],
            },
            {
                "id": "TC-05-BIFAST-NO-BANK",
                "input": "Transfer BI Fast Dari ROHMATULLAH 6283898934808 DANA20250113DANAIDJ1010O9970388125ROHMAT",
                "remark_mode": "keep",
                "expected_cat": "BI_FAST",
                "expected_lines": [
                    "Transfer BI Fast",
                    "Dari",
                    "ROHMATULLAH 6283898934808",
                    "DANA20250113DANAIDJ1010O9970388125ROHMAT",
                ],
            },
            {
                "id": "TC-06-ANTAR-MANDIRI-4L",
                "input": "Transfer antar Mandiri DARI KOPERASI KONSUMEN KARYAWAN DTL - Kopkar Adis Transfer Fee",
                "remark_mode": "keep",
                "expected_cat": "MANDIRI_INHOUSE",
                "expected_lines": [
                    "Transfer antar Mandiri",
                    "DARI KOPERASI KONSUMEN KARYAWAN",
                    "DTL - Kopkar Adis",
                    "Transfer Fee",
                ],
            },
            {
                "id": "TC-07-TRANSFER-QR-MANDIRI",
                "input": "Transfer QR ke BANK MANDIRI ARDIANA ZOVA No. Ref. 504155432740",
                "remark_mode": "keep",
                "expected_cat": "MANDIRI_INHOUSE",
                "expected_lines": [
                    "Transfer QR ke BANK MANDIRI",
                    "ARDIANA ZOVA",
                    "No. Ref. 504155432740",
                ],
            },
            {
                "id": "TC-08-BILLER-FEE-MULTIWORD",
                "input": "Biaya transaksi bank Pembayaran XL/AXIS Prepaid 083187677534",
                "remark_mode": "keep",
                "expected_cat": "BANK_FEES_ADMIN",
                "expected_lines": [
                    "Biaya transaksi bank",
                    "Pembayaran XL/AXIS Prepaid",
                    "083187677534",
                ],
            },
            {
                "id": "TC-09-BILLER-XENDIT",
                "input": "Pembayaran Xendit 88608 8860822460006394951",
                "remark_mode": "keep",
                "expected_cat": "EWALLET_BILLER",
                "expected_lines": [
                    "Pembayaran Xendit 88608",
                    "8860822460006394951",
                ],
            },
            {
                "id": "TC-10-EDC",
                "input": "Transaksi di EDC HAUS! SERANG CICERI JL. ABDUL FATID 62",
                "remark_mode": "keep",
                "expected_cat": "GENERAL_TRANSFER",
                "expected_lines": [
                    "Transaksi di EDC",
                    "HAUS! SERANG CICERI JL. ABDUL FATID 62",
                ],
            },
            {
                "id": "TC-11-BIFAST-BANK-KEB-HANA",
                "input": "Transfer BI Fast Dari BANK KEB HANA DEBORA DIAN FITRESIA 19164709001 -",
                "remark_mode": "keep",
                "expected_cat": "BI_FAST",
                "expected_lines": [
                    "Transfer BI Fast",
                    "Dari BANK KEB HANA",
                    "DEBORA DIAN FITRESIA 19164709001",
                    "-",
                ],
            },
            {
                "id": "TC-12-MANDIRI-KE-INHOUSE",
                "input": "Transfer ke BANK MANDIRI SAHRONI 1630007663340",
                "remark_mode": "keep",
                "expected_cat": "MANDIRI_INHOUSE",
                "expected_lines": [
                    "Transfer ke BANK MANDIRI",
                    "SAHRONI 1630007663340",
                ],
            },
            {
                "id": "TC-13-QR-MULTIWORD-CHATIME",
                "input": "Pembayaran QR ke CHATIME RUKO SERANG AHM 604613245025",
                "remark_mode": "omit",
                "expected_cat": "QRIS_PAYMENT",
                "expected_lines": [
                    "Pembayaran QR",
                    "ke CHATIME RUKO SERANG AHM",
                    "604613245025",
                ],
            },
        ]

        results = []
        for tc in cases:
            pred = DescriptionModelEngineV2.format(tc["input"], remark_mode=tc["remark_mode"])
            passed = (
                pred["category"] == tc["expected_cat"]
                and pred["lines"] == tc["expected_lines"]
                and pred["is_safe"]
            )
            results.append({
                "id": tc["id"],
                "passed": passed,
                "pred_cat": pred["category"],
                "expected_cat": tc["expected_cat"],
                "pred_lines": pred["lines"],
                "expected_lines": tc["expected_lines"],
                "max_line_width": pred["max_line_width"],
                "is_safe": pred["is_safe"],
            })
        return results

    def run_pdf_roundtrip_test(self) -> Dict[str, Any]:
        """
        Tests 2-step description editing directly on a copy of templates/master_page_1.pdf
        (rows 1..5 covering 1, 2, 3, and 4 lines), then inspects rendered coordinates via pdfplumber.
        """
        master_p1 = REPO_ROOT / "templates" / "master_page_1.pdf"
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        out_pdf = LOGS_DIR / "_roundtrip_probe_p1.pdf"
        shutil.copyfile(master_p1, out_pdf)

        test_inputs = [
            "Biaya administrasi rekening",  # 1 line
            "Pembayaran Xendit 88608 8860822460006394951",  # 2 lines
            "Transfer BI Fast Dari SEABANK INDONESIA LILIS JUNIARSIH 901369433222",  # 3 lines
            "Transfer BI Fast Dari BCA PT BENDI NASHA NIAGA INDUSTRI 5411078192 (CENAIDJA)",  # 4 lines
            "Pembayaran QR ke Kantin Ka Rin 507016923183",  # 3 lines
        ]

        preds = [DescriptionModelEngineV2.format(t, remark_mode="omit") for t in test_inputs]

        # Pass 1: Edit all rows cleanly in descending order (1 edit_text call per paragraph, line_spacing=None)
        with PdfCraftClient() as client:
            doc_id = client.doc_open(str(out_pdf))
            base_y_start = 343.92

            for r_i in range(len(preds) - 1, -1, -1):
                pred = preds[r_i]
                row_y = base_y_start + r_i * 46.00
                paras = client.get_paragraphs(doc_id, page=1)
                row_descs = sorted(
                    [p for p in paras if 120 <= p["rect"][0] <= 365 and abs(p["rect"][1] - row_y) < 22.0],
                    key=lambda p: p["paragraph"],
                    reverse=True,
                )
                if not row_descs:
                    continue

                primary = min(row_descs, key=lambda p: p["paragraph"])
                for p in row_descs:
                    if p["paragraph"] != primary["paragraph"]:
                        client.edit_text(doc_id, page=1, paragraph=p["paragraph"], text="")

                target_top = row_y + pred["target_top_offset"]
                dx = 124.00 - primary["rect"][0]
                dy = primary["rect"][1] - target_top
                c_args: Dict[str, Any] = {
                    "text": pred["formatted_text"],
                    "width": 240.0,
                }
                if abs(dx) >= 0.05:
                    c_args["dx"] = dx
                if abs(dy) >= 0.05:
                    c_args["dy"] = dy
                client.edit_text(doc_id, page=1, paragraph=primary["paragraph"], **c_args)

            client.doc_save(doc_id, path=str(out_pdf), full=True)
            client.doc_close(doc_id)

        # Pass 2 (Self-calibration): Check rendered heights; for any row with ~14pt leading, re-open and apply line_spacing=0.75
        rows_needing_tight_ls = []
        with pdfplumber.open(str(out_pdf)) as pdf:
            words = pdf.pages[0].extract_words()
            for r_i, pred in enumerate(preds):
                if pred["line_count"] <= 1:
                    continue
                row_y = 343.92 + r_i * 46.00
                r_words = [w for w in words if 120 <= w["x0"] <= 365 and (row_y - 22.0) <= w["top"] <= (row_y + 32.0)]
                tops = sorted({round(w["top"], 1) for w in r_words})
                # Group tops within 3pt
                distinct_tops = []
                for t in tops:
                    if not distinct_tops or abs(t - distinct_tops[-1]) >= 3.0:
                        distinct_tops.append(t)
                if len(distinct_tops) >= 2:
                    avg_step = (distinct_tops[-1] - distinct_tops[0]) / (len(distinct_tops) - 1)
                    if avg_step > 11.5:
                        rows_needing_tight_ls.append(r_i)

        if rows_needing_tight_ls:
            # Re-apply cleanly from fresh master copy with per-row calibrated line_spacing
            shutil.copyfile(master_p1, out_pdf)
            with PdfCraftClient() as client:
                doc_id = client.doc_open(str(out_pdf))
                for r_i in range(len(preds) - 1, -1, -1):
                    pred = preds[r_i]
                    row_y = 343.92 + r_i * 46.00
                    paras = client.get_paragraphs(doc_id, page=1)
                    row_descs = sorted(
                        [p for p in paras if 120 <= p["rect"][0] <= 365 and abs(p["rect"][1] - row_y) < 22.0],
                        key=lambda p: p["paragraph"],
                        reverse=True,
                    )
                    if not row_descs:
                        continue
                    primary = min(row_descs, key=lambda p: p["paragraph"])
                    for p in row_descs:
                        if p["paragraph"] != primary["paragraph"]:
                            client.edit_text(doc_id, page=1, paragraph=p["paragraph"], text="")
                    target_top = row_y + pred["target_top_offset"]
                    dx = 124.00 - primary["rect"][0]
                    dy = primary["rect"][1] - target_top
                    c_args = {"text": pred["formatted_text"], "width": 240.0}
                    if r_i in rows_needing_tight_ls:
                        c_args["line_spacing"] = 0.75
                    if abs(dx) >= 0.05:
                        c_args["dx"] = dx
                    if abs(dy) >= 0.05:
                        c_args["dy"] = dy
                    client.edit_text(doc_id, page=1, paragraph=primary["paragraph"], **c_args)
                client.doc_save(doc_id, path=str(out_pdf), full=True)
                client.doc_close(doc_id)

        # Verify actual rendered coordinates with pdfplumber
        row_checks = []
        all_passed = True
        with pdfplumber.open(str(out_pdf)) as pdf:
            words = pdf.pages[0].extract_words()
            for r_i, pred in enumerate(preds):
                row_y = 343.92 + r_i * 46.00
                r_words = [w for w in words if 120 <= w["x0"] <= 365 and abs(w["top"] - row_y) < 22.0]
                lines_map: Dict[float, List[Dict[str, Any]]] = {}
                for w in r_words:
                    matched = False
                    for yk in lines_map:
                        if abs(w["top"] - yk) < 3.0:
                            lines_map[yk].append(w)
                            matched = True
                            break
                    if not matched:
                        lines_map[w["top"]] = [w]

                actual_lines = []
                x0s = []
                x1s = []
                tops = []
                for yk in sorted(lines_map.keys()):
                    sw = sorted(lines_map[yk], key=lambda x: x["x0"])
                    actual_lines.append(" ".join(w["text"] for w in sw))
                    x0s.append(min(w["x0"] for w in sw))
                    x1s.append(max(w["x1"] for w in sw))
                    tops.append(min(w["top"] for w in sw))

                expected_top = row_y + pred["target_top_offset"]
                actual_top = tops[0] if tops else 0.0
                top_err = round(actual_top - expected_top, 2)
                x0_ok = all(abs(x - 124.00) <= 0.6 for x in x0s) if x0s else False
                x1_ok = all(x <= 364.00 for x in x1s) if x1s else False
                lc_ok = len(actual_lines) == pred["line_count"]
                top_ok = abs(top_err) <= 0.6
                row_ok = x0_ok and x1_ok and lc_ok and top_ok
                if not row_ok:
                    all_passed = False

                row_checks.append({
                    "row": r_i + 1,
                    "expected_lc": pred["line_count"],
                    "actual_lc": len(actual_lines),
                    "expected_top": round(expected_top, 2),
                    "actual_top": round(actual_top, 2),
                    "top_err": top_err,
                    "min_x0": round(min(x0s), 2) if x0s else None,
                    "max_x1": round(max(x1s), 2) if x1s else None,
                    "actual_lines": actual_lines,
                    "passed": row_ok,
                })

        return {"all_passed": all_passed, "output_pdf": str(out_pdf), "rows": row_checks}

    def _save_logs(self, summary: Dict[str, Any]) -> None:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        with open(self.history_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(summary, ensure_ascii=False) + "\n")

        edge_pass = sum(1 for e in summary["edge_cases"] if e["passed"])
        fin_list = summary.get("financial_regression", [])
        fin_pass = sum(1 for f in fin_list if f["passed"])
        rt = summary["pdf_roundtrip"]
        lines = [
            "# Laporan Evaluasi Training V2 (Staging - 25 Referensi)",
            f"**Waktu Eksekusi:** `{summary['timestamp']}`  ",
            f"**Dataset Unik (dari 25 Referensi Asli):** `{summary['total_unique_samples']} Sampel`",
            "",
            "## 1. Ringkasan Metrik",
            "| Metrik | Hasil V2 |",
            "| :--- | :---: |",
            f"| Akurasi Klasifikasi Kategori | **{summary['category_accuracy_pct']}%** (`{summary['category_matches']}/{summary['total_unique_samples']}`) |",
            f"| Akurasi Jumlah Baris | **{summary['line_count_accuracy_pct']}%** (`{summary['line_count_matches']}/{summary['total_unique_samples']}`) |",
            f"| Akurasi Susunan Baris Eksak | **{summary['exact_lines_accuracy_pct']}%** (`{summary['exact_lines_matches']}/{summary['total_unique_samples']}`) |",
            f"| Keamanan Tinggi Vertikal | **{summary['height_safety_pct']}%** |",
            f"| Keamanan Lebar Horizontal | **{summary['width_safety_pct']}%** |",
            f"| Konsistensi Lintas Kolom (CR/DB/Nominal) | **{summary['consistency_pass_pct']}%** |",
            f"| Regression Tests | **{edge_pass}/{len(summary['edge_cases'])} PASS** |",
            f"| Uji Integritas Nominal & Zero-Offset | **{fin_pass}/{len(fin_list)} PASS** |",
            f"| Uji Round-Trip PDF Nyata | **{'PASS' if rt['all_passed'] else 'NEEDS CHECK'}** |",
            "",
            "## 2. Performa per Kategori",
            "| Kategori | Sampel | Kategori | Jumlah Baris | Susunan Baris Eksak |",
            "| :--- | :---: | :---: | :---: | :---: |",
        ]
        for cat, d in sorted(summary["breakdown"].items()):
            n = d["total"]
            lines.append(
                f"| `{cat}` | {n} | {d['cat_matched']/n*100:.1f}% | {d['line_count_matched']/n*100:.1f}% | {d['exact_lines_matched']/n*100:.1f}% |"
            )

        lines.append("\n## 3. Hasil Uji Round-Trip PDF Nyata (`master_page_1.pdf`)")
        for r in rt["rows"]:
            lines.append(
                f"- Row {r['row']}: lc={r['actual_lc']}/{r['expected_lc']}, top={r['actual_top']} (exp={r['expected_top']}, err={r['top_err']}), x0={r['min_x0']}, x1={r['max_x1']} -> **{'PASS' if r['passed'] else 'FAIL'}**"
            )

        lines.append("\n## 4. Uji Regresi Wajib Integritas Nominal & Zero-Offset (`Excel = Single Source of Truth`)")
        for fr in fin_list:
            lines.append(f"- **{fr['case_id']}** ({fr['name']}): **{'PASS' if fr['passed'] else 'FAIL'}** — {fr['detail']}")

        with open(self.report_file, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    ev = EvaluatorV2()
    res = ev.run_corpus_benchmark()
    print("=== V2 BENCHMARK SUMMARY ===")
    print(f"Samples: {res['total_unique_samples']}")
    print(f"Category Acc : {res['category_accuracy_pct']}%")
    print(f"LineCount Acc: {res['line_count_accuracy_pct']}%")
    print(f"ExactLine Acc: {res['exact_lines_accuracy_pct']}%")
    print(f"Height Safe  : {res['height_safety_pct']}% | Width Safe: {res['width_safety_pct']}%")
    print(f"Consistency  : {res['consistency_pass_pct']}%")
    print("\nBreakdown:")
    for cat, d in sorted(res["breakdown"].items()):
        n = d["total"]
        print(f"  {cat:20s} (n={n:3d}): Cat={d['cat_matched']/n*100:5.1f}% | LC={d['line_count_matched']/n*100:5.1f}% | Exact={d['exact_lines_matched']/n*100:5.1f}%")
    print("\nRegression Cases:")
    for e in res["edge_cases"]:
        print(f"  {e['id']:28s} -> {'PASS' if e['passed'] else 'FAIL'} (w={e['max_line_width']}pt)")
        if not e["passed"]:
            print(f"     exp: {e['expected_lines']} ({e['expected_cat']})")
            print(f"     got: {e['pred_lines']} ({e['pred_cat']})")
    print("\nFinancial & Zero-Offset Regression:")
    all_fin_ok = True
    for fr in res.get("financial_regression", []):
        if not fr["passed"]:
            all_fin_ok = False
        print(f"  {fr['case_id']:28s} -> {'PASS' if fr['passed'] else 'FAIL'} | {fr['detail']}")
    print("\nPDF Round-Trip Check:")
    for r in res["pdf_roundtrip"]["rows"]:
        print(f"  Row {r['row']}: {'PASS' if r['passed'] else 'FAIL'} | lc={r['actual_lc']}/{r['expected_lc']} | top={r['actual_top']} vs exp {r['expected_top']} (err={r['top_err']}) | x0={r['min_x0']} | x1={r['max_x1']}")
    if not all_fin_ok:
        sys.exit(1)
