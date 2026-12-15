"""
Master Production Builder for Bank Mandiri e-Statement:
Client: IBNU AGUN
Period: November 2026 (01 Nov 2026 - 30 Nov 2026)
Source Directory: E:\\New folder\\rekening\\new\\Ibnu Agun Update NOV\\nov

Outputs (in Source Directory):
1. REK_IBNU_NOV_OUTPUT_2.pdf
2. Template_Mutasi_NOV_OUTPUT_2.xlsx
3. LAPORAN_PERUBAHAN_KETERANGAN_NOV.md
"""

import datetime
import json
import os
import re
import shutil
import sys
import tempfile
import zlib
from pathlib import Path

import openpyxl
import pdfplumber

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from pdfcraft_client import PdfCraftClient
from description_layout_engine import DescriptionLayoutEngine, DESC_COL_MAX_WIDTH
from bank_mandiri_spec import (
    COL_NOMINAL_RIGHT_X,
    COL_SALDO_RIGHT_X,
    SUMMARY_RIGHT_X,
    COL_DATE_TIME_X0,
    COL_DESC_X,
    VALUE_COL1_X0,
    VALUE_COL2_X0,
    VALUE_ACC_X0,
    COLOR_CREDIT_GREEN,
    COLOR_RUNNING_SALDO_BLUE,
    COLOR_DEBIT_BLACK,
)

BASE_DIR = Path(r"E:\New folder\rekening\new\Ibnu Agun Update NOV\nov")
EXCEL_IN = BASE_DIR / "Template_Mutasi_NOV.xlsx"
PDF_IN = BASE_DIR / "0.pdf"

EXCEL_OUT = BASE_DIR / "Template_Mutasi_NOV_OUTPUT_2.xlsx"
PDF_OUT = BASE_DIR / "REK_IBNU_NOV_OUTPUT_2.pdf"
REPORT_OUT = BASE_DIR / "LAPORAN_PERUBAHAN_KETERANGAN_NOV.md"

# 10 curated description updates (1-based transaction index)
# Each entry: tx_no -> (raw_or_formatted_desc, reason)
DESCRIPTION_UPDATES = {
    3: (
        "Pembayaran QR\nke RM PADANG SEDERHANA\n606411487495",
        "Penyesuaian merchant QRIS kuliner agar lebih sesuai profil nasabah.",
    ),
    4: (
        "Pembayaran QR\nke ALFAMART SERANG BARU\n606415149602",
        "Penyesuaian merchant QRIS ke area Serang sesuai cabang nasabah (KCP Serang Ciceri).",
    ),
    16: (
        "Transfer BI Fast\nDari BCA\nAZIS MUHYI ARASHID 6521075764\n-",
        "Mengubah keterangan menjadi transfer dari bank (referensi korpus resmi: Transfer BI Fast Dari BCA) menggantikan sumber DANA-ROY DARWIN REZE.",
    ),
    19: (
        "Pembayaran QR\nke Warung Nasi Masakan Emak\n606440367016",
        "Membedakan merchant QRIS agar tidak duplikat berurutan dengan transaksi #20.",
    ),
    21: (
        "Pembayaran QR\nke KOPI KENANGAN SERANG\n606441332431",
        "Penyesuaian merchant QRIS ke gerai di area Serang.",
    ),
    24: (
        "Transfer BI Fast\nDari BCA\nKARINA AMALIA DARMAW 2452998221\n-",
        "Menyesuaikan keterangan dari 'PELUNASAN UPAH MEI 2026' menjadi '-' sesuai pola referensi dan nominal baru (+2.000.000,00).",
    ),
    37: (
        "Transfer BI Fast\nDari BCA\nPT BENDI NASHA NIAGA INDUSTRI 5411078192\n(CENAIDJA)",
        "Menyesuaikan transaksi gaji tanggal 25 (+6.300.000,00) menjadi format gaji resmi PT BENDI NASHA NIAGA INDUSTRI.",
    ),
    43: (
        "Pembayaran QR\nke MIE GACOAN SERANG\n606064043451",
        "Penyesuaian merchant QRIS dari area Bekasi ke area Serang.",
    ),
    44: (
        "Pembayaran QR\nke ES TEH INDONESIA SERANG\n606067648186",
        "Penyesuaian merchant QRIS dari area Bekasi (SMB) ke area Serang.",
    ),
    46: (
        "Biaya administrasi rekening",
        "Menyesuaikan keterangan dengan nominal akhir bulan di Excel (-5.000,00 pada 30 Nov 2026).",
    ),
}


def format_idr(num: float) -> str:
    return f"{abs(num):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def to_hex(text: str) -> str:
    return "".join(f"{ord(c):04X}" for c in text)


def to_utf16_be(text: str) -> bytes:
    res = bytearray()
    for ch in text:
        val = ord(ch)
        res.append((val >> 8) & 0xFF)
        res.append(val & 0xFF)
    return bytes(res)


def load_workbook_safe(path: Path, data_only: bool = False):
    """Copies workbook to temp first so locked/open Excel files can still be read safely."""
    tmp = Path(tempfile.gettempdir()) / f"pdfcraft_copy_{os.getpid()}_{path.name}"
    shutil.copy2(path, tmp)
    try:
        wb = openpyxl.load_workbook(tmp, data_only=data_only)
    finally:
        pass
    return wb, tmp


