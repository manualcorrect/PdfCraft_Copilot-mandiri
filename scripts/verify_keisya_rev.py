r"""
Independent Zero-Offset Audit & Visual Render Verification
Compares REK_KEISYA_{MON}_OUTPUT_1.pdf strictly against raw Excel values (Offset = 0.00)
and 0.pdf untouched Keterangan.
"""

import os
import re
import sys
import openpyxl
import pdfplumber
import pypdfium2 as pdfium
from decimal import Decimal

SCRATCH_DIR = r"C:\Users\Wisnu\.gemini\antigravity\brain\2819dd87-a8f1-4b94-b069-000a96fc348b\scratch"
REV_BASE = r"E:\New folder\rekening\new\Keisya update nov\rev"


def parse_id_num(s: str) -> Decimal:
    return Decimal(str(s).strip().replace(" ", "").replace(".", "").replace(",", "."))


def norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\n", " ")).strip()


def extract_pdf_rows(pdf_path: str):
    rows = []
    with pdfplumber.open(pdf_path) as pdf:
        for pi, page in enumerate(pdf.pages):
            words = page.extract_words()
            table_hdr_y = None
            for w in words:
                if w["text"] == "Balance" and w["x0"] > 480:
                    table_hdr_y = max(table_hdr_y or 0, w["bottom"])
            if table_hdr_y is None:
                continue
            footer_y = 805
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
                dt_w = sorted([w for w in rw if 45 <= w["x0"] < 115], key=lambda w: (round(w["top"], 1), w["x0"]))
                ket_w = sorted([w for w in rw if 115 <= w["x0"] < 350], key=lambda w: (round(w["top"], 1), w["x0"]))
                nom_w = sorted([w for w in rw if 350 <= w["x0"] < 470 and abs(w["top"] - y_cur) <= 3], key=lambda w: w["x0"])
                sal_w = sorted([w for w in rw if w["x0"] >= 470 and abs(w["top"] - y_cur) <= 3], key=lambda w: w["x0"])

                def jlines(ws):
                    lines, cy, cl = [], None, []
                    for w in ws:
                        if cy is None or abs(w["top"] - cy) > 3:
                            if cl:
                                lines.append(" ".join(cl))
                            cy, cl = w["top"], [w["text"]]
                        else:
                            cl.append(w["text"])
                    if cl:
                        lines.append(" ".join(cl))
                    return "\n".join(lines)

                rows.append({
                    "page": pi + 1,
                    "no": " ".join(w["text"] for w in no_w),
                    "dt": jlines(dt_w),
                    "ket": jlines(ket_w),
                    "nom_str": " ".join(w["text"] for w in nom_w),
                    "sal_str": " ".join(w["text"] for w in sal_w),
                    "nom": parse_id_num(" ".join(w["text"] for w in nom_w)),
                    "sal": parse_id_num(" ".join(w["text"] for w in sal_w)),
                    "nom_x1": nom_w[-1]["x1"] if nom_w else 0.0,
                    "sal_x1": sal_w[-1]["x1"] if sal_w else 0.0,
                })
    return rows


