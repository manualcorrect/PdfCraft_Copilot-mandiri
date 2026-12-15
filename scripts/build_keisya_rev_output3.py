"""
Build REK_KEISYA_SEP_OUTPUT_3.pdf and REK_KEISYA_OKT_OUTPUT_3.pdf
in E:\\New folder\\rekening\\new\\Keisya update nov\\rev\\{sep,okt}

Applies user-requested Keterangan changes on SEP (No. 19, 26, 49) and OKT
(No. 30, 37, 38, 69, 70) plus OKT Excel-reconciled numeric updates
(Header Dana Keluar -8.500.550,00, Saldo Akhir 12.656.881,00,
Row 69 -100.000,00 / 12.661.881,00, Row 70 -5.000,00 / 12.656.881,00).
"""

import os
import re
import sys
import zlib
import pdfplumber
import pypdfium2 as pdfium

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from pdfcraft_client import PdfCraftClient
from financial_audit_validator import audit_pdf_vs_excel_zero_offset

REV_BASE = r"E:\New folder\rekening\new\Keisya update nov\rev"
SCRATCH_DIR = r"C:\Users\Wisnu\.gemini\antigravity\brain\2819dd87-a8f1-4b94-b069-000a96fc348b\scratch"

SEP_UPDATES = {
    19: "Transfer BI Fast\nDari BCA\nMULYATI 2452705525\n-",
    26: "Transfer BI Fast\nKe BCA\nHARDIMAN 5411321917\n-",
    49: "Transfer ke BANK MANDIRI\nSAHRONI 1630007663340",
}

OKT_UPDATES = {
    30: "Transfer BI Fast\nDari BANK KEB HANA\nDEBORA DIAN FITRESIA 19164709001\n-",
    37: "Transfer dari BANK MANDIRI\nDAULAT R SIMANULLANG 1630009793038",
    38: "Transfer dari BANK MANDIRI\nIRAS TIUR MARIA 9000002688266",
    69: "Pembayaran QR\nke CHATIME RUKO SERANG AHM\n604613245025",
    70: "Biaya administrasi rekening",
}


def encode_u16_lit(s: str) -> bytes:
    out = bytearray()
    for b in s.encode("utf-16-be"):
        if b in (ord("("), ord(")"), ord("\\")):
            out.extend(b"\\" + bytes([b]))
        else:
            out.append(b)
    return bytes(out)


def encode_u16_hex(s: str) -> bytes:
    return "".join(f"{ord(c):04X}" for c in s).encode("ascii")