def run():
    print("=================================================================")
    print("BUILDING IBNU AGUN - NOVEMBER 2026 (REK_IBNU_NOV_OUTPUT_2)")
    print("=================================================================")

    # -----------------------------------------------------------------
    # STEP 1: EXTRACT ORIGINAL METADATA & TIMESTAMPS FROM 0.pdf
    # -----------------------------------------------------------------
    print("\n--- STEP 1: EXTRACTING METADATA & SCHEDULING NOV 2026 ---")
    pdf_tx_meta = []
    with pdfplumber.open(PDF_IN) as pdf:
        assert len(pdf.pages) == 5, f"Expected 5 pages in 0.pdf, got {len(pdf.pages)}"
        for p_idx in range(4):
            page = pdf.pages[p_idx]
            words = page.extract_words()
            min_top = 310 if p_idx == 0 else 180
            table_words = [w for w in words if min_top <= w["top"] <= 780]
            wibs = sorted([w for w in table_words if w["text"] == "WIB"], key=lambda x: x["top"])
            for w in wibs:
                wy = w["top"]
                t_candidates = [x for x in table_words if abs(x["top"] - wy) < 3 and x["x1"] <= w["x0"] + 1]
                time_str = f"{t_candidates[-1]['text']} WIB" if t_candidates else "12:00:00 WIB"

                d_candidates = [x for x in table_words if 0 < (wy - x["top"]) < 15 and 45 <= x["x0"] <= 115]
                d_candidates.sort(key=lambda x: x["x0"])
                d_str = " ".join(x["text"] for x in d_candidates)
                m = re.search(r"^(\d+)", d_str)
                day_num = int(m.group(1)) if m else 1

                dc_ws = [x for x in table_words if abs(x["top"] - (wy - 5)) <= 22 and 120 <= x["x0"] < 360]
                lines_map = {}
                for x in sorted(dc_ws, key=lambda a: (round(a["top"], 1), a["x0"])):
                    placed = False
                    for ky in lines_map:
                        if abs(ky - x["top"]) < 3:
                            lines_map[ky].append(x["text"])
                            placed = True
                            break
                    if not placed:
                        lines_map[x["top"]] = [x["text"]]
                orig_lines = [" ".join(lines_map[k]) for k in sorted(lines_map)]

                nom_ws = [x for x in table_words if abs(x["top"] - (wy - 5)) <= 12 and 360 <= x["x0"] < 460]
                orig_nom = " ".join(x["text"] for x in sorted(nom_ws, key=lambda a: a["x0"]))

                pdf_tx_meta.append(
                    {
                        "orig_day": day_num,
                        "orig_time": time_str,
                        "orig_date": d_str,
                        "orig_lines": orig_lines,
                        "orig_desc": " | ".join(orig_lines),
                        "orig_nom": orig_nom,
                    }
                )

    total_tx = len(pdf_tx_meta)
    assert total_tx == 46, f"Expected 46 tx in 0.pdf, found {total_tx}"
    print(f"Extracted {total_tx} transaction metadata entries from 0.pdf.")

    # Schedule chronological timestamps across 01 Nov 2026 - 30 Nov 2026
    # Tx 37 (index 36) is Salary on 25 Nov 2026 04:00:00 WIB
    # Tx 46 (index 45) is Closing Admin Fee on 30 Nov 2026 23:59:00 WIB
    sal_idx = 36
    schedule = [None] * total_tx

    # Pre-salary groups (Tx 1..36, indices 0..35)
    pre_groups = []
    seen = {}
    for i in range(sal_idx):
        key = (pdf_tx_meta[i]["orig_day"], pdf_tx_meta[i]["orig_time"])
        if key not in seen:
            seen[key] = len(pre_groups)
            pre_groups.append({"key": key, "indices": [i]})
        else:
            pre_groups[seen[key]]["indices"].append(i)

    start_pre = datetime.datetime(2026, 11, 1, 8, 30, 0)
    end_pre = datetime.datetime(2026, 11, 24, 19, 30, 0)
    pre_span = (end_pre - start_pre).total_seconds()
    step_pre = pre_span / max(1, len(pre_groups))

    prev_dt = start_pre - datetime.timedelta(minutes=5)
    for g_idx, g in enumerate(pre_groups):
        cur_dt = start_pre + datetime.timedelta(seconds=g_idx * step_pre + ((g_idx * 137) % 720))
        if cur_dt.hour < 8:
            cur_dt = cur_dt.replace(hour=8, minute=20 + (g_idx * 3 % 35))
        elif cur_dt.hour >= 23:
            cur_dt = cur_dt.replace(hour=21, minute=15 + (g_idx * 5 % 30))
        if cur_dt <= prev_dt:
            cur_dt = prev_dt + datetime.timedelta(minutes=3, seconds=17)
        prev_dt = cur_dt

        d_str = f"{cur_dt.day:02d} Nov 2026"
        t_str = f"{cur_dt.strftime('%H:%M:%S')} WIB"
        for idx in g["indices"]:
            schedule[idx] = {"date": d_str, "time": t_str, "dt": cur_dt}

    # Salary Tx 37 (index 36)
    schedule[sal_idx] = {
        "date": "25 Nov 2026",
        "time": "04:00:00 WIB",
        "dt": datetime.datetime(2026, 11, 25, 4, 0, 0),
    }

    # Post-salary intermediate groups (Tx 38..45, indices 37..44)
    post_groups = []
    p_seen = {}
    for i in range(sal_idx + 1, total_tx - 1):
        key = (pdf_tx_meta[i]["orig_day"], pdf_tx_meta[i]["orig_time"])
        if key not in p_seen:
            p_seen[key] = len(post_groups)
            post_groups.append({"key": key, "indices": [i]})
        else:
            post_groups[p_seen[key]]["indices"].append(i)

    start_post = datetime.datetime(2026, 11, 25, 11, 15, 0)
    end_post = datetime.datetime(2026, 11, 30, 19, 30, 0)
    post_span = (end_post - start_post).total_seconds()
    step_post = post_span / max(1, len(post_groups))

    prev_post = start_post - datetime.timedelta(minutes=5)
    for g_i, g in enumerate(post_groups):
        cur_dt = start_post + datetime.timedelta(seconds=g_i * step_post + ((g_i * 113) % 600))
        if cur_dt.hour < 8:
            cur_dt = cur_dt.replace(hour=8, minute=25 + (g_i * 4 % 30))
        elif cur_dt.hour >= 23:
            cur_dt = cur_dt.replace(hour=21, minute=10 + (g_i * 5 % 35))
        if cur_dt <= prev_post:
            cur_dt = prev_post + datetime.timedelta(minutes=4, seconds=12)
        prev_post = cur_dt

        d_str = f"{cur_dt.day:02d} Nov 2026"
        t_str = f"{cur_dt.strftime('%H:%M:%S')} WIB"
        for idx in g["indices"]:
            schedule[idx] = {"date": d_str, "time": t_str, "dt": cur_dt}

    # Closing Fee Tx 46 (index 45)
    schedule[total_tx - 1] = {
        "date": "30 Nov 2026",
        "time": "23:59:00 WIB",
        "dt": datetime.datetime(2026, 11, 30, 23, 59, 0),
    }

    for i in range(1, total_tx):
        assert schedule[i]["dt"] >= schedule[i - 1]["dt"], (
            f"Chronology error at tx {i + 1}: {schedule[i]['dt']} < {schedule[i - 1]['dt']}"
        )
    print("Chronological timeline for Nov 2026 verified!")

    # -----------------------------------------------------------------
    # STEP 2: READ EXCEL DATA, APPLY 10 DESCRIPTION UPDATES, SAVE SYNCED EXCEL
    # -----------------------------------------------------------------
    print("\n--- STEP 2: POPULATING SYNCED EXCEL & PREPARING EDITS ---")
    wb_val, tmp_val = load_workbook_safe(EXCEL_IN, data_only=True)
    wb, tmp_rw = load_workbook_safe(EXCEL_IN, data_only=False)

    ws_hr_val = wb_val["Header & Ringkasan"]
    sawal_val = float(ws_hr_val["B22"].value)
    dmasuk_val = float(ws_hr_val["B23"].value)
    dkeluar_val = abs(float(ws_hr_val["B24"].value))
    sakhir_val = float(ws_hr_val["B25"].value)
    assert abs((sawal_val + dmasuk_val - dkeluar_val) - sakhir_val) < 0.01

    ws_hr = wb["Header & Ringkasan"]
    ws_hr["B6"] = str(PDF_IN)
    ws_hr["B7"] = str(PDF_OUT)
    ws_hr["B10"] = "IBNU AGUN"
    ws_hr["B11"] = "KCP Serang Ciceri"
    ws_hr["B12"] = "01 Nov 2026 - 30 Nov 2026"
    ws_hr["B13"] = datetime.datetime(2026, 12, 5, 0, 0)
    ws_hr["B14"] = "1630016072145"
    ws_hr["B15"] = "IDR"

    ws_mutasi = wb["Tabel_Mutasi"]
    ws_mutasi["A1"] = "TABEL MUTASI TRANSAKSI UTAMA: IBNU AGUN (46 TRANSAKSI)"

    def get_page_row(idx):
        if idx < 10:
            return 1, idx
        elif idx < 22:
            return 2, idx - 10
        elif idx < 34:
            return 3, idx - 22
        else:
            return 4, idx - 34

    excel_tx_data = []
    change_records = []
    running_saldo = sawal_val
    active_idx = 0

    for r in range(6, 52):
        nom_val = ws_mutasi.cell(r, 5).value
        if nom_val is None:
            continue
        idx = active_idx
        tx_no = idx + 1
        active_idx += 1

        nom_float = float(nom_val)
        running_saldo += nom_float

        # Determine description
        orig_desc_multiline = "\n".join(pdf_tx_meta[idx]["orig_lines"])
        if tx_no in DESCRIPTION_UPDATES:
            new_desc_raw, reason = DESCRIPTION_UPDATES[tx_no]
            # Validate via V1 DescriptionLayoutEngine when single-line input;
            # keep explicit multi-line if '\n' was curated directly (e.g. Tx 16 2-line layout).
            if "\n" in new_desc_raw:
                new_desc_formatted = new_desc_raw
            else:
                new_desc_formatted = DescriptionLayoutEngine.format_description(new_desc_raw)
            desc_changed = True
            change_records.append(
                {
                    "tx_no": tx_no,
                    "page": get_page_row(idx)[0],
                    "date": schedule[idx]["date"],
                    "time": schedule[idx]["time"],
                    "nominal": f"+ {format_idr(nom_float)}" if nom_float > 0 else f"- {format_idr(nom_float)}",
                    "old_desc": " / ".join(pdf_tx_meta[idx]["orig_lines"]),
                    "new_desc": " / ".join(new_desc_formatted.split("\n")),
                    "new_desc_multiline": new_desc_formatted,
                    "reason": reason,
                }
            )
        else:
            new_desc_formatted = orig_desc_multiline
            desc_changed = False

        # Compare nominal against original PDF
        orig_nom_clean = pdf_tx_meta[idx]["orig_nom"].replace(" ", "")
        expected_nom_str = f"+{format_idr(nom_float)}" if nom_float > 0 else f"-{format_idr(nom_float)}"
        nom_changed = orig_nom_clean != expected_nom_str

        ws_mutasi.cell(r, 1).value = tx_no
        ws_mutasi.cell(r, 2).value = schedule[idx]["dt"].date()
        ws_mutasi.cell(r, 3).value = schedule[idx]["time"]
        ws_mutasi.cell(r, 4).value = new_desc_formatted.replace("\n", " ")
        ws_mutasi.cell(r, 6).value = "CR" if nom_float > 0 else "DB"
        ws_mutasi.cell(r, 7).value = round(running_saldo, 2)

        p_num, r_idx = get_page_row(idx)
        excel_tx_data.append(
            {
                "no": tx_no,
                "excel_row": r,
                "page": p_num,
                "row_idx": r_idx,
                "date": schedule[idx]["date"],
                "time": schedule[idx]["time"],
                "nom": nom_float,
                "nom_changed": nom_changed,
                "desc_changed": desc_changed,
                "new_desc": new_desc_formatted,
                "saldo": running_saldo,
                "saldo_str": format_idr(running_saldo),
            }
        )

    assert active_idx == 46, f"Expected 46 transactions, got {active_idx}"
    assert abs(running_saldo - sakhir_val) < 0.01, f"Saldo mismatch: {running_saldo} != {sakhir_val}"
    assert len(change_records) == 10, f"Expected 10 description changes, got {len(change_records)}"

    wb.save(EXCEL_OUT)
    tmp_val.unlink(missing_ok=True)
    tmp_rw.unlink(missing_ok=True)
    print(f"Saved synchronized Excel: {EXCEL_OUT}")
    print(f"Nominal changes detected: {[t['no'] for t in excel_tx_data if t['nom_changed']]}")
    print(f"Description changes planned: {[t['no'] for t in excel_tx_data if t['desc_changed']]}")

    # -----------------------------------------------------------------
    # STEP 3: HIGH-LEVEL PDF EDITS VIA PDFCRAFT CLIENT
    # -----------------------------------------------------------------
    print("\n--- STEP 3: HIGH-LEVEL PDF EDITS VIA PDFCRAFT CLIENT ---")
    shutil.copyfile(PDF_IN, PDF_OUT)

    with PdfCraftClient() as client:
        doc_id = client.doc_open(str(PDF_OUT))

        # A. Header text on Pages 1..4
        for p_num in range(1, 5):
            paras = client.get_paragraphs(doc_id, page=p_num)

            p_name = [p for p in paras if "ROY DARWIN REZERIUS" in p["text"] and p["rect"][1] < 115]
            if p_name:
                client.edit_text(doc_id, page=p_num, paragraph=p_name[0]["paragraph"], text="IBNU AGUN")
                up = [p for p in client.get_paragraphs(doc_id, page=p_num) if p["paragraph"] == p_name[0]["paragraph"]][0]
                dx = VALUE_COL1_X0 - up["rect"][0]
                if abs(dx) > 0.02:
                    client.edit_text(doc_id, page=p_num, paragraph=up["paragraph"], dx=dx)

            paras = client.get_paragraphs(doc_id, page=p_num)
            p_branch = [p for p in paras if "KCP Jakarta Taman Aries" in p["text"] and p["rect"][1] < 135]
            if p_branch:
                client.edit_text(doc_id, page=p_num, paragraph=p_branch[0]["paragraph"], text="KCP Serang Ciceri")
                up = [p for p in client.get_paragraphs(doc_id, page=p_num) if p["paragraph"] == p_branch[0]["paragraph"]][0]
                dx = VALUE_COL1_X0 - up["rect"][0]
                if abs(dx) > 0.02:
                    client.edit_text(doc_id, page=p_num, paragraph=up["paragraph"], dx=dx)

            paras = client.get_paragraphs(doc_id, page=p_num)
            p_per = [p for p in paras if "01 Jun 2026 - 30 Jun 2026" in p["text"] and p["rect"][1] < 115]
            if p_per:
                client.edit_text(doc_id, page=p_num, paragraph=p_per[0]["paragraph"], text="01 Nov 2026 - 30 Nov 2026")
                up = [p for p in client.get_paragraphs(doc_id, page=p_num) if p["paragraph"] == p_per[0]["paragraph"]][0]
                dx = VALUE_COL2_X0 - up["rect"][0]
                if abs(dx) > 0.02:
                    client.edit_text(doc_id, page=p_num, paragraph=up["paragraph"], dx=dx)

            paras = client.get_paragraphs(doc_id, page=p_num)
            p_iss = [p for p in paras if "09 Sep 2026" in p["text"] and p["rect"][1] < 135]
            if p_iss:
                client.edit_text(doc_id, page=p_num, paragraph=p_iss[0]["paragraph"], text="05 Dec 2026")
                up = [p for p in client.get_paragraphs(doc_id, page=p_num) if p["paragraph"] == p_iss[0]["paragraph"]][0]
                dx = VALUE_COL2_X0 - up["rect"][0]
                if abs(dx) > 0.02:
                    client.edit_text(doc_id, page=p_num, paragraph=up["paragraph"], dx=dx)

        # B. Page 1 Account Number
        paras = client.get_paragraphs(doc_id, page=1)
        p_acc = [p for p in paras if "1650003584860" in p["text"]]
        if p_acc:
            client.edit_text(doc_id, page=1, paragraph=p_acc[0]["paragraph"], text="1630016072145")
            up = [p for p in client.get_paragraphs(doc_id, page=1) if p["paragraph"] == p_acc[0]["paragraph"]][0]
            dx = VALUE_ACC_X0 - up["rect"][0]
            if abs(dx) > 0.02:
                client.edit_text(doc_id, page=1, paragraph=up["paragraph"], dx=dx)

        # C. Update Dates & Times across Pages 1..4
        for p_num in range(1, 5):
            paras = client.get_paragraphs(doc_id, page=p_num)
            min_top = 310 if p_num == 1 else 180
            t_paras = [p for p in paras if min_top <= p["rect"][1] <= 780]
            wib_paras = sorted([p for p in t_paras if "WIB" in p["text"]], key=lambda x: x["rect"][1])

            page_txs = [tx for tx in excel_tx_data if tx["page"] == p_num]
            assert len(wib_paras) == len(page_txs), f"Page {p_num}: wib {len(wib_paras)} != tx {len(page_txs)}"

            for r_i, tx in enumerate(page_txs):
                target_wib = wib_paras[r_i]
                y_anchor = target_wib["rect"][1]

                # Update Time
                client.edit_text(doc_id, page=p_num, paragraph=target_wib["paragraph"], text=tx["time"])
                up_t = [p for p in client.get_paragraphs(doc_id, page=p_num) if p["paragraph"] == target_wib["paragraph"]][0]
                dx_t = COL_DATE_TIME_X0 - up_t["rect"][0]
                if abs(dx_t) > 0.02:
                    client.edit_text(doc_id, page=p_num, paragraph=up_t["paragraph"], dx=dx_t)

                # Update Date
                d_paras = [p for p in t_paras if 0 < (y_anchor - p["rect"][1]) < 18 and 45 <= p["rect"][0] <= 95]
                assert d_paras, f"Date para not found for Tx {tx['no']}"
                client.edit_text(doc_id, page=p_num, paragraph=d_paras[0]["paragraph"], text=tx["date"])
                up_d = [p for p in client.get_paragraphs(doc_id, page=p_num) if p["paragraph"] == d_paras[0]["paragraph"]][0]
                dx_d = COL_DATE_TIME_X0 - up_d["rect"][0]
                if abs(dx_d) > 0.02:
                    client.edit_text(doc_id, page=p_num, paragraph=up_d["paragraph"], dx=dx_d)

        # D. Update the 6 changed Nominals
        for tx in excel_tx_data:
            if tx["nom_changed"]:
                p_num = tx["page"]
                paras = client.get_paragraphs(doc_id, page=p_num)
                min_top = 310 if p_num == 1 else 180
                t_paras = [p for p in paras if min_top <= p["rect"][1] <= 780]
                wib_paras = sorted([p for p in t_paras if "WIB" in p["text"]], key=lambda x: x["rect"][1])
                y_anchor = wib_paras[tx["row_idx"]]["rect"][1]

                nom_paras = [
                    p
                    for p in t_paras
                    if abs(p["rect"][1] - y_anchor) < 15
                    and 360 <= p["rect"][0] <= 450
                    and ("+" in p["text"] or "-" in p["text"])
                ]
                assert nom_paras, f"Nominal para not found for Tx {tx['no']}"
                nom_str = f"+ {format_idr(tx['nom'])}" if tx["nom"] > 0 else f"- {format_idr(tx['nom'])}"
                nom_col = COLOR_CREDIT_GREEN if tx["nom"] > 0 else COLOR_DEBIT_BLACK
                client.edit_text(doc_id, page=p_num, paragraph=nom_paras[0]["paragraph"], text=nom_str, color=nom_col)
                up_nom = [p for p in client.get_paragraphs(doc_id, page=p_num) if p["paragraph"] == nom_paras[0]["paragraph"]][0]
                dx_nom = COL_NOMINAL_RIGHT_X - up_nom["rect"][2]
                if abs(dx_nom) > 0.02:
                    client.edit_text(doc_id, page=p_num, paragraph=up_nom["paragraph"], dx=dx_nom)

        # E. Update the 10 changed Descriptions (with exact vertical centering & X=124.00)
        for tx in excel_tx_data:
            if tx["desc_changed"]:
                p_num = tx["page"]
                paras = client.get_paragraphs(doc_id, page=p_num)
                min_top = 310 if p_num == 1 else 180
                t_paras = [p for p in paras if min_top <= p["rect"][1] <= 780]
                wib_paras = sorted([p for p in t_paras if "WIB" in p["text"]], key=lambda x: x["rect"][1])
                y_anchor = wib_paras[tx["row_idx"]]["rect"][1]

                desc_paras = [
                    p
                    for p in t_paras
                    if 115 <= p["rect"][0] <= 140 and abs(p["rect"][1] - (y_anchor - 5)) <= 22
                ]
                assert desc_paras, f"Desc para not found for Tx {tx['no']}"
                dp = desc_paras[0]

                new_text = tx["new_desc"]
                line_count = len(new_text.split("\n"))
                base_rect1 = (342.0 if p_num == 1 else 226.0) + tx["row_idx"] * 46.0
                if line_count == 1:
                    target_rect1 = base_rect1
                elif line_count == 2:
                    target_rect1 = base_rect1 - 5.0
                elif line_count == 3:
                    target_rect1 = base_rect1 - 10.0
                else:
                    target_rect1 = base_rect1 - 15.0

                dy = dp["rect"][1] - target_rect1
                client.edit_text(
                    doc_id,
                    page=p_num,
                    paragraph=dp["paragraph"],
                    text=new_text,
                    width=DESC_COL_MAX_WIDTH,
                    dy=dy if abs(dy) >= 0.2 else None,
                )
                up_dp = [p for p in client.get_paragraphs(doc_id, page=p_num) if p["paragraph"] == dp["paragraph"]][0]
                dx_dp = COL_DESC_X - up_dp["rect"][0]
                if abs(dx_dp) > 0.02:
                    client.edit_text(doc_id, page=p_num, paragraph=up_dp["paragraph"], dx=dx_dp)

        client.doc_save(doc_id, str(PDF_OUT), full=True)
        client.doc_close(doc_id)
        print(f"PdfCraft high-level edits saved: {PDF_OUT}")

    # -----------------------------------------------------------------
    # STEP 4: STREAM-LEVEL PRECISION RECONSTRUCTION
    # -----------------------------------------------------------------
    print("\n--- STEP 4: STREAM-LEVEL RECONSTRUCTION (SUMMARY BOX, NO/SALDO, PAGE NUMS) ---")
    patch_streams_perfect(PDF_OUT, excel_tx_data, sawal_val, dmasuk_val, dkeluar_val, sakhir_val)

    # -----------------------------------------------------------------
    # STEP 5: WRITE MARKDOWN CHANGE REPORT
    # -----------------------------------------------------------------
    write_change_report(REPORT_OUT, change_records, sawal_val, dmasuk_val, dkeluar_val, sakhir_val)
    print(f"Saved change report: {REPORT_OUT}")


