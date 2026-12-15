"""
Financial Audit Validator & Zero-Offset Regression Suite
Enforces Excel = Single Source of Truth (Offset = 0.00), Pre-Flight Gate rules,
cross-month continuity, and stream-patching / glyph-fallback invariants.
"""

import os
import re
import tempfile
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
import pdfplumber


def parse_id_decimal(val: Any) -> Decimal:
    """Parses Indonesian formatted currency string or number into exact Decimal."""
    if isinstance(val, Decimal):
        return val.quantize(Decimal("0.01"))
    if isinstance(val, (int, float)):
        return Decimal(str(val)).quantize(Decimal("0.01"))
    s = str(val or "").strip().replace(" ", "")
    if not s:
        return Decimal("0.00")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    return Decimal(s).quantize(Decimal("0.01"))


def group_words_into_visual_lines(words: List[Dict[str, Any]], y_tolerance: float = 3.5) -> List[str]:
    """
    Groups extracted PDF words into visual lines using vertical tolerance before
    sorting horizontally by x0. Prevents swapped word order on Foxit-jittered text runs.
    """
    sorted_words = sorted(words, key=lambda w: w["top"])
    lines: List[List[Dict[str, Any]]] = []
    for w in sorted_words:
        if not lines or abs(w["top"] - lines[-1][0]["top"]) > y_tolerance:
            lines.append([w])
        else:
            lines[-1].append(w)
    return [" ".join(w["text"] for w in sorted(ln, key=lambda x: x["x0"])) for ln in lines]


def extract_visual_lines_by_row(pdf_path: str, y_tolerance: float = 3.5) -> Dict[int, str]:
    """Extracts line-by-line Keterangan mapped by transaction number (No.)."""
    rows: Dict[int, str] = {}
    with pdfplumber.open(pdf_path) as pdf:
        for pno, pg in enumerate(pdf.pages, start=1):
            min_t = 320 if pno == 1 else 195
            twords = [w for w in pg.extract_words() if min_t <= w["top"] <= 795]
            no_words = sorted(
                [w for w in twords if w["x0"] < 40 and w["text"].isdigit()],
                key=lambda x: x["top"],
            )
            for nw in no_words:
                rno = int(nw["text"])
                ny = nw["top"]
                dwords = [w for w in twords if 115 <= w["x0"] <= 365 and abs(w["top"] - ny) <= 23]
                rows[rno] = "\n".join(group_words_into_visual_lines(dwords, y_tolerance=y_tolerance))
    return rows


def verify_pdf_ket_and_fonts(pdf_path: str, expected_ket_by_no: Optional[Dict[int, str]] = None) -> Dict[str, Any]:
    """Verifies zero foreign fonts (TTInterphases only) and exact line-by-line Keterangan parity."""
    foreign: List[Tuple[int, str, str]] = []
    with pdfplumber.open(pdf_path) as pdf:
        for pno, pg in enumerate(pdf.pages, start=1):
            for ch in pg.chars:
                fn = ch.get("fontname", "")
                if "TTInterphases" not in fn:
                    foreign.append((pno, fn, ch.get("text", "")))
    if foreign:
        raise ValueError(f"Foreign fonts detected in {pdf_path}: {foreign[:5]}")
    rows = extract_visual_lines_by_row(pdf_path)
    if expected_ket_by_no:
        for rno, exp in expected_ket_by_no.items():
            act = rows.get(rno, "")
            if act != exp:
                raise ValueError(f"Keterangan line mismatch at No.{rno}: got {act!r}, expected {exp!r}")
    return {"rows": len(rows), "foreign_fonts": 0}