def rebuild_xref_clean(pdf_bytes: bytes) -> bytes:
    # Check classic xref first
    xref_pos = pdf_bytes.rfind(b"\nxref\n")
    if xref_pos == -1:
        xref_pos = pdf_bytes.rfind(b"\r\nxref\r\n")
    if xref_pos != -1:
        trailer_pos = pdf_bytes.find(b"trailer", xref_pos)
        startxref_pos = pdf_bytes.find(b"startxref", trailer_pos)
        trailer_part = pdf_bytes[trailer_pos:startxref_pos]
        offsets = {
            int(m.group(1)): m.start()
            for m in re.finditer(rb"(?m)^(\d+)\s+0\s+obj\b", pdf_bytes[:xref_pos])
        }
        max_id = max(offsets.keys())
        lines = [b"xref", f"0 {max_id + 1}".encode("ascii"), b"0000000000 65535 f "]
        for i in range(1, max_id + 1):
            lines.append(
                f"{offsets[i]:010d} 00000 n ".encode("ascii") if i in offsets else b"0000000000 65535 f "
            )
        new_xref_offset = xref_pos + 1
        return pdf_bytes[:new_xref_offset] + b"\n".join(lines) + b"\n" + trailer_part + f"startxref\n{new_xref_offset}\n%%EOF\n".encode("ascii")

    # Handle /Type /XRef compressed XRef stream
    matches = list(re.finditer(rb"(?m)^(\d+)\s+0\s+obj\s*<<(.*?)>>\s*stream\r?\n(.*?)\r?\nendstream\s*endobj", pdf_bytes, re.S))
    xref_match = None
    for m in reversed(matches):
        if b"/Type" in m.group(2) and b"/XRef" in m.group(2):
            xref_match = m
            break
    assert xref_match is not None, "No classic xref or /Type /XRef stream found"

    xref_oid = int(xref_match.group(1))
    xref_dict = xref_match.group(2)
    old_decomp = zlib.decompress(xref_match.group(3))

    mw = re.search(rb"/W\s*\[\s*(\d+)\s+(\d+)\s+(\d+)\s*\]", xref_dict)
    w = [int(mw.group(1)), int(mw.group(2)), int(mw.group(3))]
    msize = re.search(rb"/Size\s+(\d+)", xref_dict)
    size = int(msize.group(1))

    has_pred12 = b"/Predictor 12" in xref_dict or b"/Predictor" in xref_dict
    cols = sum(w)
    stride = cols + (1 if has_pred12 else 0)
    assert len(old_decomp) == size * stride, f"Unexpected xref len {len(old_decomp)} vs {size}*{stride}"

    rows = []
    prev = bytearray(cols)
    for i in range(size):
        rb_row = old_decomp[i * stride : (i + 1) * stride]
        if has_pred12:
            ft = rb_row[0]
            curr = bytearray(rb_row[1:])
            if ft == 2:
                for c in range(cols):
                    curr[c] = (curr[c] + prev[c]) % 256
            prev = curr
        else:
            curr = bytearray(rb_row)
        f0 = int.from_bytes(curr[0 : w[0]], "big")
        f1 = int.from_bytes(curr[w[0] : w[0] + w[1]], "big")
        f2 = int.from_bytes(curr[w[0] + w[1] : cols], "big")
        rows.append([f0, f1, f2])

    before_xref = pdf_bytes[: xref_match.start()]
    new_offsets = {
        int(m.group(1)): m.start()
        for m in re.finditer(rb"(?m)^(\d+)\s+0\s+obj\b", before_xref)
    }
    for oid, off in new_offsets.items():
        if oid < size:
            rows[oid] = [1, off, 0]

    new_xref_offset = len(before_xref)
    if xref_oid < size:
        rows[xref_oid] = [1, new_xref_offset, 0]

    # Use 4-byte offset field [1, 4, 2] without predictor so offsets > 65535 never overflow
    out_raw = bytearray()
    for f0, f1, f2 in rows:
        out_raw.extend(f0.to_bytes(1, "big"))
        out_raw.extend(f1.to_bytes(4, "big"))
        out_raw.extend(f2.to_bytes(2, "big"))
    comp_xref = zlib.compress(bytes(out_raw), 9)

    new_dict = re.sub(rb"/DecodeParms\s*<<.*?>>", b"", xref_dict, flags=re.S)
    new_dict = re.sub(rb"/W\s*\[\s*\d+\s+\d+\s+\d+\s*\]", b"/W [1 4 2]", new_dict)
    new_dict = re.sub(rb"/Length\s+\d+", f"/Length {len(comp_xref)}".encode("ascii"), new_dict)
    # Strip stale /Index only if absent or keep as-is
    xref_obj = (
        f"{xref_oid} 0 obj\n<<".encode("ascii")
        + new_dict
        + b">>\nstream\n"
        + comp_xref
        + b"\nendstream\nendobj\nstartxref\n"
        + f"{new_xref_offset}\n%%EOF\n".encode("ascii")
    )
    return before_xref + xref_obj


def patch_pdf_streams(pdf_path: str, stream_patch_fn):
    raw = open(pdf_path, "rb").read()

    def _patch_obj(m):
        hdr, body = m.group(1), m.group(2)
        sm = re.search(rb"(.*?<<.*?/Length\s+)(\d+)(.*?>>\s*stream\r?\n)(.*?)(\r?\nendstream.*)", body, re.S)
        if not sm:
            return m.group(0)
        pre_len, _, mid_hdr, strm, post = sm.groups()
        try:
            dec = zlib.decompress(strm)
        except Exception:
            dec = strm
        new_dec = stream_patch_fn(dec)
        if new_dec is not None and new_dec != dec:
            comp2 = zlib.compress(new_dec)
            return hdr + pre_len + str(len(comp2)).encode("ascii") + mid_hdr + comp2 + post
        return m.group(0)

    new_raw = re.sub(rb"(\b\d+\s+0\s+obj\b)(.*?endobj)", _patch_obj, raw, flags=re.S)
    new_raw = rebuild_xref_clean(new_raw)
    with open(pdf_path, "wb") as f:
        f.write(new_raw)