def audit_month(mon_dir: str, mon_up: str):
    base = os.path.join(REV_BASE, mon_dir)
    xl_path = os.path.join(base, f"Template_Mutasi_{mon_up}.xlsx")
    pdf_orig = os.path.join(base, "0.pdf")
    pdf_out = os.path.join(base, f"REK_KEISYA_{mon_up}_OUTPUT_1.pdf")

    print("=================================================================")
    print(f"INDEPENDENT ZERO-OFFSET AUDIT: KEISYA {mon_up} 2026")
    print("=================================================================")

    wb = openpyxl.load_workbook(xl_path, data_only=True)
    ws1 = wb["Header & Ringkasan"]
    ws2 = wb["Tabel_Mutasi"]

    assert ws1["B26"].value == "LULUS AUDIT (KLOP 100%)", f"Gate failed: {ws1['B26'].value}"
    assert ws1["B28"].value == "EXACT_FROM_EXCEL", f"B28 failed: {ws1['B28'].value}"

    xl_awal = Decimal(str(ws1["B22"].value))
    xl_masuk = Decimal(str(ws1["B23"].value))
    xl_keluar = Decimal(str(ws1["B24"].value))
    xl_akhir = Decimal(str(ws1["B25"].value))

    xl_rows = []
    for r in range(6, ws2.max_row + 1):
        nom = ws2.cell(r, 5).value
        if nom is None:
            continue
        xl_rows.append({
            "no": str(int(ws2.cell(r, 1).value)),
            "date": ws2.cell(r, 2).value.strftime("%d %b %Y") if hasattr(ws2.cell(r, 2).value, "strftime") else str(ws2.cell(r, 2).value).strip(),
            "time": str(ws2.cell(r, 3).value).strip(),
            "nom": Decimal(str(nom)),
            "sal": Decimal(str(ws2.cell(r, 7).value)),
        })

    orig_rows = extract_pdf_rows(pdf_orig)
    out_rows = extract_pdf_rows(pdf_out)
    assert len(xl_rows) == len(out_rows) == len(orig_rows), f"Count mismatch: XL={len(xl_rows)}, OUT={len(out_rows)}, ORIG={len(orig_rows)}"

    # Check fonts, headers, summary box geometry & values
    with pdfplumber.open(pdf_out) as pdf:
        all_fonts = set()
        for pi, pg in enumerate(pdf.pages):
            for c in pg.chars:
                all_fonts.add(c.get("fontname", ""))
        foreign = [f for f in all_fonts if "TTInterphases" not in f]
        print(f"Fonts: {sorted(all_fonts)} | Foreign={foreign}")
        assert not foreign, f"Foreign fonts found: {foreign}"

        p1_txt = pdf.pages[0].extract_text()
        p1_words = pdf.pages[0].extract_words()
        sum_words = [w for w in p1_words if 160 <= w["top"] <= 255 and w["x0"] > 480]
        print("Summary words on Page 1:", [(w["text"], round(w["x0"], 2), round(w["x1"], 2)) for w in sum_words])

        m_awal = re.search(r"Saldo Awal/Initial Balance\s*:\s*([\d\.,]+)", p1_txt)
        m_masuk = re.search(r"Dana Masuk/Incoming Transactions\s*:\s*\+\s*([\d\.,]+)", p1_txt)
        m_keluar = re.search(r"Dana Keluar/Outgoing Transactions\s*:\s*-\s*([\d\.,]+)", p1_txt)
        m_akhir = re.search(r"Saldo Akhir/Closing Balance\s*:\s*([\d\.,]+)", p1_txt)

        p_awal = parse_id_num(m_awal.group(1))
        p_masuk = parse_id_num(m_masuk.group(1))
        p_keluar = -parse_id_num(m_keluar.group(1))
        p_akhir = parse_id_num(m_akhir.group(1))

        assert abs(p_awal - xl_awal) < Decimal("0.001"), f"Saldo Awal mismatch: PDF={p_awal} vs XL={xl_awal}"
        assert abs(p_masuk - xl_masuk) < Decimal("0.001"), f"Dana Masuk mismatch: PDF={p_masuk} vs XL={xl_masuk}"
        assert abs(p_keluar - xl_keluar) < Decimal("0.001"), f"Dana Keluar mismatch: PDF={p_keluar} vs XL={xl_keluar}"
        assert abs(p_akhir - xl_akhir) < Decimal("0.001"), f"Saldo Akhir mismatch: PDF={p_akhir} vs XL={xl_akhir}"
        print(f"Summary Header 100% EXACT MATCH: Awal={p_awal}, Masuk={p_masuk}, Keluar={p_keluar}, Akhir={p_akhir}")

        tx_pages_count = max(r["page"] for r in out_rows)
        for pi in range(tx_pages_count):
            t = pdf.pages[pi].extract_text()
            assert f"{pi+1} dari {len(pdf.pages)}" in t, f"Missing '{pi+1} dari {len(pdf.pages)}' on page {pi+1}"
            assert f"{pi+1} of {len(pdf.pages)}" in t, f"Missing '{pi+1} of {len(pdf.pages)}' on page {pi+1}"

    # Row-by-row exact comparison (ZERO offset) + geometry + Keterangan untouched
    running = xl_awal
    max_nom_dev = 0.0
    max_sal_dev = 0.0
    for i, (xr, pr, orow) in enumerate(zip(xl_rows, out_rows, orig_rows)):
        assert xr["no"] == pr["no"], f"Row {i+1} No mismatch: XL={xr['no']} vs PDF={pr['no']}"
        p_dt_lines = pr["dt"].split("\n")
        assert xr["date"] == p_dt_lines[0], f"Row {i+1} Date mismatch: XL={xr['date']} vs PDF={p_dt_lines[0]}"
        assert xr["time"] == p_dt_lines[1], f"Row {i+1} Time mismatch: XL={xr['time']} vs PDF={p_dt_lines[1]}"
        assert abs(xr["nom"] - pr["nom"]) < Decimal("0.001"), f"Row {i+1} Nom mismatch: XL={xr['nom']} vs PDF={pr['nom']}"
        assert abs(xr["sal"] - pr["sal"]) < Decimal("0.001"), f"Row {i+1} Saldo mismatch: XL={xr['sal']} vs PDF={pr['sal']}"
        running += pr["nom"]
        assert abs(running - pr["sal"]) < Decimal("0.001"), f"Row {i+1} running math error: calc={running} vs PDF={pr['sal']}"
        assert norm_text(orow["ket"]) == norm_text(pr["ket"]), f"Row {i+1} Keterangan altered! ORIG={orow['ket']!r} vs OUT={pr['ket']!r}"
        max_nom_dev = max(max_nom_dev, abs(pr["nom_x1"] - 432.0))
        max_sal_dev = max(max_sal_dev, abs(pr["sal_x1"] - 571.0))

    print(f"ALL {len(out_rows)} ROWS 100% EXACT MATCH (ZERO OFFSET, KETERANGAN UNTOUCHED)!")
    print(f"Max Nominal right-edge dev from 432.00 pt: {max_nom_dev:.3f} pt")
    print(f"Max Saldo   right-edge dev from 571.00 pt: {max_sal_dev:.3f} pt")

    # Render Pages 1, mid, and last tx page for visual verification
    doc = pdfium.PdfDocument(pdf_out)
    render_idxs = sorted(set([0, max(0, (len(doc) // 2) - 1), tx_pages_count - 1]))
    for p_idx in render_idxs:
        if p_idx < len(doc):
            bmp = doc[p_idx].render(scale=2.0)
            pil_img = bmp.to_pil()
            img_path = os.path.join(SCRATCH_DIR, f"verify_{mon_dir}_p{p_idx+1}.png")
            pil_img.save(img_path)
            print(f"Rendered visual preview: {img_path}")


if __name__ == "__main__":
    mon = sys.argv[1] if len(sys.argv) > 1 else "aug"
    audit_month(mon.lower(), mon.upper())
