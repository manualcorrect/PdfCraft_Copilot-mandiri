"""
Build REK_KEISYA_SEP_OUTPUT_2.pdf and REK_KEISYA_OKT_OUTPUT_2.pdf
in E:\\New folder\\rekening\\new\\Keisya update nov\\rev\\{sep,okt}

Takes the already verified zero-offset OUTPUT_1.pdf files and updates ONLY
the modified Keterangan rows to match REK GAJI 0926 / 1026 KEISYA AULIA.pdf,
preserving 100% of zero-offset Excel numeric values, dates/times, row sequence,
and authentic Mandiri TTInterphases fonts (zero foreign fonts, zero tofu boxes).
"""

import os
import re
import sys
import pdfplumber
import pypdfium2 as pdfium

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from pdfcraft_client import PdfCraftClient
from financial_audit_validator import audit_pdf_vs_excel_zero_offset

REV_BASE = r"E:\New folder\rekening\new\Keisya update nov\rev"
GAJI_BASE = r"E:\New folder\rekening\PT BENDI NASHA NIAGA INDUSTRI\keisya"
SCRATCH_DIR = r"C:\Users\Wisnu\.gemini\antigravity\brain\2819dd87-a8f1-4b94-b069-000a96fc348b\scratch"

SEP_UPDATES = {
    2: "Pembayaran QR\nke Warung Madura\n603020516291",
    3: "Pembayaran QR\nke Warung Madura\n603099403717",
    6: "Transfer BI Fast\nKe BRI\nLAVENIA QUINN 385301073168534\n-",
    8: "Transfer BI Fast\nKe BCA\nKARINA AMALIA DARMAW 2452998221",
    9: "Pembayaran QR\nke Warung Madura\n603503374070",
    23: "Transfer BI Fast\nKe BCA\nDAULAT R. SIMANULLAN 5411579647\n-",
    37: "Transfer BI Fast\nDari BCA\nPT BENDI NASHA NIAGA INDUSTRI 5411078192\n(CENAIDJA)",
    45: "Transfer BI Fast\nDari BCA\nMULYATI 2452705525\n-",
    48: "Transfer BI Fast\nDari BRI\nBACHRUL ULUM 346001013270536",
}

OKT_UPDATES = {
    2: "Transfer BI Fast\nDari BRI\nBACHRUL ULUM 346001013270536\nHutang Jan",
    3: "Transfer BI Fast\nDari BCA\nBUDI SAPUTRA TANAGUN 1010570065\nMotor",
    13: "Pembayaran QR\nke Sate Hj Saleh\n604047736330",
    53: "Transfer BI Fast\nDari BCA\nPT BENDI NASHA NIAGA INDUSTRI 5411078192\n(CENAIDJA)",
    54: "Transfer BI Fast\nDari BCA\nKARINA AMALIA DARMAW 2452998221\n-",
}