def edit_desc_row(client: PdfCraftClient, doc_id: int, pno: int, rno: int, new_text: str, label: str):
    paras = client.get_paragraphs(doc_id, page=pno)
    min_top = 320 if pno == 1 else 195
    anchor_y = None
    for pr in paras:
        txt = pr.get("text", "").strip()
        m = re.match(r"^(\d+)\s+", txt)
        if m and int(m.group(1)) == rno and pr["rect"][0] < 35 and pr["rect"][1] >= min_top:
            anchor_y = pr["rect"][1]
            break
    assert anchor_y is not None, f"{label} No.{rno} anchor not found on page {pno}"

    desc_paras = sorted(
        [p for p in paras if 115 <= p["rect"][0] <= 320 and abs(p["rect"][1] - anchor_y) <= 22],
        key=lambda x: x["rect"][1],
    )
    assert len(desc_paras) == 1, f"{label} No.{rno}: expected 1 desc para, got {len(desc_paras)}"
    dp = desc_paras[0]
    pid = dp["paragraph"]
    orig_x0 = dp["rect"][0]
    num_lines = len(new_text.split("\n"))
    target_top = anchor_y - 5.0 * (num_lines - 1)

    client.edit_text(doc_id, page=pno, paragraph=pid, text=new_text, width=260.0)
    after_paras = client.get_paragraphs(doc_id, page=pno)
    row_descs = sorted(
        [p for p in after_paras if 115 <= p["rect"][0] <= 320 and abs(p["rect"][1] - anchor_y) <= 22],
        key=lambda x: x["rect"][1],
    )
    assert row_descs, f"{label} No.{rno} missing after edit"
    actual_top = min(p["rect"][1] for p in row_descs)
    dy_pdf = actual_top - target_top  # PdfCraft dy is bottom-up (+ moves UP, - moves DOWN)
    for p in row_descs:
        dx = orig_x0 - p["rect"][0]
        if abs(dx) > 0.05 or abs(dy_pdf) > 0.05:
            client.edit_text(
                doc_id,
                page=pno,
                paragraph=p["paragraph"],
                dx=dx if abs(dx) > 0.05 else None,
                dy=dy_pdf if abs(dy_pdf) > 0.05 else None,
            )

    final_paras = client.get_paragraphs(doc_id, page=pno)
    final_descs = sorted(
        [p for p in final_paras if 115 <= p["rect"][0] <= 320 and abs(p["rect"][1] - anchor_y) <= 22],
        key=lambda x: x["rect"][1],
    )
    max_x1 = max(p["rect"][2] for p in final_descs)
    assert max_x1 < 368.0, f"{label} No.{rno} overflow right edge: {max_x1}"
    print(
        f"  [{label}] p{pno} No.{rno}: top={min(p['rect'][1] for p in final_descs):.2f} (exp {target_top:.2f}), "
        f"max_x1={max_x1:.2f}, text={' | '.join(p['text'] for p in final_descs)!r}"
    )


def build_sep_output3():
    folder = os.path.join(REV_BASE, "sep")
    in_pdf = os.path.join(folder, "REK_KEISYA_SEP_OUTPUT_2.pdf")
    out_pdf = os.path.join(folder, "REK_KEISYA_SEP_OUTPUT_3.pdf")
    xls_path = os.path.join(folder, "Template_Mutasi_SEP.xlsx")

    print("\n=== BUILDING REK_KEISYA_SEP_OUTPUT_3.pdf ===")
    with PdfCraftClient() as client:
        doc_id = client.doc_open(in_pdf)
        edit_desc_row(client, doc_id, 2, 19, SEP_UPDATES[19], "SEP")
        edit_desc_row(client, doc_id, 3, 26, SEP_UPDATES[26], "SEP")
        edit_desc_row(client, doc_id, 5, 49, SEP_UPDATES[49], "SEP")
        client.doc_save(doc_id, path=out_pdf, full=True)
        client.doc_close(doc_id, discard_changes=False)

    # Fix PdfCraft single-char wrap overlap on SEP No. 49 ("SAHRONI 163000766334" + wrapped "0" onto x=0)
    old_part = (
        b"99.993 Tz\n0 TL\n0 Ts\n0.101961 0.101961 0.101961 rg\n1 0 0 1 0 -10 Tm\n<"
        + encode_u16_hex("SAHRONI 163000766334")
        + b"> Tj\nET\nQ\nq\n/R49 gs\n1 w\nq\n1 0 0 1 -90.88 0 cm\nBT\n/R1 8 Tf\n0 Tc\n0 Tw\n100 Tz\n0 TL\n0 Ts\n"
        b"0.101961 0.101961 0.101961 rg\n1 0 0 1 90.8764 -10 Tm\n<0030> Tj\nET\nQ"
    )
    new_part = (
        b"100 Tz\n0 TL\n0 Ts\n0.101961 0.101961 0.101961 rg\n1 0 0 1 0 -10 Tm\n<"
        + encode_u16_hex("SAHRONI 1630007663340")
        + b"> Tj\nET\nQ"
    )
    sep_patched = False

    def _fix_sep(dec: bytes):
        nonlocal sep_patched
        if old_part in dec:
            sep_patched = True
            return dec.replace(old_part, new_part, 1)
        return None

    patch_pdf_streams(out_pdf, _fix_sep)
    assert sep_patched, "Did not find expected SAHRONI wrap block in SEP OUTPUT_3"
    print("  Fixed No. 49 trailing '0' cleanly onto SAHRONI line 2!")

    audit = audit_pdf_vs_excel_zero_offset(xls_path, out_pdf)
    print("  SEP Zero-offset audit:", audit)
    assert audit.get("rows_verified") == 50
    verify_all("sep", out_pdf, SEP_UPDATES, [2, 3, 5])