def patch_streams_perfect(pdf_path: Path, excel_tx_data, sawal_val, dmasuk_val, dkeluar_val, sakhir_val):
    pdf_bytes = pdf_path.read_bytes()

    sx_matches = re.findall(rb"startxref[\r\n]+(\d+)", pdf_bytes)
    xref_offset = int(sx_matches[-1])

    m_xref = re.search(
        rb"\b(\d+)\s+0\s+obj\s*<<(.*?)>>\s*stream[\r\n]+(.*?)[\r\n]+endstream",
        pdf_bytes[xref_offset - 50 :],
        re.DOTALL,
    )
    xref_oid = int(m_xref.group(1))
    xref_dict = m_xref.group(2)
    xref_stream = m_xref.group(3)

    xref_start_pos = re.search(rb"\b" + str(xref_oid).encode() + rb"\s+0\s+obj\b", pdf_bytes).start()

    m_size = re.search(r"/Size\s+(\d+)", xref_dict.decode("latin1"))
    size = int(m_size.group(1))
    m_w = re.search(r"/W\s*\[\s*(\d+)\s+(\d+)\s+(\d+)\s*\]", xref_dict.decode("latin1"))
    w1, w2, w3 = int(m_w.group(1)), int(m_w.group(2)), int(m_w.group(3))
    cols = w1 + w2 + w3
    stride = cols + 1
    decomp_xref = zlib.decompress(xref_stream)

    rows = []
    prev = bytearray(cols)
    for i in range(size):
        row_bytes = decomp_xref[i * stride : (i + 1) * stride]
        filter_type = row_bytes[0]
        curr = bytearray(row_bytes[1:])
        if filter_type == 2:
            for c in range(cols):
                curr[c] = (curr[c] + prev[c]) % 256
        prev = curr
        f1 = curr[0] if w1 == 1 else 0
        f2 = 0
        for b in range(w2):
            f2 = (f2 << 8) | curr[w1 + b]
        f3 = 0
        for b in range(w3):
            f3 = (f3 << 8) | curr[w1 + w2 + b]
        rows.append([f1, f2, f3])

    top_objs = [i for i in range(size) if rows[i][0] == 1 and i != xref_oid]
    top_objs.sort(key=lambda oid: rows[oid][1])

    header = pdf_bytes[: rows[top_objs[0]][1]]
    obj_raw = {}
    for i, oid in enumerate(top_objs):
        start_idx = rows[oid][1]
        end_idx = rows[top_objs[i + 1]][1] if i + 1 < len(top_objs) else xref_start_pos
        obj_raw[oid] = pdf_bytes[start_idx:end_idx]

    # Authentic character widths observed from 0.pdf (8pt TTInterphases)
    reg_w = {
        "1": 2.6796875, "2": 4.51953125, "3": 4.5625, "4": 4.4375, "5": 4.640625,
        "6": 4.640625, "7": 4.12109375, "8": 4.71875, "9": 4.640625, "0": 5.359375,
        " ": 1.76171875, "d": 4.71875, "a": 4.16015625, "r": 2.83984375, "i": 1.71875,
        "o": 4.5625, "f": 2.6796875,
    }
    bold_w = {
        "1": 3.16015625, "2": 4.76171875, "3": 4.83984375, "4": 4.87890625, "5": 4.83984375,
        "6": 4.87890625, "7": 4.3203125, "8": 4.9609375, "9": 4.87890625, "0": 5.4375,
        ".": 1.83984375, ",": 1.83984375, " ": 1.83984375, "+": 4.3984375, "-": 3.23828125,
        "d": 4.9609375, "a": 4.4375, "r": 3.23828125, "i": 2.078125, "o": 4.71875, "f": 2.6796875,
    }

    def get_reg_width(s):
        return sum(reg_w.get(c, 4.0) for c in s)

    def get_bold_width(s):
        return sum(bold_w.get(c, 4.8) for c in s)

    page_content_list = []
    for oid in top_objs:
        raw = obj_raw[oid]
        m_s = re.search(rb"stream[\r\n]+(.*?)[\r\n]+endstream", raw, re.DOTALL)
        if m_s:
            try:
                dec = zlib.decompress(m_s.group(1))
                if b"0.07451 0.294118 0.729412 rg/R2 8 Tf" in dec:
                    page_content_list.append(oid)
            except Exception:
                pass

    print(f"Discovered Page Content OIDs: {page_content_list}")
    assert len(page_content_list) == 4, f"Expected 4 transaction pages, got {len(page_content_list)}"
    page_content_oids = {p_idx + 1: oid for p_idx, oid in enumerate(page_content_list)}

    # 4A. Patch Summary Box on Page 1
    p1_oid = page_content_oids[1]
    raw1 = obj_raw[p1_oid]
    m_s1 = re.search(rb"stream[\r\n]+(.*?)[\r\n]+endstream", raw1, re.DOTALL)
    stext = zlib.decompress(m_s1.group(1)).decode("latin1", errors="ignore")

    pos_c1 = stext.find("446.12 667")
    start_b1 = stext.rfind("q", 0, pos_c1)
    pos_c4 = stext.find("446.12 597")
    m_end_b1 = re.search(r"ET\s*Q", stext[pos_c4:])
    assert m_end_b1, "End of B1 not found"
    end_b1 = pos_c4 + m_end_b1.end()

    pos_now = stext.find("16 676 cm")
    end_b2 = stext.rfind("q", 0, pos_now)
    matches_b2 = list(re.finditer(r"q\s+1\s+0\s+0\s+1\s+[\d\.]+\s+667\s+cm", stext[end_b1:end_b2]))
    assert matches_b2, "Value start B2 not found"
    start_b2 = end_b1 + matches_b2[-1].start()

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

    sawal_str = format_idr(sawal_val)
    dmasuk_str = f"+ {format_idr(dmasuk_val)}"
    dkeluar_str = f"- {format_idr(dkeluar_val)}"
    sakhir_str = format_idr(sakhir_val)

    x0_sawal = SUMMARY_RIGHT_X - get_bold_width(sawal_str)
    x0_dmasuk = SUMMARY_RIGHT_X - get_bold_width(dmasuk_str)
    x0_dkeluar = SUMMARY_RIGHT_X - get_bold_width(dkeluar_str)
    x0_sakhir = SUMMARY_RIGHT_X - get_bold_width(sakhir_str)

    new_b2 = f"""q 1 0 0 1 0 0 cm
BT
1 0 0 1 {x0_sawal:.2f} 667 Tm
/R2 8 Tf
0.38039 0.35294 0.35294 rg
<{to_hex(sawal_str)}> Tj
0 g
ET
BT
1 0 0 1 {x0_dmasuk:.2f} 644 Tm
/R2 8 Tf
0.02353 0.66667 0.43529 rg
<{to_hex(dmasuk_str)}> Tj
0 g
ET
BT
1 0 0 1 {x0_dkeluar:.2f} 621 Tm
/R2 8 Tf
0.10196 0.10196 0.10196 rg
<{to_hex(dkeluar_str)}> Tj
0 g
ET
BT
1 0 0 1 {x0_sakhir:.2f} 597 Tm
/R2 8 Tf
0.07451 0.29412 0.72941 rg
<{to_hex(sakhir_str)}> Tj
0 g
ET
Q """

    stext = stext[:start_b2] + new_b2 + stext[end_b2:]
    stext = stext[:start_b1] + new_b1 + stext[end_b1:]
    p1_decomp = stext.encode("latin1")

    # 4B. Patch No, Saldo, and Page Numbers (1..4 of 5) across Pages 1..4
    row_pattern = re.compile(
        rb"(q\s+1\s+0\s+0\s+1\s+([\d\.]+)\s+([\d\.]+)\s+cm\s+BT\s+0\s+0\s+0\s+rg/R1\s+8\s+Tf(/R\d+\s+gs).*?0\.07451\s+0\.294118\s+0\.729412\s+rg/R2\s+8\s+Tf.*?ET\s+Q)",
        re.DOTALL,
    )

    PAGE_RIGHT_X = 563.80
    total_pages = 5

    for p_num in range(1, 5):
        oid = page_content_oids[p_num]
        p_txs = [t for t in excel_tx_data if t["page"] == p_num]

        if p_num == 1:
            decomp = p1_decomp
        else:
            raw = obj_raw[oid]
            m_s = re.search(rb"stream[\r\n]+(.*?)[\r\n]+endstream", raw, re.DOTALL)
            decomp = zlib.decompress(m_s.group(1))

        # Fix Tx 16 line spacing if pdfcraft-cli emitted 14pt leading on 2->4 line expansion
        if p_num == 2 and b"0041005A00490053" in decomp:
            azis_pos = decomp.find(b"0041005A00490053")
            blk_start = decomp.rfind(b"q 1 0 0 1 124 ", 0, azis_pos)
            blk_end = decomp.find(b"<002D> Tj", azis_pos)
            if blk_start != -1 and blk_end != -1:
                blk = decomp[blk_start : blk_end + 16]
                blk = (
                    blk.replace(b"1 0 0 1 0 -14 Tm", b"1 0 0 1 0 -10 Tm")
                    .replace(b"1 0 0 1 0 -28 Tm", b"1 0 0 1 0 -20 Tm")
                    .replace(b"1 0 0 1 0 -42 Tm", b"1 0 0 1 0 -30 Tm")
                )
                decomp = decomp[:blk_start] + blk + decomp[blk_end + 16 :]

        matches = [m for m in row_pattern.finditer(decomp) if 19.0 <= float(m.group(2)) <= 22.0]
        assert len(matches) == len(p_txs), f"Page {p_num}: expected {len(p_txs)} rows, found {len(matches)}"

        for i in reversed(range(len(matches))):
            m = matches[i]
            tx = p_txs[i]
            x_str = m.group(2)
            y_str = m.group(3)
            gs_str = m.group(4)

            no_str = str(tx["no"])
            sal_str = tx["saldo_str"]

            w_no = get_reg_width(no_str)
            w_sal = get_bold_width(sal_str)
            x_start_val = float(x_str)
            dist = COL_SALDO_RIGHT_X - x_start_val - w_no - w_sal
            calc_k = -round(dist / 0.008)

            repl = (
                b"q 1 0 0 1 " + x_str + b" " + y_str + b" cm BT 0 0 0 rg/R1 8 Tf" + gs_str
                + b"(" + to_utf16_be(no_str) + b") Tj 0.07451 0.294118 0.729412 rg/R2 8 Tf[ "
                + str(calc_k).encode() + b"(" + to_utf16_be(sal_str) + b")]TJ ET Q"
            )
            decomp = decomp[: m.start()] + repl + decomp[m.end() :]

        s_bold = f"{p_num} dari {total_pages}"
        w_b = get_bold_width(s_bold)
        x_b = PAGE_RIGHT_X - w_b

        s_it = f"{p_num} of {total_pages}"
        w_it = get_reg_width(s_it)
        x_it = PAGE_RIGHT_X - w_it

        page_num_replacements = []
        m_it = re.search(
            rb"q\s+1\s+0\s+0\s+1\s+[\d\.]+\s+726\s+cm\s+BT\s+0\s+0\s+0\s+rg/R3\s+8\s+Tf(/R\d+\s+gs).*?ET\s+Q",
            decomp,
            re.DOTALL,
        )
        assert m_it is not None, f"Page {p_num}: italic page number block not found"
        gs_it = m_it.group(1)
        new_it = (
            f"q 1 0 0 1 {x_it:.2f} 726 cm BT 0 0 0 rg/R1 8 Tf 1 0 0.2 1 0 0 Tm".encode()
            + gs_it + b"(" + to_utf16_be(s_it) + b") Tj ET Q"
        )
        page_num_replacements.append((m_it.start(), m_it.end(), new_it))

        bold_blocks = list(
            re.finditer(
                rb"q\s+1\s+0\s+0\s+1\s+[\d\.]+\s+736\s+cm\s+BT\s+0\s+0\s+0\s+rg/R2\s+8\s+Tf(/R\d+\s+gs).*?ET\s+Q",
                decomp,
                re.DOTALL,
            )
        )
        if bold_blocks:
            gs_b = bold_blocks[-1].group(1)
            new_b = (
                f"q 1 0 0 1 {x_b:.2f} 736 cm BT 0 0 0 rg/R2 8 Tf".encode()
                + gs_b + b"(" + to_utf16_be(s_bold) + b") Tj ET Q"
            )
            page_num_replacements.append((bold_blocks[0].start(), bold_blocks[0].end(), new_b))
            for extra_bb in bold_blocks[1:]:
                page_num_replacements.append((extra_bb.start(), extra_bb.end(), b""))

        page_num_replacements.sort(key=lambda x: x[0], reverse=True)
        for s_pos, e_pos, r_bytes in page_num_replacements:
            decomp = decomp[:s_pos] + r_bytes + decomp[e_pos:]

        comp_stream = zlib.compress(decomp, 9)
        raw_obj = obj_raw[oid]
        m_stream_block = re.search(rb"stream[\r\n]+(.*?)[\r\n]+endstream", raw_obj, re.DOTALL)
        before_s = raw_obj[: m_stream_block.start()]
        new_before_s = re.sub(rb"/Length\s+\d+", f"/Length {len(comp_stream)}".encode(), before_s)
        after_s = raw_obj[m_stream_block.end() :]
        obj_raw[oid] = new_before_s + b"stream\n" + comp_stream + b"\nendstream" + after_s

    # 4C. Reassemble PDF & Rebuild XRef stream (support >65535 offset automatically)
    out = bytearray(header)
    for oid in top_objs:
        new_offset = len(out)
        rows[oid][1] = new_offset
        out.extend(obj_raw[oid])

    xref_start = len(out)
    rows[xref_oid][1] = xref_start

    # Choose w2 byte width dynamically (4 bytes safely handles any PDF size)
    w1_new, w2_new, w3_new = 1, 4, 2
    new_xref_uncompressed = bytearray()
    for r in rows:
        new_xref_uncompressed.append(0)
        new_xref_uncompressed.append(r[0])
        new_xref_uncompressed.extend(r[1].to_bytes(w2_new, "big"))
        new_xref_uncompressed.extend(r[2].to_bytes(w3_new, "big"))

    comp_xref = zlib.compress(bytes(new_xref_uncompressed), 9)
    new_xref_dict = re.sub(rb"/Length\s+\d+", f"/Length {len(comp_xref)}".encode(), xref_dict)
    new_xref_dict = re.sub(rb"/W\s*\[\s*\d+\s+\d+\s+\d+\s*\]", f"/W [{w1_new} {w2_new} {w3_new}]".encode(), new_xref_dict)
    new_xref_dict = re.sub(rb"/Columns\s+\d+", f"/Columns {w1_new + w2_new + w3_new}".encode(), new_xref_dict)

    xref_obj_str = (
        f"{xref_oid} 0 obj\n<<".encode()
        + new_xref_dict
        + b">>\nstream\n"
        + comp_xref
        + b"\nendstream\nendobj\nstartxref\n"
        + str(xref_start).encode()
        + b"\n%%EOF\n"
    )
    out.extend(xref_obj_str)

    pdf_path.write_bytes(bytes(out))
    print(f"Patched and reassembled {pdf_path} ({len(out)} bytes)")