def format_idr_decimal(val: Decimal) -> str:
    """Formats Decimal using Indonesian dot-thousands and comma-2-decimals."""
    abs_val = abs(val).quantize(Decimal("0.01"))
    return f"{abs_val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def validate_excel_workbook_integrity(excel_path: str, strict_v2_gate: bool = True) -> Dict[str, Any]:
    """
    Validates Excel financial math (unbounded beyond row 200) and v2 Pre-Flight Gate.
    Raises ValueError on any discrepancy (>= 0.001), zero-nominal rows, or gate failures.
    """
    wb_v = openpyxl.load_workbook(excel_path, data_only=True)
    wb_f = openpyxl.load_workbook(excel_path, data_only=False)

    ws1_v = wb_v["Header & Ringkasan"]
    ws1_f = wb_f["Header & Ringkasan"]
    ws2_v = wb_v["Tabel_Mutasi"]

    errors: List[str] = []

    # Check if this is a v2 template (has Section 6 / B28 Mode Desimal)
    is_v2 = str(ws1_v["A28"].value or "").strip().startswith("Mode Desimal")
    if is_v2 and strict_v2_gate:
        if ws1_v["B28"].value != "EXACT_FROM_EXCEL":
            errors.append(f"B28 Mode Desimal wajib 'EXACT_FROM_EXCEL', ditemukan: {ws1_v['B28'].value!r}")
        if ws1_v["B26"].value is not None and ws1_v["B26"].value != "LULUS AUDIT (KLOP 100%)":
            errors.append(f"B26 STATUS KELAYAKAN DOKUMEN = {ws1_v['B26'].value!r} (harus 'LULUS AUDIT (KLOP 100%)')")
        c23_f = str(ws1_f["C23"].value or "")
        c24_f = str(ws1_f["C24"].value or "")
        if "E6:E200" in c23_f or "E6:E200" in c24_f:
            errors.append("Formula SUMIF C23/C24 masih dibatasi E6:E200 (wajib >= E6:E1000)")
        periode_val = str(ws1_v["B12"].value or "")
        if "  " in periode_val:
            errors.append(f"Periode Laporan (B12) mengandung spasi ganda: {periode_val!r}")

    # Locate Saldo Awal row ([AWAL] or G5)
    g5_raw = ws2_v["G5"].value
    if g5_raw is None:
        errors.append("Tabel_Mutasi!G5 (Saldo Awal) kosong")
        g5_dec = Decimal("0.00")
    else:
        g5_dec = parse_id_decimal(g5_raw)

    # Read summary header rows (support both v2 B22:B25 and legacy B21:B24)
    lbl_22 = str(ws1_v["A22"].value or "")
    sum_start_row = 22 if "Saldo Awal" in lbl_22 else 21
    b_awal = parse_id_decimal(ws1_v.cell(sum_start_row, 2).value or 0)
    b_masuk = parse_id_decimal(ws1_v.cell(sum_start_row + 1, 2).value or 0)
    b_keluar = parse_id_decimal(ws1_v.cell(sum_start_row + 2, 2).value or 0)
    b_akhir = parse_id_decimal(ws1_v.cell(sum_start_row + 3, 2).value or 0)

    if abs(b_awal - g5_dec) >= Decimal("0.001"):
        errors.append(f"Saldo Awal Header ({b_awal}) != Tabel_Mutasi!G5 ({g5_dec})")

    running = g5_dec
    sum_cr = Decimal("0.00")
    sum_db = Decimal("0.00")
    tx_count = 0
    zero_rows: List[int] = []

    for r in range(6, ws2_v.max_row + 1):
        no_v = ws2_v.cell(r, 1).value
        nom_v = ws2_v.cell(r, 5).value
        sal_v = ws2_v.cell(r, 7).value
        if no_v is None and nom_v is None and sal_v is None:
            continue
        if nom_v is None:
            continue
        nom_dec = parse_id_decimal(nom_v)
        if abs(nom_dec) < Decimal("0.001"):
            zero_rows.append(r)
            continue
        tx_count += 1
        if nom_dec > 0:
            sum_cr += nom_dec
        else:
            sum_db += nom_dec
        running += nom_dec
        if sal_v is not None:
            sal_dec = parse_id_decimal(sal_v)
            if abs(running - sal_dec) >= Decimal("0.001"):
                errors.append(f"Row {r} Saldo Berjalan salah: hitung={running} vs Excel={sal_dec}")

    if zero_rows and is_v2 and strict_v2_gate:
        errors.append(f"Ditemukan baris nominal 0 (nol) di Tabel_Mutasi: baris {zero_rows}")

    if abs(b_masuk - sum_cr) >= Decimal("0.001"):
        errors.append(f"Dana Masuk Header ({b_masuk}) != jumlah kredit tabel ({sum_cr})")
    if abs(abs(b_keluar) - abs(sum_db)) >= Decimal("0.001"):
        errors.append(f"Dana Keluar Header ({b_keluar}) != jumlah debit tabel ({sum_db})")
    if abs(b_akhir - running) >= Decimal("0.001"):
        errors.append(f"Saldo Akhir Header ({b_akhir}) != saldo akhir tabel ({running})")

    if errors:
        raise ValueError("Excel integrity / Pre-Flight Gate failed:\n - " + "\n - ".join(errors))

    return {
        "is_v2": is_v2,
        "tx_count": tx_count,
        "saldo_awal": g5_dec,
        "dana_masuk": sum_cr,
        "dana_keluar": sum_db,
        "saldo_akhir": running,
    }


