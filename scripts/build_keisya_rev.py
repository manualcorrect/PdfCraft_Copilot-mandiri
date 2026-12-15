r"""
Unified Zero-Offset Production Builder for KEISYA AULIA (AUG / SEP / OKT 2026 Revision)
Reads strictly from E:\New folder\rekening\new\Keisya update nov\rev\{mon}\Template_Mutasi_{MON}.xlsx
and edits 0.pdf -> REK_KEISYA_{MON}_OUTPUT_1.pdf with ZERO offset (+0.00).

Enforces GEMINI.md & ATURAN_TEMPLATE_MUTASI.md:
- Pre-Flight Gate: B26 == 'LULUS AUDIT (KLOP 100%)' and B28 == 'EXACT_FROM_EXCEL'.
- Zero-tolerance: All PDF values (Saldo Awal, Dana Masuk, Dana Keluar, Saldo Akhir, Nominal, Saldo)
  match Excel raw values to 2 decimal places (< 0.001).
- Overwrites Saldo Awal and ALL transaction rows (1..N).
- Preserves Keterangan 100% untouched from 0.pdf.
- Uses authentic Mandiri TTInterphases fonts with exact right-edge alignment.
"""

import os
import sys
import re
import io
import zlib
import shutil
import argparse
import openpyxl
import pdfplumber
from fontTools.ttLib import TTFont

WORKSPACE_DIR = r"C:\Users\Wisnu\.gemini\antigravity\scratch\PdfCraft_Copilot"
sys.path.insert(0, os.path.join(WORKSPACE_DIR, "src"))

from pdfcraft_client import PdfCraftClient
from bank_mandiri_spec import (
    COL_NOMINAL_RIGHT_X,
    SUMMARY_RIGHT_X,
    COL_DATE_TIME_X0,
    VALUE_COL1_X0,
    VALUE_COL2_X0,
    VALUE_ACC_X0,
    COLOR_CREDIT_GREEN,
    COLOR_DEBIT_BLACK,
)

REV_BASE = r"E:\New folder\rekening\new\Keisya update nov\rev"


def format_idr(num: float) -> str:
    return f"{abs(num):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def to_utf16_be(s: str) -> bytes:
    return s.encode("utf-16-be")


def to_hex(text: str) -> str:
    return "".join(f"{ord(c):04X}" for c in text)


def parse_id_num(s: str) -> float:
    return float(s.strip().replace(" ", "").replace(".", "").replace(",", "."))