def write_change_report(report_path: Path, change_records, sawal_val, dmasuk_val, dkeluar_val, sakhir_val):
    lines = [
        "# Laporan Pengeditan e-Statement Ibnu Agun — November 2026",
        "",
        f"- **File Sumber PDF:** `{PDF_IN}`",
        f"- **File Sumber Excel:** `{EXCEL_IN}`",
        f"- **Output PDF:** `{PDF_OUT}`",
        f"- **Output Excel Tersinkron:** `{EXCEL_OUT}`",
        "",
        "## Ringkasan Penyesuaian Umum",
        "- **Header Nasabah:** Nama `IBNU AGUN`, Cabang `KCP Serang Ciceri`, Periode `01 Nov 2026 - 30 Nov 2026`, Dicetak pada `05 Dec 2026`, No. Rekening `1630016072145`, Halaman `1..4 dari 5` (+ Hal. 5 Disclaimer).",
        f"- **Ringkasan Keuangan:** Saldo Awal `{format_idr(sawal_val)}`, Dana Masuk `+ {format_idr(dmasuk_val)}`, Dana Keluar `- {format_idr(dkeluar_val)}`, Saldo Akhir `{format_idr(sakhir_val)}`.",
        "- **Tanggal & Jam (46/46 transaksi):** Disesuaikan penuh ke rentang `01 Nov 2026` s.d. `30 Nov 2026` secara kronologis (menjaga pasangan fee/transaksi berstempel waktu identik, gaji Tx #37 pada `25 Nov 2026 04:00:00 WIB`, dan biaya admin Tx #46 pada `30 Nov 2026 23:59:00 WIB`).",
        "- **Nominal & Saldo Berjalan:** Disinkronkan penuh dengan `Template_Mutasi_NOV.xlsx` (6 nominal berubah: Tx #24, #25, #26, #27, #37, #46; seluruh 46 saldo berjalan direkonsiliasi ulang).",
        "",
        "## Daftar 10 Transaksi yang Diubah Keterangannya",
        "",
        "| No Tx | Hal. | Tanggal & Jam (Baru) | Nominal | Keterangan Lama (`0.pdf`) | Keterangan Baru (`REK_IBNU_NOV_OUTPUT_2.pdf`) | Alasan Penyesuaian |",
        "| :---: | :---: | :--- | :---: | :--- | :--- | :--- |",
    ]
    for rec in change_records:
        lines.append(
            f"| {rec['tx_no']} | {rec['page']} | {rec['date']} {rec['time']} | `{rec['nominal']}` | "
            f"{rec['old_desc']} | {rec['new_desc']} | {rec['reason']} |"
        )
    lines.append("")
    report_path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    run()