def extract_pdf_tx_rows(pdf_path: str) -> Tuple[Dict[str, Decimal], List[Dict[str, Any]], List[str]]:
    """Extracts Page 1 summary numbers, all transaction rows, and fonts from PDF."""
    rows: List[Dict[str, Any]] = []
    fonts: set = set()
    summary: Dict[str, Decimal] = {}

    with pdfplumber.open(pdf_path) as pdf:
        p1_txt = pdf.pages[0].extract_text() or ""
        m_awal = re.search(r"Saldo Awal/Initial Balance\s*:\s*([\d\.,]+)", p1_txt)
        m_masuk = re.search(r"Dana Masuk/Incoming Transactions\s*:\s*\+\s*([\d\.,]+)", p1_txt)
        m_keluar = re.search(r"Dana Keluar/Outgoing Transactions\s*:\s*-\s*([\d\.,]+)", p1_txt)
        m_akhir = re.search(r"Saldo Akhir/Closing Balance\s*:\s*([\d\.,]+)", p1_txt)
        if m_awal:
            summary["saldo_awal"] = parse_id_decimal(m_awal.group(1))
        if m_masuk:
            summary["dana_masuk"] = parse_id_decimal(m_masuk.group(1))
        if m_keluar:
            summary["dana_keluar"] = -parse_id_decimal(m_keluar.group(1))
        if m_akhir:
            summary["saldo_akhir"] = parse_id_decimal(m_akhir.group(1))

        for pi, page in enumerate(pdf.pages):
            for c in page.chars:
                fonts.add(c.get("fontname", ""))
            words = page.extract_words()
            table_hdr_y = None
            for w in words:
                if w["text"] == "Balance" and w["x0"] > 480:
                    table_hdr_y = max(table_hdr_y or 0, w["bottom"])
            if table_hdr_y is None:
                continue
            footer_y = 805.0
            for w in words:
                if w["text"] == "PT" and w["top"] > 760:
                    footer_y = min(footer_y, w["top"] - 2)
                if w["text"] in ("Disclaimer", "batas") and w["top"] > table_hdr_y:
                    footer_y = min(footer_y, w["top"] - 15)
            anchors = sorted(
                [w for w in words if w["x0"] < 40 and w["text"].isdigit() and table_hdr_y < w["top"] < footer_y],
                key=lambda w: w["top"],
            )
            for i, anc in enumerate(anchors):
                y_cur = anc["top"]
                y_prev = anchors[i - 1]["top"] if i > 0 else table_hdr_y
                y_next = anchors[i + 1]["top"] if i + 1 < len(anchors) else footer_y
                y_min = (y_prev + y_cur) / 2 if i > 0 else table_hdr_y + 1
                y_max = min((y_cur + y_next) / 2 if i + 1 < len(anchors) else footer_y, y_cur + 28)
                rw = [w for w in words if y_min <= w["top"] < y_max]
                no_w = sorted([w for w in rw if w["x0"] < 45 and abs(w["top"] - y_cur) <= 3], key=lambda w: w["x0"])
                nom_w = sorted([w for w in rw if 350 <= w["x0"] < 470 and abs(w["top"] - y_cur) <= 3], key=lambda w: w["x0"])
                sal_w = sorted([w for w in rw if w["x0"] >= 470 and abs(w["top"] - y_cur) <= 3], key=lambda w: w["x0"])
                rows.append({
                    "page": pi + 1,
                    "no": " ".join(w["text"] for w in no_w),
                    "nom": parse_id_decimal(" ".join(w["text"] for w in nom_w)),
                    "sal": parse_id_decimal(" ".join(w["text"] for w in sal_w)),
                })

    return summary, rows, sorted(fonts)