def build_okt_output3():
    folder = os.path.join(REV_BASE, "okt")
    in_pdf = os.path.join(folder, "REK_KEISYA_OKT_OUTPUT_2.pdf")
    out_pdf = os.path.join(folder, "REK_KEISYA_OKT_OUTPUT_3.pdf")
    xls_path = os.path.join(folder, "Template_Mutasi_OKT_OUTPUT_3.xlsx")

    print("\n=== BUILDING REK_KEISYA_OKT_OUTPUT_3.pdf ===")
    with PdfCraftClient() as client:
        doc_id = client.doc_open(in_pdf)
        edit_desc_row(client, doc_id, 3, 30, OKT_UPDATES[30], "OKT")
        edit_desc_row(client, doc_id, 4, 37, OKT_UPDATES[37], "OKT")
        edit_desc_row(client, doc_id, 4, 38, OKT_UPDATES[38], "OKT")
        edit_desc_row(client, doc_id, 6, 69, OKT_UPDATES[69], "OKT")
        edit_desc_row(client, doc_id, 6, 70, OKT_UPDATES[70], "OKT")
        client.doc_save(doc_id, path=out_pdf, full=True)
        client.doc_close(doc_id, discard_changes=False)

    # Patch Page 1 Summary (Dana Keluar, Saldo Akhir) + Page 6 Row 69 & Row 70 Nominals and Saldos directly
    # Exact Bold R2 widths: target right edge Header=567.00, Nominal=432.00, Saldo=571.00
    old_dk = b"1 0 0 1 510.81 621 Tm\n/R2 8 Tf\n0.10196 0.10196 0.10196 rg\n<" + encode_u16_hex("- 8.446.550,00") + b"> Tj"
    new_dk = b"1 0 0 1 509.73 621 Tm\n/R2 8 Tf\n0.10196 0.10196 0.10196 rg\n<" + encode_u16_hex("- 8.500.550,00") + b"> Tj"

    old_sa = b"1 0 0 1 516.68 597 Tm\n/R2 8 Tf\n0.07451 0.29412 0.72941 rg\n<" + encode_u16_hex("12.710.881,00") + b"> Tj"
    new_sa = b"1 0 0 1 515.00 597 Tm\n/R2 8 Tf\n0.07451 0.29412 0.72941 rg\n<" + encode_u16_hex("12.656.881,00") + b"> Tj"

    old_69_sal = b"[ -61210(" + encode_u16_lit("12.760.881,00") + b")]TJ"
    new_69_sal = b"[ -61425(" + encode_u16_lit("12.661.881,00") + b")]TJ"
    old_69_nom = b"q 1 0 0 1 394.72 148 cm BT 0.101961 0.101961 0.101961 rg/R2 8 Tf/R89 gs(" + encode_u16_lit("-1.000,00") + b") Tj ET Q"
    new_69_nom = b"q 1 0 0 1 383.86 148 cm BT 0.101961 0.101961 0.101961 rg/R2 8 Tf/R89 gs(" + encode_u16_lit("-100.000,00") + b") Tj ET Q"

    old_70_sal = b"[ -61400(" + encode_u16_lit("12.710.881,00") + b")]TJ"
    new_70_sal = b"[ -61190(" + encode_u16_lit("12.656.881,00") + b")]TJ"
    old_70_nom = b"q 1 0 0 1 387.6 102 cm BT 0.101961 0.101961 0.101961 rg/R2 8 Tf/R94 gs(" + encode_u16_lit("-50.000,0") + b") Tj[ -1(" + encode_u16_lit("0") + b")]TJ ET Q"
    new_70_nom = b"q 1 0 0 1 393.06 102 cm BT 0.101961 0.101961 0.101961 rg/R2 8 Tf/R94 gs(" + encode_u16_lit("-5.000,00") + b") Tj ET Q"

    old_38_wrap = (
        b"<" + encode_u16_hex("Transfer dari BANK MANDIRI IRAS") + b"> Tj\n/PCSoft <</N 1>> BDC\nEMC\n0 -10 Td\n<"
        + encode_u16_hex("TIUR MARIA 9000002688266") + b"> Tj"
    )
    new_38_wrap = (
        b"<" + encode_u16_hex("Transfer dari BANK MANDIRI") + b"> Tj\n0 -10 Td\n<"
        + encode_u16_hex("IRAS TIUR MARIA 9000002688266") + b"> Tj"
    )

    hits = {"p1": False, "p4_38": False, "p6": False}

    def _fix_okt(dec: bytes):
        d = dec
        changed = False
        if old_dk in d and old_sa in d:
            d = d.replace(old_dk, new_dk, 1).replace(old_sa, new_sa, 1)
            hits["p1"] = True
            changed = True
        if old_38_wrap in d:
            d = d.replace(old_38_wrap, new_38_wrap, 1)
            hits["p4_38"] = True
            changed = True
        if old_69_sal in d and old_69_nom in d and old_70_sal in d and old_70_nom in d:
            d = (
                d.replace(old_69_sal, new_69_sal, 1)
                .replace(old_69_nom, new_69_nom, 1)
                .replace(old_70_sal, new_70_sal, 1)
                .replace(old_70_nom, new_70_nom, 1)
            )
            hits["p6"] = True
            changed = True
        return d if changed else None

    patch_pdf_streams(out_pdf, _fix_okt)
    assert all(hits.values()), f"Missing stream patch in OKT: {hits}"
    print("  Patched OKT P1 Header (- 8.500.550,00 / 12.656.881,00) + P6 Row 69 & 70 Nominals/Saldos cleanly!")

    audit = audit_pdf_vs_excel_zero_offset(xls_path, out_pdf)
    print("  OKT Zero-offset audit:", audit)
    assert audit.get("rows_verified") == 70
    verify_all("okt", out_pdf, OKT_UPDATES, [1, 3, 4, 6])