def build_output2(month_dir: str, out1_name: str, out2_name: str, xlsx_name: str, ref_pdf_name: str, updates: dict, preview_pages: list):
    folder = os.path.join(REV_BASE, month_dir)
    out1_path = os.path.join(folder, out1_name)
    out2_path = os.path.join(folder, out2_name)
    xlsx_path = os.path.join(folder, xlsx_name)
    ref_path = os.path.join(GAJI_BASE, ref_pdf_name)

    print(f"\n=== BUILDING {out2_name} ===")
    with pdfplumber.open(out1_path) as pp:
        num_pages = len(pp.pages)

    with PdfCraftClient() as client:
        doc_id = client.doc_open(out1_path)
        edited = set()

        for pno in range(1, num_pages + 1):
            init_paras = client.get_paragraphs(doc_id, page=pno)
            min_top = 320 if pno == 1 else 195
            target_nos = []
            for pr in init_paras:
                txt = pr.get("text", "").strip()
                m = re.match(r"^(\d+)\s+", txt)
                if m and pr["rect"][0] < 35 and pr["rect"][1] >= min_top:
                    rno = int(m.group(1))
                    if rno in updates:
                        target_nos.append(rno)

            for rno in sorted(target_nos):
                # Re-fetch paragraphs fresh before EVERY edit because text_edit can renumber IDs!
                paras = client.get_paragraphs(doc_id, page=pno)
                anchor_y = None
                for pr in paras:
                    txt = pr.get("text", "").strip()
                    m = re.match(r"^(\d+)\s+", txt)
                    if m and int(m.group(1)) == rno and pr["rect"][0] < 35 and pr["rect"][1] >= min_top:
                        anchor_y = pr["rect"][1]
                        break
                assert anchor_y is not None, f"{month_dir} No.{rno} anchor not found on page {pno}"

                desc_paras = sorted(
                    [p for p in paras if 115 <= p["rect"][0] <= 320 and abs(p["rect"][1] - anchor_y) <= 22],
                    key=lambda x: x["rect"][1],
                )
                assert len(desc_paras) == 1, f"{month_dir} No.{rno}: expected 1 desc para, got {len(desc_paras)}"
                dp = desc_paras[0]
                pid = dp["paragraph"]
                orig_x0 = dp["rect"][0]
                new_text = updates[rno]
                num_lines = len(new_text.split("\n"))
                target_top = anchor_y - 5.0 * (num_lines - 1)

                client.edit_text(
                    doc_id,
                    page=pno,
                    paragraph=pid,
                    text=new_text,
                    width=260.0,
                )

                # Verify position across all resulting desc paragraphs for this row
                after_paras = client.get_paragraphs(doc_id, page=pno)
                row_descs = sorted(
                    [p for p in after_paras if 115 <= p["rect"][0] <= 320 and abs(p["rect"][1] - anchor_y) <= 22],
                    key=lambda x: x["rect"][1],
                )
                assert row_descs, f"{month_dir} No.{rno} disappeared after edit!"
                actual_top = min(p["rect"][1] for p in row_descs)
                dy = target_top - actual_top
                for p in row_descs:
                    dx = orig_x0 - p["rect"][0]
                    if abs(dx) > 0.05 or abs(dy) > 0.05:
                        client.edit_text(
                            doc_id,
                            page=pno,
                            paragraph=p["paragraph"],
                            dx=dx if abs(dx) > 0.05 else None,
                            dy=dy if abs(dy) > 0.05 else None,
                        )
                final_paras = client.get_paragraphs(doc_id, page=pno)
                final_descs = sorted(
                    [p for p in final_paras if 115 <= p["rect"][0] <= 320 and abs(p["rect"][1] - anchor_y) <= 22],
                    key=lambda x: x["rect"][1],
                )
                max_x1 = max(p["rect"][2] for p in final_descs)
                combined_txt = " | ".join(p["text"] for p in final_descs)
                print(
                    f"  Page {pno} No.{rno}: paras={[p['paragraph'] for p in final_descs]} "
                    f"top={min(p['rect'][1] for p in final_descs):.2f} (exp {target_top:.2f}) "
                    f"max_x1={max_x1:.2f}, text={combined_txt!r}"
                )
                assert max_x1 < 368.0, f"{month_dir} No.{rno} overflow right edge: {max_x1}"
                edited.add(rno)

        assert edited == set(updates.keys()), f"Missing edits: {set(updates.keys()) - edited}"
        client.doc_save(doc_id, path=out2_path, full=True)
        client.doc_close(doc_id, discard_changes=False)

    # 1. Zero-offset financial audit vs Excel (excel_path first, pdf_path second!)
    audit_res = audit_pdf_vs_excel_zero_offset(xlsx_path, out2_path)
    print(f"  Zero-offset Excel audit: {audit_res}")
    assert audit_res.get("rows_verified", 0) > 0, f"Excel zero-offset audit failed for {out2_path}: {audit_res}"

    # 2. Foreign font check + Keterangan parity check vs REK GAJI reference
    foreign_fonts = set()
    with pdfplumber.open(out2_path) as out_pdf, pdfplumber.open(ref_path) as ref_pdf:
        assert len(out_pdf.pages) == len(ref_pdf.pages)
        for pno, page in enumerate(out_pdf.pages, start=1):
            for ch in page.chars:
                fn = ch.get("fontname", "")
                if "TTInterphases" not in fn:
                    foreign_fonts.add((pno, fn, ch.get("text")))

        def extract_ket_by_no(pdf_obj):
            res = {}
            for pno, pg in enumerate(pdf_obj.pages, start=1):
                words = pg.extract_words()
                min_t = 320 if pno == 1 else 195
                twords = [w for w in words if min_t <= w["top"] <= 795]
                nos = [w for w in twords if w["x0"] < 40 and w["text"].isdigit()]
                for nw in sorted(nos, key=lambda x: x["top"]):
                    rno = int(nw["text"])
                    ny = nw["top"]
                    dw = [w for w in twords if 115 <= w["x0"] <= 360 and abs(w["top"] - ny) <= 23]
                    dw.sort(key=lambda w: w["top"])
                    lines = []
                    for w in dw:
                        if not lines or abs(w["top"] - lines[-1][0]["top"]) > 3.5:
                            lines.append([w])
                        else:
                            lines[-1].append(w)
                    res[rno] = [
                        " ".join(w["text"] for w in sorted(ln, key=lambda x: x["x0"]))
                        for ln in lines
                    ]
            return res

        out_k = extract_ket_by_no(out_pdf)
        ref_k = extract_ket_by_no(ref_pdf)
        assert len(out_k) == len(ref_k), f"Row count mismatch: {len(out_k)} vs {len(ref_k)}"
        mismatches = []
        for rno in sorted(out_k):
            s_out = "\n".join(out_k[rno])
            s_ref = "\n".join(ref_k[rno]).replace("101057006 5", "1010570065").replace("54 11078192", "5411078192")
            if re.sub(r"\s+", " ", s_out) != re.sub(r"\s+", " ", s_ref):
                mismatches.append((rno, s_out, s_ref))
        assert not mismatches, f"Keterangan mismatches vs {ref_pdf_name}: {mismatches}"

    assert not foreign_fonts, f"Foreign fonts detected: {foreign_fonts}"
    print(f"  Font check: PASS (0 foreign fonts)")
    print(f"  Keterangan parity vs {ref_pdf_name}: PASS ({len(out_k)}/{len(out_k)} rows match)")

    # 3. Render preview PNGs of edited pages for visual verification
    pdfium_doc = pdfium.PdfDocument(out2_path)
    for pno in preview_pages:
        pg = pdfium_doc[pno - 1]
        bmp = pg.render(scale=2.0)
        img = bmp.to_pil()
        out_png = os.path.join(SCRATCH_DIR, f"{month_dir}_output2_page{pno}.png")
        img.save(out_png)
        print(f"  Rendered preview: {out_png}")
    pdfium_doc.close()


if __name__ == "__main__":
    build_output2(
        "sep",
        "REK_KEISYA_SEP_OUTPUT_1.pdf",
        "REK_KEISYA_SEP_OUTPUT_2.pdf",
        "Template_Mutasi_SEP.xlsx",
        "REK GAJI 0926 KEISYA AULIA.pdf",
        SEP_UPDATES,
        [1, 3, 4, 5],
    )
    build_output2(
        "okt",
        "REK_KEISYA_OKT_OUTPUT_1.pdf",
        "REK_KEISYA_OKT_OUTPUT_2.pdf",
        "Template_Mutasi_OKT.xlsx",
        "REK GAJI 1026 KEISYA AULIA.pdf",
        OKT_UPDATES,
        [1, 2, 5],
    )