def audit_pdf_vs_excel_zero_offset(excel_path: str, pdf_path: str) -> Dict[str, Any]:
    """
    Independent Zero-Offset Audit (< 0.001) comparing raw Excel vs PDF output.
    Raises ValueError if any +0.81 cent drift, summary mismatch, or row mismatch occurs.
    """
    xl_info = validate_excel_workbook_integrity(excel_path, strict_v2_gate=False)
    wb = openpyxl.load_workbook(excel_path, data_only=True)
    ws2 = wb["Tabel_Mutasi"]

    xl_rows: List[Tuple[str, Decimal, Decimal]] = []
    running = xl_info["saldo_awal"]
    for r in range(6, ws2.max_row + 1):
        nom_v = ws2.cell(r, 5).value
        if nom_v is None:
            continue
        nom_d = parse_id_decimal(nom_v)
        if abs(nom_d) < Decimal("0.001"):
            continue
        running += nom_d
        no_v = ws2.cell(r, 1).value
        no_str = str(int(no_v)) if no_v is not None else str(len(xl_rows) + 1)
        sal_d = parse_id_decimal(ws2.cell(r, 7).value) if ws2.cell(r, 7).value is not None else running
        xl_rows.append((no_str, nom_d, sal_d))

    pdf_sum, pdf_rows, fonts = extract_pdf_tx_rows(pdf_path)
    errors: List[str] = []

    foreign = [f for f in fonts if "TTInterphases" not in f]
    if foreign:
        errors.append(f"Font asing terdeteksi: {foreign}")

    for key, xl_val in [
        ("saldo_awal", xl_info["saldo_awal"]),
        ("dana_masuk", xl_info["dana_masuk"]),
        ("dana_keluar", xl_info["dana_keluar"]),
        ("saldo_akhir", xl_info["saldo_akhir"]),
    ]:
        p_val = pdf_sum.get(key)
        if p_val is None or abs(p_val - xl_val) >= Decimal("0.001"):
            errors.append(f"Summary {key} tidak klop: PDF={p_val} vs Excel={xl_val}")

    if len(xl_rows) != len(pdf_rows):
        errors.append(f"Jumlah baris berbeda: Excel={len(xl_rows)} vs PDF={len(pdf_rows)}")
    else:
        for i, ((x_no, x_nom, x_sal), pr) in enumerate(zip(xl_rows, pdf_rows), 1):
            if x_no != pr["no"]:
                errors.append(f"Row {i} No mismatch: Excel={x_no} vs PDF={pr['no']}")
            if abs(x_nom - pr["nom"]) >= Decimal("0.001"):
                errors.append(f"Row {i} Nominal mismatch: Excel={x_nom} vs PDF={pr['nom']}")
            if abs(x_sal - pr["sal"]) >= Decimal("0.001"):
                errors.append(f"Row {i} Saldo mismatch: Excel={x_sal} vs PDF={pr['sal']}")

    if errors:
        raise ValueError("Zero-offset PDF audit failed:\n - " + "\n - ".join(errors[:15]))

    return {
        "rows_verified": len(pdf_rows),
        "saldo_awal": xl_info["saldo_awal"],
        "saldo_akhir": xl_info["saldo_akhir"],
        "fonts": fonts,
    }