def verify_all(month_dir: str, pdf_path: str, updates: dict, preview_pages: list):
    foreign = set()
    extracted = {}
    with pdfplumber.open(pdf_path) as pdf:
        for pno, pg in enumerate(pdf.pages, start=1):
            for ch in pg.chars:
                if "TTInterphases" not in ch.get("fontname", ""):
                    foreign.add((pno, ch.get("fontname"), ch.get("text")))
            words = pg.extract_words()
            min_t = 320 if pno == 1 else 195
            twords = [w for w in words if min_t <= w["top"] <= 795]
            for nw in sorted([w for w in twords if w["x0"] < 40 and w["text"].isdigit()], key=lambda x: x["top"]):
                rno = int(nw["text"])
                if rno in updates:
                    ny = nw["top"]
                    dw = [w for w in twords if 115 <= w["x0"] <= 365 and abs(w["top"] - ny) <= 23]
                    dw.sort(key=lambda w: w["top"])
                    lines = []
                    for w in dw:
                        if not lines or abs(w["top"] - lines[-1][0]["top"]) > 3.5:
                            lines.append([w])
                        else:
                            lines[-1].append(w)
                    extracted[rno] = "\n".join(
                        " ".join(w["text"] for w in sorted(ln, key=lambda x: x["x0"]))
                        for ln in lines
                    )
    assert not foreign, f"Foreign fonts found in {pdf_path}: {foreign}"
    for rno, expected in updates.items():
        actual = extracted.get(rno, "")
        assert actual == expected, f"{month_dir} No.{rno} mismatch:\n  ACTUAL:   {actual!r}\n  EXPECTED: {expected!r}"
    print(f"  [{month_dir.upper()}] Font check PASS (0 foreign) + Keterangan line-by-line check PASS ({len(updates)}/{len(updates)})")

    pdoc = pdfium.PdfDocument(pdf_path)
    for pno in preview_pages:
        img = pdoc[pno - 1].render(scale=2.0).to_pil()
        out_png = os.path.join(SCRATCH_DIR, f"{month_dir}_output3_page{pno}.png")
        img.save(out_png)
        print(f"  Rendered preview: {out_png}")
    pdoc.close()


if __name__ == "__main__":
    build_sep_output3()
    build_okt_output3()
