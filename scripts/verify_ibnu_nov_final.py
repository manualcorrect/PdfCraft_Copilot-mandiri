"""
Comprehensive Audit & Verification Script for Ibnu Agun - November 2026
Checks REK_IBNU_NOV_OUTPUT_2.pdf and Template_Mutasi_NOV_OUTPUT_2.xlsx
for 100% geometric precision, math reconciliation, residual text, and description layout.
"""

from pathlib import Path
import re
import openpyxl
import pdfplumber

BASE_DIR = Path(r"E:\New folder\rekening\new\Ibnu Agun Update NOV\nov")
PDF_PATH = BASE_DIR / "REK_IBNU_NOV_OUTPUT_2.pdf"
XLSX_PATH = BASE_DIR / "Template_Mutasi_NOV_OUTPUT_2.xlsx"


def format_idr(num: float) -> str:
    return f"{abs(num):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def main():
    print("=================================================================")
    print("COMPREHENSIVE AUDIT: IBNU AGUN - NOVEMBER 2026")
    print("=================================================================")

    wb = openpyxl.load_workbook(XLSX_PATH, data_only=True)
    ws_hr = wb["Header & Ringkasan"]
    ws_m = wb["Tabel_Mutasi"]

    xl_txs = []
    for r in range(6, 52):
        xl_txs.append(
            {
                "no": int(ws_m.cell(r, 1).value),
                "date": ws_m.cell(r, 2).value,
                "time": ws_m.cell(r, 3).value,
                "desc": ws_m.cell(r, 4).value,
                "nom": float(ws_m.cell(r, 5).value),
                "tipe": ws_m.cell(r, 6).value,
                "saldo": float(ws_m.cell(r, 7).value),
            }
        )
    assert len(xl_txs) == 46, f"Expected 46 Excel rows, got {len(xl_txs)}"

    issues = []

    with pdfplumber.open(PDF_PATH) as pdf:
        assert len(pdf.pages) == 5, f"Expected 5 pages, got {len(pdf.pages)}"

        # 1. Summary Box on Page 1
        p1 = pdf.pages[0]
        words1 = p1.extract_words()
        sb_words = [w for w in words1 if 290 <= w["x0"] <= 575 and 165 <= w["top"] <= 245]
        print("\n--- 1. SUMMARY BOX CHECK (PAGE 1) ---")
        for w in sb_words:
            if any(w["text"].startswith(px) for px in ["5.599", "9.047", "8.135", "6.511", "+", "-"]):
                print(f"  Summary token '{w['text']:16s}' x0={w['x0']:.2f} x1={w['x1']:.2f} top={w['top']:.2f}")
                if "," in w["text"] and abs(w["x1"] - 567.00) > 1.0:
                    issues.append(f"Summary right edge off: {w['text']} x1={w['x1']:.2f} != 567.00")

        # 2. Header & Residual Check across Pages 1..4
        print("\n--- 2. HEADER, PAGE NUMBERS & RESIDUAL CHECK ---")
        forbidden = ["ROY DARWIN", "Taman Aries", "1650003584860", "Jun 2026", "09 Sep 2026", "dari8", "dari 8", "of 8", "MEI 2026"]
        for i in range(4):
            p = pdf.pages[i]
            txt = p.extract_text() or ""
            for fb in forbidden:
                if fb in txt:
                    issues.append(f"Forbidden residual '{fb}' found on Page {i + 1}")
            for expected in ["IBNU AGUN", "KCP Serang Ciceri", "01 Nov 2026 - 30 Nov 2026", "05 Dec 2026"]:
                if expected not in txt:
                    issues.append(f"Missing '{expected}' on Page {i + 1}")
            if i == 0 and "1630016072145" not in txt:
                issues.append("Missing account number 1630016072145 on Page 1")

            pn_words = [w for w in p.extract_words() if 90 <= w["top"] < 130 and w["x0"] > 500]
            pn_text = " ".join(w["text"] for w in sorted(pn_words, key=lambda x: (x["top"], x["x0"])))
            pn_x1 = max((w["x1"] for w in pn_words), default=0.0)
            print(f"  Page {i + 1} page number: '{pn_text}' (max x1={pn_x1:.2f})")
            if f"{i + 1} dari 5" not in pn_text or f"{i + 1} of 5" not in pn_text:
                issues.append(f"Page {i + 1} page numbering mismatch: {pn_text!r}")

        p5_txt = pdf.pages[4].extract_text() or ""
        assert "ini adalah batas akhir transaksi anda" in p5_txt, "Page 5 disclaimer missing"
        print("  Page 5: Disclaimer verified.")

        # 3. All 46 Transactions Check
        print("\n--- 3. ALL 46 TRANSACTIONS GEOMETRY & CONTENT CHECK ---")
        tx_counter = 0
        changed_nos = {3, 4, 16, 19, 21, 24, 37, 43, 44, 46}
        for p_idx in range(4):
            p = pdf.pages[p_idx]
            words = p.extract_words()
            min_top = 310 if p_idx == 0 else 180
            twords = [w for w in words if min_top <= w["top"] <= 780]
            wibs = sorted([w for w in twords if w["text"] == "WIB"], key=lambda x: x["top"])
            expected_rows = 10 if p_idx == 0 else 12
            assert len(wibs) == expected_rows, f"Page {p_idx + 1}: expected {expected_rows} rows, got {len(wibs)}"

            for r_i, w in enumerate(wibs):
                xl = xl_txs[tx_counter]
                tx_counter += 1
                wy = w["top"]
                base_y = (344.0 if p_idx == 0 else 228.0) + r_i * 46.0

                no_ws = [x for x in twords if abs(x["top"] - (wy - 10)) < 8 and x["x0"] < 40]
                no_s = "".join(x["text"] for x in sorted(no_ws, key=lambda a: a["x0"]))
                if no_s != str(xl["no"]):
                    issues.append(f"Tx {xl['no']}: No mismatch '{no_s}'")

                dt_ws = [x for x in twords if -15 < (x["top"] - wy) < -3 and 48 <= x["x0"] <= 115]
                dt_s = " ".join(x["text"] for x in sorted(dt_ws, key=lambda a: a["x0"]))
                if "Nov 2026" not in dt_s:
                    issues.append(f"Tx {xl['no']}: Date not Nov 2026: {dt_s!r}")

                nom_ws = [x for x in twords if abs(x["top"] - (wy - 5)) <= 12 and 360 <= x["x0"] < 460]
                nom_s = " ".join(x["text"] for x in sorted(nom_ws, key=lambda a: a["x0"]))
                nom_x1 = max((x["x1"] for x in nom_ws), default=0.0)
                exp_nom = format_idr(xl["nom"])
                if exp_nom not in nom_s:
                    issues.append(f"Tx {xl['no']}: Nominal mismatch PDF={nom_s!r} vs XL={exp_nom!r}")
                if abs(nom_x1 - 432.00) > 0.6:
                    issues.append(f"Tx {xl['no']}: Nominal x1={nom_x1:.2f} != 432.00")

                sal_ws = [x for x in twords if abs(x["top"] - (wy - 5)) <= 12 and x["x0"] >= 460]
                sal_s = " ".join(x["text"] for x in sorted(sal_ws, key=lambda a: a["x0"]))
                sal_x1 = max((x["x1"] for x in sal_ws), default=0.0)
                exp_sal = format_idr(xl["saldo"])
                if sal_s != exp_sal:
                    issues.append(f"Tx {xl['no']}: Saldo mismatch PDF={sal_s!r} vs XL={exp_sal!r}")
                if abs(sal_x1 - 571.00) > 0.6:
                    issues.append(f"Tx {xl['no']}: Saldo x1={sal_x1:.2f} != 571.00")

                dc_ws = [x for x in twords if abs(x["top"] - (wy - 5)) <= 24 and 120 <= x["x0"] < 364]
                lines_map = {}
                for x in sorted(dc_ws, key=lambda a: (round(a["top"], 1), a["x0"])):
                    placed = False
                    for ky in lines_map:
                        if abs(ky - x["top"]) < 3:
                            lines_map[ky].append(x)
                            placed = True
                            break
                    if not placed:
                        lines_map[x["top"]] = [x]
                tops = sorted(lines_map.keys())
                dc_x0 = min((x["x0"] for x in dc_ws), default=0.0)
                dc_x1 = max((x["x1"] for x in dc_ws), default=0.0)
                dc_txt = " / ".join(" ".join(w2["text"] for w2 in lines_map[k]) for k in tops)

                if abs(dc_x0 - 124.00) > 0.5:
                    issues.append(f"Tx {xl['no']}: Desc x0={dc_x0:.2f} != 124.00")
                if dc_x1 > 364.00:
                    issues.append(f"Tx {xl['no']}: Desc x1={dc_x1:.2f} > 364.00")
                for t_a, t_b in zip(tops, tops[1:]):
                    if abs((t_b - t_a) - 10.0) > 0.6:
                        issues.append(f"Tx {xl['no']}: Line spacing {t_b - t_a:.2f} != 10.00 pt")

                if xl["no"] in changed_nos:
                    print(
                        f"  [CHANGED] Tx {xl['no']:02d} P{p_idx + 1} | {dt_s} | "
                        f"nom_x1={nom_x1:.2f} sal_x1={sal_x1:.2f} desc_x=[{dc_x0:.1f}..{dc_x1:.1f}] "
                        f"tops={[round(t, 1) for t in tops]} (base={base_y:.1f}) | {dc_txt}"
                    )

        assert tx_counter == 46, f"Expected 46 PDF rows, checked {tx_counter}"

    print("\n--- 4. EXCEL HEADER SUMMARY ---")
    print(f"  B10={ws_hr['B10'].value}, B12={ws_hr['B12'].value}, B14={ws_hr['B14'].value}")
    print(f"  B22={ws_hr['B22'].value}, B23={ws_hr['B23'].value}, B24={ws_hr['B24'].value}, B25={ws_hr['B25'].value}")

    if issues:
        print(f"\nAUDIT FAILED WITH {len(issues)} ISSUE(S):")
        for iss in issues:
            print("  -", iss)
        raise SystemExit(1)
    else:
        print("\nAUDIT PASSED 100%: ZERO ISSUES ACROSS ALL 5 PAGES AND 46 TRANSACTIONS!")


if __name__ == "__main__":
    main()