def build_month(mon_dir: str, mon_up: str):
    base_dir = os.path.join(REV_BASE, mon_dir)
    excel_in = os.path.join(base_dir, f"Template_Mutasi_{mon_up}.xlsx")
    pdf_in = os.path.join(base_dir, "0.pdf")
    pdf_out = os.path.join(base_dir, f"REK_KEISYA_{mon_up}_OUTPUT_1.pdf")

    print("=================================================================")
    print(f"BUILD KEISYA {mon_up} 2026 (REV) - ZERO OFFSET FROM EXCEL")
    print("=================================================================")

    # 1. PRE-FLIGHT GATE & READ EXCEL (RAW VALUES, ZERO OFFSET)
    wb = openpyxl.load_workbook(excel_in, data_only=True)
    ws1 = wb["Header & Ringkasan"]
    ws2 = wb["Tabel_Mutasi"]

    status_gate = ws1["B26"].value
    mode_dec = ws1["B28"].value
    assert status_gate == "LULUS AUDIT (KLOP 100%)", f"Pre-flight gate failed: B26={status_gate!r}"
    assert mode_dec == "EXACT_FROM_EXCEL", f"Mode Desimal failed: B28={mode_dec!r}"
    for rr in [22, 23, 24, 25, 28, 29, 30, 31, 32, 33]:
        dv = ws1.cell(rr, 4).value
        assert dv == "SESUAI", f"Row {rr} check failed: D{rr}={dv!r}"

    nama = str(ws1["B10"].value).strip()
    cabang = str(ws1["B11"].value).strip()
    periode = re.sub(r"\s+", " ", str(ws1["B12"].value)).strip()
    dicetak_raw = ws1["B13"].value
    dicetak_str = dicetak_raw.strftime("%d %b %Y") if hasattr(dicetak_raw, "strftime") else str(dicetak_raw).strip()
    no_rek = str(ws1["B14"].value).strip()

    saldo_awal = float(ws1["B22"].value)
    dana_masuk = float(ws1["B23"].value)
    dana_keluar = float(ws1["B24"].value)
    saldo_akhir = float(ws1["B25"].value)

    excel_txs = []
    for r in range(6, ws2.max_row + 1):
        nom = ws2.cell(r, 5).value
        if nom is None:
            continue
        nom_f = float(nom)
        assert abs(nom_f) > 0.001, f"Zero nominal at Excel row {r}"
        no_val = int(ws2.cell(r, 1).value)
        tgl_raw = ws2.cell(r, 2).value
        tgl_str = tgl_raw.strftime("%d %b %Y") if hasattr(tgl_raw, "strftime") else str(tgl_raw).strip()
        jam_str = str(ws2.cell(r, 3).value).strip()
        sal_f = float(ws2.cell(r, 7).value)

        idx = len(excel_txs)
        if idx < 10:
            p_num, r_idx = 1, idx
        else:
            p_num = 2 + (idx - 10) // 12
            r_idx = (idx - 10) % 12

        excel_txs.append({
            "no": no_val,
            "page": p_num,
            "row_idx": r_idx,
            "date": tgl_str,
            "time": jam_str,
            "nom": nom_f,
            "saldo": sal_f,
            "saldo_str": format_idr(sal_f),
        })

    tx_pages_count = max(t["page"] for t in excel_txs)
    print(f"Pre-flight PASS: {len(excel_txs)} txs across {tx_pages_count} tx pages | Awal={format_idr(saldo_awal)} | Akhir={format_idr(saldo_akhir)}")

    # Extract original nominals & font metrics from 0.pdf
    orig_noms = []
    with pdfplumber.open(pdf_in) as pdf0:
        total_pages = len(pdf0.pages)
        res_fonts = pdf0.pages[0].page_obj.attrs["Resources"]["Font"]
        desc_r1 = res_fonts["R1"].resolve()["DescendantFonts"][0].resolve()
        ttf_reg = TTFont(io.BytesIO(desc_r1["FontDescriptor"].resolve()["FontFile2"].resolve().get_data()))
        map_reg = desc_r1["CIDToGIDMap"].resolve().get_data()

        desc_r2 = res_fonts["R2"].resolve()["DescendantFonts"][0].resolve()
        ttf_bold = TTFont(io.BytesIO(desc_r2["FontDescriptor"].resolve()["FontFile2"].resolve().get_data()))
        map_bold = desc_r2["CIDToGIDMap"].resolve().get_data()

        desc_r3 = res_fonts["R3"].resolve()["DescendantFonts"][0].resolve()
        ttf_it = TTFont(io.BytesIO(desc_r3["FontDescriptor"].resolve()["FontFile2"].resolve().get_data()))
        map_it = desc_r3["CIDToGIDMap"].resolve().get_data()

        for p_idx in range(tx_pages_count):
            words = pdf0.pages[p_idx].extract_words()
            min_y = 320 if p_idx == 0 else 200
            max_y = 790
            for w in words:
                if w["text"] in ("Disclaimer", "batas") and w["top"] > min_y:
                    max_y = min(max_y, w["top"] - 10)
            nom_words = sorted(
                [w for w in words if min_y <= w["top"] <= max_y and 350 <= w["x0"] <= 460 and re.match(r"^[+-][\d\.]+,\d{2}$", w["text"])],
                key=lambda w: w["top"],
            )
            for nw in nom_words:
                orig_noms.append(parse_id_num(nw["text"]))

    assert len(orig_noms) == len(excel_txs), f"Count mismatch: 0.pdf={len(orig_noms)} vs XL={len(excel_txs)}"
    changed_nom_nos = {excel_txs[i]["no"] for i in range(len(excel_txs)) if abs(orig_noms[i] - excel_txs[i]["nom"]) > 0.001}
    print(f"Changed nominal rows vs 0.pdf: {sorted(changed_nom_nos)}")

    hmtx_reg = ttf_reg["hmtx"]
    units_reg = ttf_reg["head"].unitsPerEm
    hmtx_bold = ttf_bold["hmtx"]
    units_bold = ttf_bold["head"].unitsPerEm
    hmtx_it = ttf_it["hmtx"]
    units_it = ttf_it["head"].unitsPerEm

    def has_reg_glyph(ch: str) -> bool:
        cid = ord(ch)
        return ((map_reg[cid * 2] << 8) | map_reg[cid * 2 + 1]) != 0

    def get_it_width(s: str) -> float:
        w = 0.0
        for ch in s:
            cid = ord(ch)
            gid = (map_it[cid * 2] << 8) | map_it[cid * 2 + 1]
            adv = hmtx_it[f"glyph{gid:05d}"][0]
            w += (adv / units_it) * 8.0
        return w

    def get_reg_width(s: str) -> float:
        w = 0.0
        for ch in s:
            cid = ord(ch)
            gid = (map_reg[cid * 2] << 8) | map_reg[cid * 2 + 1]
            adv = hmtx_reg[f"glyph{gid:05d}"][0]
            w += (adv / units_reg) * 8.0
        return w

    def get_bold_width(s: str) -> float:
        w = 0.0
        for ch in s:
            cid = ord(ch)
            gid = (map_bold[cid * 2] << 8) | map_bold[cid * 2 + 1]
            adv = hmtx_bold[f"glyph{gid:05d}"][0]
            w += (adv / units_bold) * 8.0
        return w

    # 2. HIGH-LEVEL EDITS VIA PDFCRAFT CLIENT
    shutil.copyfile(pdf_in, pdf_out)
    with PdfCraftClient() as client:
        doc_id = client.doc_open(pdf_out)

        for p_num in range(1, tx_pages_count + 1):
            paras = client.get_paragraphs(doc_id, page=p_num)
            p_name = [p for p in paras if "ROY DARWIN REZERIUS" in p["text"] and p["rect"][1] < 115]
            if p_name:
                client.edit_text(doc_id, page=p_num, paragraph=p_name[0]["paragraph"], text=nama)
                up = [p for p in client.get_paragraphs(doc_id, page=p_num) if p["paragraph"] == p_name[0]["paragraph"]][0]
                dx = VALUE_COL1_X0 - up["rect"][0]
                if abs(dx) > 0.02:
                    client.edit_text(doc_id, page=p_num, paragraph=up["paragraph"], dx=dx)

            paras = client.get_paragraphs(doc_id, page=p_num)
            p_branch = [p for p in paras if "KCP Jakarta Taman Aries" in p["text"] and p["rect"][1] < 135]
            if p_branch:
                client.edit_text(doc_id, page=p_num, paragraph=p_branch[0]["paragraph"], text=cabang)
                up = [p for p in client.get_paragraphs(doc_id, page=p_num) if p["paragraph"] == p_branch[0]["paragraph"]][0]
                dx = VALUE_COL1_X0 - up["rect"][0]
                if abs(dx) > 0.02:
                    client.edit_text(doc_id, page=p_num, paragraph=up["paragraph"], dx=dx)

            paras = client.get_paragraphs(doc_id, page=p_num)
            p_per = [p for p in paras if "01" in p["text"] and "2026" in p["text"] and p["rect"][1] < 115 and p["rect"][0] > 300]
            if p_per:
                client.edit_text(doc_id, page=p_num, paragraph=p_per[0]["paragraph"], text=periode)
                up = [p for p in client.get_paragraphs(doc_id, page=p_num) if p["paragraph"] == p_per[0]["paragraph"]][0]
                dx = VALUE_COL2_X0 - up["rect"][0]
                if abs(dx) > 0.02:
                    client.edit_text(doc_id, page=p_num, paragraph=up["paragraph"], dx=dx)

            paras = client.get_paragraphs(doc_id, page=p_num)
            p_iss = [p for p in paras if "09" in p["text"] and "2026" in p["text"] and p["rect"][1] < 135 and p["rect"][0] > 300]
            if p_iss:
                client.edit_text(doc_id, page=p_num, paragraph=p_iss[0]["paragraph"], text=dicetak_str)
                up = [p for p in client.get_paragraphs(doc_id, page=p_num) if p["paragraph"] == p_iss[0]["paragraph"]][0]
                dx = VALUE_COL2_X0 - up["rect"][0]
                if abs(dx) > 0.02:
                    client.edit_text(doc_id, page=p_num, paragraph=up["paragraph"], dx=dx)

        # Page 1 Account Number
        paras = client.get_paragraphs(doc_id, page=1)
        p_acc = [p for p in paras if "1650003584860" in p["text"]]
        if p_acc:
            client.edit_text(doc_id, page=1, paragraph=p_acc[0]["paragraph"], text=no_rek)
            up = [p for p in client.get_paragraphs(doc_id, page=1) if p["paragraph"] == p_acc[0]["paragraph"]][0]
            dx = VALUE_ACC_X0 - up["rect"][0]
            if abs(dx) > 0.02:
                client.edit_text(doc_id, page=1, paragraph=up["paragraph"], dx=dx)

        # Transactions Dates, Times, and Changed Nominals
        for p_num in range(1, tx_pages_count + 1):
            p_txs = [t for t in excel_txs if t["page"] == p_num]
            base_y = 343.92 if p_num == 1 else 227.92
            for tx in p_txs:
                row_y = base_y + tx["row_idx"] * 46.00

                paras = client.get_paragraphs(doc_id, page=p_num)
                p_date = [p for p in paras if abs(p["rect"][1] - (row_y - 4.0)) < 10 and 45 <= p["rect"][0] <= 85 and "WIB" not in p["text"]]
                if p_date:
                    client.edit_text(doc_id, page=p_num, paragraph=p_date[0]["paragraph"], text=tx["date"])
                    up_d = [p for p in client.get_paragraphs(doc_id, page=p_num) if p["paragraph"] == p_date[0]["paragraph"]][0]
                    dx_d = COL_DATE_TIME_X0 - up_d["rect"][0]
                    if abs(dx_d) > 0.02:
                        client.edit_text(doc_id, page=p_num, paragraph=up_d["paragraph"], dx=dx_d)

                paras = client.get_paragraphs(doc_id, page=p_num)
                p_time = [p for p in paras if abs(p["rect"][1] - (row_y + 5.0)) < 10 and 45 <= p["rect"][0] <= 85 and "WIB" in p["text"]]
                if p_time:
                    client.edit_text(doc_id, page=p_num, paragraph=p_time[0]["paragraph"], text=tx["time"])
                    up_t = [p for p in client.get_paragraphs(doc_id, page=p_num) if p["paragraph"] == p_time[0]["paragraph"]][0]
                    dx_t = COL_DATE_TIME_X0 - up_t["rect"][0]
                    if abs(dx_t) > 0.02:
                        client.edit_text(doc_id, page=p_num, paragraph=up_t["paragraph"], dx=dx_t)

                if tx["no"] in changed_nom_nos:
                    paras = client.get_paragraphs(doc_id, page=p_num)
                    p_nom = [p for p in paras if abs(p["rect"][1] - row_y) < 15 and 370 <= p["rect"][0] <= 450]
                    if p_nom:
                        is_credit = tx["nom"] > 0
                        nom_str = ("+" if is_credit else "-") + format_idr(tx["nom"])
                        col = COLOR_CREDIT_GREEN if is_credit else COLOR_DEBIT_BLACK
                        client.edit_text(doc_id, page=p_num, paragraph=p_nom[0]["paragraph"], text=nom_str, color=col)
                        up_n = [p for p in client.get_paragraphs(doc_id, page=p_num) if p["paragraph"] == p_nom[0]["paragraph"]][0]
                        dx_n = COL_NOMINAL_RIGHT_X - up_n["rect"][2]
                        if abs(dx_n) > 0.01:
                            client.edit_text(doc_id, page=p_num, paragraph=up_n["paragraph"], dx=dx_n)

        client.doc_save(doc_id)
        print("Step 2 complete: high-level edits saved via PdfCraftClient.")

    # Map exact Page Number -> Content Stream OID via PDF Page Tree
    with pdfplumber.open(pdf_out) as pdf_check:
        page_content_oids = {}
        for p_idx in range(tx_pages_count):
            c_ref = pdf_check.pages[p_idx].page_obj.attrs["Contents"]
            page_content_oids[p_idx + 1] = c_ref.objid
    print(f"Page tree content OIDs: {page_content_oids}")

    # 3. LOW-LEVEL BINARY STREAM PATCHING
    with open(pdf_out, "rb") as f:
        pdf_bytes = f.read()

    sx_matches = re.findall(rb"startxref[\r\n]+(\d+)", pdf_bytes)
    startxref = int(sx_matches[-1])
    m_xref = re.search(rb"(\d+)\s+0\s+obj\s*<<(.*?)>>\s*stream[\r\n]+(.*?)[\r\n]+endstream", pdf_bytes[startxref - 100:], re.DOTALL)
    xref_oid = int(m_xref.group(1))
    xref_dict = m_xref.group(2)
    xref_stream = m_xref.group(3)
    xref_decomp = zlib.decompress(xref_stream)

    cols = 5
    stride = cols + 1
    total_objects = len(xref_decomp) // stride
    rows = []
    prev = bytearray(cols)
    for i in range(total_objects):
        rb_row = xref_decomp[i * stride : (i + 1) * stride]
        ftype = rb_row[0]
        curr = bytearray(rb_row[1:])
        if ftype == 2:
            for c in range(cols):
                curr[c] = (curr[c] + prev[c]) % 256
        prev = curr
        rows.append([curr[0], (curr[1] << 8) | curr[2], (curr[3] << 8) | curr[4]])

    top_matches = list(re.finditer(rb"(\d+)\s+0\s+obj\b", pdf_bytes))
    top_objs = [int(m.group(1)) for m in top_matches if int(m.group(1)) != xref_oid]
    header = pdf_bytes[: top_matches[0].start()]
    xref_start_pos = re.search(rb"\b" + str(xref_oid).encode() + rb"\s+0\s+obj\b", pdf_bytes).start()

    obj_raw = {}
    for i, oid in enumerate(top_objs):
        s_idx = top_matches[i].start()
        e_idx = top_matches[i + 1].start() if i + 1 < len(top_objs) else xref_start_pos
        obj_raw[oid] = pdf_bytes[s_idx:e_idx]

    def update_stream(oid, transform_fn):
        raw = obj_raw[oid]
        m_stream = re.search(rb"stream[\r\n]+(.*?)[\r\n]+endstream", raw, re.DOTALL)
        decomp = zlib.decompress(m_stream.group(1))
        new_decomp = transform_fn(decomp)
        new_comp = zlib.compress(new_decomp, 9)
        before = re.sub(rb"/Length\s+\d+", f"/Length {len(new_comp)}".encode(), raw[: m_stream.start()])
        after = raw[m_stream.end() :]
        obj_raw[oid] = before + b"stream\n" + new_comp + b"\nendstream" + after

    # Patch Page 1 Summary Box
    v1_str = format_idr(saldo_awal)
    v2_str = "+ " + format_idr(dana_masuk)
    v3_str = "- " + format_idr(dana_keluar)
    v4_str = format_idr(saldo_akhir)

    v1_x0 = SUMMARY_RIGHT_X - get_bold_width(v1_str)
    v2_x0 = SUMMARY_RIGHT_X - get_bold_width(v2_str)
    v3_x0 = SUMMARY_RIGHT_X - get_bold_width(v3_str)
    v4_x0 = SUMMARY_RIGHT_X - get_bold_width(v4_str)

    def patch_summary_box(decomp: bytes) -> bytes:
        stext = decomp.decode("latin1", errors="ignore")
        pos_c1 = stext.find("446.12 667 cm")
        start_b1 = stext.rfind("q", 0, pos_c1)
        pos_c4 = stext.find("446.12 597 cm")
        end_b1 = stext.find("ET Q", pos_c4) + 4

        pos_now = stext.find("16 676 cm")
        end_b2 = stext.rfind("q", 0, pos_now)
        matches = list(re.finditer(r"q\s+1\s+0\s+0\s+1\s+[\d\.]+\s+667\s+cm", stext[end_b1:end_b2]))
        assert matches, "Summary value start not found on Page 1"
        start_b2 = end_b1 + matches[-1].start()

        new_b1 = f"""q 1 0 0 1 0 0 cm
BT
1 0 0 1 446.12 667 Tm
/R1 8 Tf
0.38039 0.35294 0.35294 rg
<{to_hex(':')}> Tj
0 g
ET
BT
1 0 0 1 298 667 Tm
/R2 8 Tf
0.10196 0.10196 0.10196 rg
<{to_hex('Saldo Awal/')}> Tj
0 g
/R3 8 Tf
0.10196 0.10196 0.10196 rg
<{to_hex('Initial Balance')}> Tj
0 g
ET
BT
1 0 0 1 298 644 Tm
/R2 8 Tf
0.10196 0.10196 0.10196 rg
<{to_hex('Dana Masuk/')}> Tj
0 g
/R3 8 Tf
0.10196 0.10196 0.10196 rg
<{to_hex('Incoming Transactions')}> Tj
0 g
ET
BT
1 0 0 1 446.12 644 Tm
/R1 8 Tf
0.02353 0.66667 0.43529 rg
<{to_hex(':')}> Tj
0 g
ET
BT
1 0 0 1 298 621 Tm
/R2 8 Tf
0.10196 0.10196 0.10196 rg
<{to_hex('Dana Keluar/')}> Tj
0 g
/R3 8 Tf
0.10196 0.10196 0.10196 rg
<{to_hex('Outgoing Transactions')}> Tj
0 g
ET
BT
1 0 0 1 446.12 621 Tm
/R1 8 Tf
0.10196 0.10196 0.10196 rg
<{to_hex(':')}> Tj
0 g
ET
BT
1 0 0 1 298 597 Tm
/R2 8 Tf
0.10196 0.10196 0.10196 rg
<{to_hex('Saldo Akhir/')}> Tj
0 g
/R3 8 Tf
0.10196 0.10196 0.10196 rg
<{to_hex('Closing Balance')}> Tj
0 g
ET
BT
1 0 0 1 446.12 597 Tm
/R1 8 Tf
0.38039 0.35294 0.35294 rg
<{to_hex(':')}> Tj
0 g
ET
Q"""

        new_b2 = f"""q 1 0 0 1 0 0 cm
BT
1 0 0 1 {v1_x0:.2f} 667 Tm
/R2 8 Tf
0.38039 0.35294 0.35294 rg
<{to_hex(v1_str)}> Tj
0 g
ET
BT
1 0 0 1 {v2_x0:.2f} 644 Tm
/R2 8 Tf
0.02353 0.66667 0.43529 rg
<{to_hex(v2_str)}> Tj
0 g
ET
BT
1 0 0 1 {v3_x0:.2f} 621 Tm
/R2 8 Tf
0.10196 0.10196 0.10196 rg
<{to_hex(v3_str)}> Tj
0 g
ET
BT
1 0 0 1 {v4_x0:.2f} 597 Tm
/R2 8 Tf
0.07451 0.29412 0.72941 rg
<{to_hex(v4_str)}> Tj
0 g
ET
Q """

        new_stext = stext[:start_b2] + new_b2 + stext[end_b2:]
        new_stext = new_stext[:start_b1] + new_b1 + new_stext[end_b1:]
        return new_stext.encode("latin1")

    update_stream(page_content_oids[1], patch_summary_box)
    print(f"Patched Page 1 Summary Box: Awal={v1_str}, Masuk={v2_str}, Keluar={v3_str}, Akhir={v4_str}")

    # Robust row pattern handling split TJ chunks (e.g., OKT Page 5 row 47)
    row_pattern = re.compile(
        rb'(q\s+1\s+0\s+0\s+1\s+(19\.\d+|20(?:\.0+)?)\s+([\d\.]+)\s+cm\s+BT\s+0\s+0\s+0\s+rg/R1\s+8\s+Tf(/R\d+\s+gs)(?:(?!ET\s+Q).)*?0\.07451\s+0\.294118\s+0\.729412\s+rg/R2\s+8\s+Tf(?:(?!ET\s+Q).)*?ET\s+Q)',
        re.DOTALL,
    )
    PAGE_RIGHT_X = 563.80

    for p_num in range(1, tx_pages_count + 1):
        oid = page_content_oids[p_num]
        p_txs = [t for t in excel_txs if t["page"] == p_num]

        def make_page_patcher(pn, tx_list):
            def _patch(decomp: bytes) -> bytes:
                matches = list(row_pattern.finditer(decomp))
                assert len(matches) == len(tx_list), f"Page {pn}: expected {len(tx_list)} rows, matched {len(matches)}"
                for i in reversed(range(len(matches))):
                    m = matches[i]
                    tx = tx_list[i]
                    x_str = m.group(2)
                    y_str = m.group(3)
                    gs_str = m.group(4)
                    no_str = str(tx["no"])
                    sal_str = tx["saldo_str"]
                    w_no = get_reg_width(no_str)
                    w_sal = get_bold_width(sal_str)
                    calc_k = -round((551.00 - w_sal - w_no) / 0.008)
                    repl = (
                        b"q 1 0 0 1 " + x_str + b" " + y_str + b" cm BT 0 0 0 rg/R1 8 Tf" + gs_str +
                        b"(" + to_utf16_be(no_str) + b") Tj 0.07451 0.294118 0.729412 rg/R2 8 Tf[ " +
                        str(calc_k).encode() + b"(" + to_utf16_be(sal_str) + b")]TJ ET Q"
                    )
                    decomp = decomp[: m.start()] + repl + decomp[m.end() :]

                s_bold = f"{pn} dari {total_pages}"
                x_b = PAGE_RIGHT_X - get_bold_width(s_bold)
                s_it = f"{pn} of {total_pages}"
                x_it = PAGE_RIGHT_X - get_reg_width(s_it)

                pn_repls = []
                m_it = re.search(rb"q\s+1\s+0\s+0\s+1\s+[\d\.]+\s+726\s+cm\s+BT\s+0\s+0\s+0\s+rg/R3\s+8\s+Tf(/R\d+\s+gs).*?ET\s+Q", decomp, re.DOTALL)
                assert m_it is not None, f"Page {pn}: italic page number block not found"
                new_it = (
                    f"q 1 0 0 1 {x_it:.2f} 726 cm BT 0 0 0 rg/R1 8 Tf 1 0 0.2 1 0 0 Tm".encode()
                    + m_it.group(1) + b"(" + to_utf16_be(s_it) + b") Tj ET Q"
                )
                pn_repls.append((m_it.start(), m_it.end(), new_it))

                bold_blocks = list(re.finditer(rb"q\s+1\s+0\s+0\s+1\s+[\d\.]+\s+736\s+cm\s+BT\s+0\s+0\s+0\s+rg/R2\s+8\s+Tf(/R\d+\s+gs).*?ET\s+Q", decomp, re.DOTALL))
                if bold_blocks:
                    gs_b = bold_blocks[-1].group(1)
                    new_b = (
                        f"q 1 0 0 1 {x_b:.2f} 736 cm BT 0 0 0 rg/R2 8 Tf".encode()
                        + gs_b + b"(" + to_utf16_be(s_bold) + b") Tj ET Q"
                    )
                    pn_repls.append((bold_blocks[0].start(), bold_blocks[0].end(), new_b))
                    for extra_bb in bold_blocks[1:]:
                        pn_repls.append((extra_bb.start(), extra_bb.end(), b""))

                pn_repls.sort(key=lambda x: x[0], reverse=True)
                for sp, ep, rb_bytes in pn_repls:
                    decomp = decomp[:sp] + rb_bytes + decomp[ep:]

                # Fix any missing R1 glyphs in Cabang (e.g. 'c' in SEP) using un-italicized R3
                if any(not has_reg_glyph(ch) for ch in cabang):
                    cab_hex = to_hex(cabang).encode()
                    cab_pat = re.compile(rb"1 0 0 1 ([\d\.-]+) ([\d\.-]+) Tm\s*<" + cab_hex + rb">\s*Tj")
                    for cm in reversed(list(cab_pat.finditer(decomp))):
                        base_x = float(cm.group(1))
                        base_y = float(cm.group(2))
                        cur_x = base_x
                        parts = []
                        buf = ""
                        for ch in cabang:
                            if has_reg_glyph(ch):
                                buf += ch
                            else:
                                if buf:
                                    parts.append(f"/R1 8 Tf\n1 0 0 1 {cur_x:.2f} {base_y:.2f} Tm\n<{to_hex(buf)}> Tj")
                                    cur_x += get_reg_width(buf)
                                    buf = ""
                                parts.append(f"/R3 8 Tf\n1 0 -0.2 1 {cur_x:.2f} {base_y:.2f} Tm\n<{to_hex(ch)}> Tj")
                                cur_x += get_it_width(ch)
                        if buf:
                            parts.append(f"/R1 8 Tf\n1 0 0 1 {cur_x:.2f} {base_y:.2f} Tm\n<{to_hex(buf)}> Tj")
                        repl_cab = "\n".join(parts).encode()
                        decomp = decomp[: cm.start()] + repl_cab + decomp[cm.end() :]
                        print(f"Patched missing R1 glyph in Cabang on Page {pn}")

                print(f"Patched Page {pn} (OID {oid}): {len(tx_list)} rows + page nums ({s_bold} / {s_it})")
                return decomp

            return _patch

        update_stream(oid, make_page_patcher(p_num, p_txs))

    # Reassemble PDF and update XRef stream
    out = bytearray(header)
    for oid in top_objs:
        rows[oid][1] = len(out)
        out.extend(obj_raw[oid])

    xref_start = len(out)
    rows[xref_oid][1] = xref_start

    new_xref_uncomp = bytearray()
    for r in rows:
        new_xref_uncomp.append(0)
        new_xref_uncomp.append(r[0])
        new_xref_uncomp.append((r[1] >> 8) & 0xFF)
        new_xref_uncomp.append(r[1] & 0xFF)
        new_xref_uncomp.append((r[2] >> 8) & 0xFF)
        new_xref_uncomp.append(r[2] & 0xFF)

    comp_xref = zlib.compress(bytes(new_xref_uncomp), 9)
    new_xref_dict = re.sub(rb"/Length\s+\d+", f"/Length {len(comp_xref)}".encode(), xref_dict)
    out.extend(
        str(xref_oid).encode() + b" 0 obj\n<<" + new_xref_dict + b">>\nstream\n" +
        comp_xref + b"\nendstream\nendobj\nstartxref\n" + str(xref_start).encode() + b"\n%%EOF\n"
    )

    with open(pdf_out, "wb") as f:
        f.write(out)

    print(f"SAVED: {pdf_out} ({len(out)} bytes)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--month", required=True, choices=["aug", "sep", "okt"])
    args = parser.parse_args()
    build_month(args.month.lower(), args.month.upper())