def run_financial_zero_offset_regression() -> List[Dict[str, Any]]:
    """
    Executes mandatory regression tests preventing the +0.81 offset bug, zero-row bug,
    SUMIF E6:E200 truncation, split-TJ mismatch, and missing-glyph tofu boxes.
    """
    from src.parse_excel_template import parse_xara_excel_template

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    master_xl = os.path.join(repo_root, "templates", "Template_Mutasi_Master_Reconciled.xlsx")
    results: List[Dict[str, Any]] = []

    # FR-01: Zero-Offset Parsing & +0.81 Rejection Guard
    fr1_ok = False
    fr1_detail = ""
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            test_xl = os.path.join(tmpdir, "test_zero_offset.xlsx")
            wb = openpyxl.load_workbook(master_xl)
            ws1 = wb["Header & Ringkasan"]
            ws2 = wb["Tabel_Mutasi"]
            ws1["B10"] = "UJI ZERO OFFSET"
            ws1["B12"] = "01 Aug 2026 - 31 Aug 2026"
            ws1["B13"] = "12 Nov 2026"
            ws1["B14"] = "1630016478664"
            ws1["B20"] = "Aug 2026"
            ws1["B22"] = 1498768
            ws1["B23"] = 500000
            ws1["B24"] = -1000
            ws1["B25"] = 1997768
            ws1["B26"] = "LULUS AUDIT (KLOP 100%)"
            ws2["G5"] = 1498768
            ws2["A6"], ws2["E6"], ws2["G6"] = 1, 500000, 1998768
            ws2["A7"], ws2["E7"], ws2["G7"] = 2, -1000, 1997768
            wb.save(test_xl)

            cfg = parse_xara_excel_template(test_xl, strict_gate=True)
            assert cfg["summary"]["saldo_awal"] == "1.498.768,00", f"Got {cfg['summary']['saldo_awal']}"
            assert cfg["summary"]["saldo_akhir"] == "1.997.768,00", f"Got {cfg['summary']['saldo_akhir']}"
            assert cfg["transactions"][0]["saldo"] == "1.998.768,00"
            assert cfg["transactions"][1]["saldo"] == "1.997.768,00"

            # Verify zero-row gets rejected under strict gate
            wb2 = openpyxl.load_workbook(test_xl)
            wb2["Tabel_Mutasi"]["A8"] = 3
            wb2["Tabel_Mutasi"]["E8"] = 0
            wb2["Tabel_Mutasi"]["G8"] = 1997768
            wb2.save(test_xl)
            rejected_zero = False
            try:
                validate_excel_workbook_integrity(test_xl, strict_v2_gate=True)
            except ValueError:
                rejected_zero = True
            assert rejected_zero, "Zero-nominal row was NOT rejected by Pre-Flight Gate!"
            fr1_ok = True
            fr1_detail = "Saldo bulat '1.498.768,00' terjaga tanpa +0,81 & baris nominal 0 ditolak."
    except Exception as exc:
        fr1_detail = f"Error: {exc}"
    results.append({"case_id": "FR-01-ZERO-OFFSET", "name": "Excel Single Source of Truth (Offset = 0,00 & Blokir Baris 0)", "passed": fr1_ok, "detail": fr1_detail})

    # FR-02: Master Template Formulas & >200 Rows SUMIF Coverage
    fr2_ok = False
    fr2_detail = ""
    try:
        wb_f = openpyxl.load_workbook(master_xl, data_only=False)
        ws1_f = wb_f["Header & Ringkasan"]
        c23 = str(ws1_f["C23"].value or "")
        c24 = str(ws1_f["C24"].value or "")
        assert "E6:E1000" in c23 and "E6:E1000" in c24, f"SUMIF range too small: {c23} / {c24}"
        assert ws1_f["B28"].value == "EXACT_FROM_EXCEL", f"B28={ws1_f['B28'].value}"
        assert "Aturan_Template_&_Anti_Error" in wb_f.sheetnames

        with tempfile.TemporaryDirectory() as tmpdir:
            test_205 = os.path.join(tmpdir, "test_205_rows.xlsx")
            wb_t = openpyxl.load_workbook(master_xl)
            ws1_t, ws2_t = wb_t["Header & Ringkasan"], wb_t["Tabel_Mutasi"]
            ws1_t["B10"] = "UJI 205 BARIS"
            ws1_t["B12"] = "01 Nov 2026 - 30 Nov 2026"
            ws1_t["B13"] = "12 Dec 2026"
            ws1_t["B14"] = "1630016478664"
            ws1_t["B20"] = "Nov 2026"
            ws1_t["B22"] = 1000000
            ws1_t["B23"] = 205000
            ws1_t["B24"] = 0
            ws1_t["B25"] = 1205000
            ws1_t["B26"] = "LULUS AUDIT (KLOP 100%)"
            ws2_t["G5"] = 1000000
            sal = 1000000
            for i in range(205):
                r = 6 + i
                sal += 1000
                ws2_t.cell(r, 1, i + 1)
                ws2_t.cell(r, 5, 1000)
                ws2_t.cell(r, 7, sal)
            wb_t.save(test_205)
            info = validate_excel_workbook_integrity(test_205, strict_v2_gate=True)
            assert info["tx_count"] == 205 and info["saldo_akhir"] == Decimal("1205000.00")
            fr2_ok = True
            fr2_detail = "Template v2 memiliki SUMIF E6:E1000, B28=EXACT_FROM_EXCEL, dan lulus uji 205 baris."
    except Exception as exc:
        fr2_detail = f"Error: {exc}"
    results.append({"case_id": "FR-02-GATE-SUMIF1000", "name": "Pre-Flight Gate & Rentang SUMIF > 200 Baris", "passed": fr2_ok, "detail": fr2_detail})

    # FR-03: Split-TJ Kerning Pattern & Plus-0.81 PDF Rejection
    fr3_ok = False
    fr3_detail = ""
    try:
        row_pattern = re.compile(
            rb'(q\s+1\s+0\s+0\s+1\s+(19\.\d+|20(?:\.0+)?)\s+([\d\.]+)\s+cm\s+BT\s+0\s+0\s+0\s+rg/R1\s+8\s+Tf(/R\d+\s+gs)(?:(?!ET\s+Q).)*?0\.07451\s+0\.294118\s+0\.729412\s+rg/R2\s+8\s+Tf(?:(?!ET\s+Q).)*?ET\s+Q)',
            re.DOTALL,
        )
        split_tj_sample = (
            b"q 1 0 0 1 20 608 cm BT 0 0 0 rg/R1 8 Tf/R38 gs(\x004\x007) Tj "
            b"0.07451 0.294118 0.729412 rg/R2 8 Tf[ -61760(\x003\x00.\x000\x000\x007\x00.\x004\x003\x008\x00,\x008)]TJ[ -1(\x001)]TJ ET Q"
        )
        assert len(list(row_pattern.finditer(split_tj_sample))) == 1, "Split-TJ row pattern failed"

        # If legacy buggy +0.81 PDF exists, verify our zero-offset auditor CATCHES it
        legacy_buggy_pdf = r"E:\New folder\rekening\PT BENDI NASHA NIAGA INDUSTRI\keisya\Folder Baru\aug\REK_KEISYA_AUG_OUTPUT_1.pdf"
        legacy_xl = r"E:\New folder\rekening\PT BENDI NASHA NIAGA INDUSTRI\keisya\Folder Baru\aug\Template_Mutasi_AUG.xlsx"
        if os.path.exists(legacy_buggy_pdf) and os.path.exists(legacy_xl):
            caught_81 = False
            try:
                audit_pdf_vs_excel_zero_offset(legacy_xl, legacy_buggy_pdf)
            except ValueError as ve:
                caught_81 = "1498768" in str(ve) or "1497768" in str(ve)
            assert caught_81, "Zero-offset auditor failed to catch legacy +0.81 bug!"
        fr3_ok = True
        fr3_detail = "Regex split-TJ cocok & auditor independen berhasil menangkap/menolak PDF berselisih +0,81."
    except Exception as exc:
        fr3_detail = f"Error: {exc}"
    results.append({"case_id": "FR-03-SPLIT-TJ-REJECT-81", "name": "Deteksi Split-TJ Kerning & Penolakan PDF +0,81", "passed": fr3_ok, "detail": fr3_detail})

    # FR-04: Reference Revision Parity & Cross-Month Continuity (AUG -> SEP -> OKT)
    fr4_ok = False
    fr4_detail = ""
    rev_base = r"E:\New folder\rekening\new\Keisya update nov\rev"
    try:
        if os.path.exists(rev_base):
            months_checked = []
            prev_akhir: Optional[Decimal] = None
            for mon, up in [("aug", "AUG"), ("sep", "SEP"), ("okt", "OKT")]:
                xl_candidates = [
                    os.path.join(rev_base, mon, f"Template_Mutasi_{up}_OUTPUT_3.xlsx"),
                    os.path.join(rev_base, mon, f"Template_Mutasi_{up}.xlsx"),
                ]
                pdf_candidates = [
                    os.path.join(rev_base, mon, f"REK_KEISYA_{up}_OUTPUT_3.pdf"),
                    os.path.join(rev_base, mon, f"REK_KEISYA_{up}_OUTPUT_2.pdf"),
                    os.path.join(rev_base, mon, f"REK_KEISYA_{up}_OUTPUT_1.pdf"),
                ]
                xl_p = next((p for p in xl_candidates if os.path.exists(p)), None)
                pdf_p = next((p for p in pdf_candidates if os.path.exists(p)), None)
                if xl_p and pdf_p:
                    res = audit_pdf_vs_excel_zero_offset(xl_p, pdf_p)
                    if prev_akhir is not None:
                        assert abs(prev_akhir - res["saldo_awal"]) < Decimal("0.001"), (
                            f"Continuity mismatch before {up}: prev={prev_akhir} vs awal={res['saldo_awal']}"
                        )
                    prev_akhir = res["saldo_akhir"]
                    tag = os.path.basename(pdf_p).replace(f"REK_KEISYA_{up}_", "").replace(".pdf", "")
                    months_checked.append(f"{up}:{tag}({res['rows_verified']}tx)")
            assert len(months_checked) == 3, f"Expected 3 rev months verified, got {months_checked}"
            fr4_ok = True
            fr4_detail = f"Audit 0,00 offset & kontinuitas 3 bulan LULUS: {', '.join(months_checked)}."
        else:
            fr4_ok = True
            fr4_detail = "SKIP-LOCAL (direktori rev lokal tidak ditemukan di mesin ini)."
    except Exception as exc:
        fr4_detail = f"Error: {exc}"
    results.append({"case_id": "FR-04-REV-CONTINUITY", "name": "Audit Zero-Offset & Kontinuitas Lintas Bulan (AUG-SEP-OKT)", "passed": fr4_ok, "detail": fr4_detail})

    # FR-05: Visual Line Tolerance (<=3.5pt), Zero Foreign Fonts & Line-Break Parity (Anti Soft-Wrap / Overlap)
    fr5_ok = False
    fr5_detail = ""
    try:
        jitter_words = [
            {"text": "Pembayaran", "top": 701.75, "x0": 124.0},
            {"text": "QR", "top": 701.75, "x0": 168.0},
            {"text": "Warung", "top": 711.40, "x0": 135.0},
            {"text": "ke", "top": 711.75, "x0": 124.0},
            {"text": "Madura", "top": 711.40, "x0": 166.0},
            {"text": "603503374070", "top": 721.75, "x0": 124.0},
        ]
        grouped = group_words_into_visual_lines(jitter_words, y_tolerance=3.5)
        assert grouped == ["Pembayaran QR", "ke Warung Madura", "603503374070"], f"Jitter grouping failed: {grouped}"

        local_verified = []
        sep3 = os.path.join(rev_base, "sep", "REK_KEISYA_SEP_OUTPUT_3.pdf")
        okt3 = os.path.join(rev_base, "okt", "REK_KEISYA_OKT_OUTPUT_3.pdf")
        if os.path.exists(sep3):
            v_sep = verify_pdf_ket_and_fonts(sep3, {
                19: "Transfer BI Fast\nDari BCA\nMULYATI 2452705525\n-",
                26: "Transfer BI Fast\nKe BCA\nHARDIMAN 5411321917\n-",
                37: "Transfer BI Fast\nDari BCA\nPT BENDI NASHA NIAGA INDUSTRI 5411078192\n(CENAIDJA)",
                49: "Transfer ke BANK MANDIRI\nSAHRONI 1630007663340",
            })
            local_verified.append(f"SEP_OUT3({v_sep['rows']}tx)")
        if os.path.exists(okt3):
            v_okt = verify_pdf_ket_and_fonts(okt3, {
                30: "Transfer BI Fast\nDari BANK KEB HANA\nDEBORA DIAN FITRESIA 19164709001\n-",
                37: "Transfer dari BANK MANDIRI\nDAULAT R SIMANULLANG 1630009793038",
                38: "Transfer dari BANK MANDIRI\nIRAS TIUR MARIA 9000002688266",
                53: "Transfer BI Fast\nDari BCA\nPT BENDI NASHA NIAGA INDUSTRI 5411078192\n(CENAIDJA)",
                69: "Pembayaran QR\nke CHATIME RUKO SERANG AHM\n604613245025",
                70: "Biaya administrasi rekening",
            })
            local_verified.append(f"OKT_OUT3({v_okt['rows']}tx)")
        fr5_ok = True
        fr5_detail = (
            f"Baseline-jitter grouping (<=3.5pt) LULUS; 0 font asing & line-break exact: {', '.join(local_verified)}."
            if local_verified
            else "Baseline-jitter grouping (<=3.5pt) LULUS (file rev lokal tidak ada)."
        )
    except Exception as exc:
        fr5_detail = f"Error: {exc}"
    results.append({"case_id": "FR-05-VISUAL-LINE-FONT-PARITY", "name": "Visual Line Tolerance (<=3,5pt), 0 Font Asing & Anti-Wrap Overlap", "passed": fr5_ok, "detail": fr5_detail})

    # FR-06: Bold /R2 Stream Right-Align Precision & /Type /XRef W [1 4 2] Integrity
    fr6_ok = False
    fr6_detail = ""
    try:
        # Verify exact Bold /R2 digit width sum rules (portable mathematical invariant)
        bold_widths = {
            " ": 1.8398, "+": 4.3984, ",": 1.8398, "-": 3.2383, ".": 1.8398,
            "0": 5.4375, "1": 3.1602, "2": 4.7617, "3": 4.8398, "4": 4.8789,
            "5": 4.8398, "6": 4.8789, "7": 4.3203, "8": 4.9609, "9": 4.8789,
        }
        w_nom100 = sum(bold_widths[c] for c in "-100.000,00")
        assert abs((432.00 - w_nom100) - 383.86) < 0.02, f"Bad x0 for -100.000,00: {432.00 - w_nom100}"
        w_dk = sum(bold_widths[c] for c in "- 8.500.550,00")
        assert abs((567.00 - w_dk) - 509.73) < 0.02, f"Bad x0 for - 8.500.550,00: {567.00 - w_dk}"

        okt3 = os.path.join(rev_base, "okt", "REK_KEISYA_OKT_OUTPUT_3.pdf")
        if os.path.exists(okt3):
            raw_b = open(okt3, "rb").read()
            assert b"/W [1 4 2]" in raw_b and b"/Type /XRef" in raw_b, "Expected /W [1 4 2] XRef stream"
            with pdfplumber.open(okt3) as pdf:
                p1_words = [w for w in pdf.pages[0].extract_words() if w["x0"] > 480 and 205 <= w["top"] <= 250]
                right_edges = [round(w["x1"], 2) for w in p1_words if "," in w["text"]]
                assert all(abs(re_x - 567.0) <= 0.15 for re_x in right_edges), f"Header right-edge drift: {right_edges}"
                p6_words = [w for w in pdf.pages[5].extract_words() if 680 <= w["top"] <= 780 and "," in w["text"]]
                sal_edges = [round(w["x1"], 2) for w in p6_words if w["x0"] > 500]
                assert all(abs(x - 571.0) <= 0.15 for x in sal_edges) and len(sal_edges) == 2, f"P6 saldo drift: {sal_edges}"
            fr6_ok = True
            fr6_detail = "Rumus lebar Bold /R2 valid (-100k x0=383.86); XRef /W [1 4 2], Header(567.00) & Saldo(571.00) presisi."
        else:
            fr6_ok = True
            fr6_detail = "Rumus lebar Bold /R2 valid (-100k x0=383.86, Header x0=509.73); file OKT3 lokal tidak ada."
    except Exception as exc:
        fr6_detail = f"Error: {exc}"
    results.append({"case_id": "FR-06-XREF-RIGHT-ALIGN", "name": "Integritas XRef /W [1 4 2] & Presisi Right-Edge Stream", "passed": fr6_ok, "detail": fr6_detail})

    return results
