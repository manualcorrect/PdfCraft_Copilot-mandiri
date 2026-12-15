"""
Transaction Syntax Rules & Grammar Models (V2 - Staging)
Derived empirically from 25 authentic Bank Mandiri reference PDFs (1,139 transactions).
Includes explicit bank/biller dictionaries, multi-line rules, and configurable remark_mode.
"""

import re
from enum import Enum
from typing import List, Optional, Tuple


class TransactionCategory(Enum):
    PAYROLL_CORPORATE = "PAYROLL_CORPORATE"
    BI_FAST = "BI_FAST"
    MANDIRI_INHOUSE = "MANDIRI_INHOUSE"
    ATM_WITHDRAWAL = "ATM_WITHDRAWAL"
    QRIS_PAYMENT = "QRIS_PAYMENT"
    ECOMMERCE = "ECOMMERCE"
    EWALLET_BILLER = "EWALLET_BILLER"
    BANK_FEES_ADMIN = "BANK_FEES_ADMIN"
    GENERAL_TRANSFER = "GENERAL_TRANSFER"


# Explicit bank names observed in authentic BI Fast Line 2 (sorted longest-first)
BI_FAST_BANKS = sorted(
    [
        "BANK SYARIAH INDONESIA",
        "BPD JABAR DAN BANTEN",
        "BANK ALADIN SYARIAH",
        "BANK DIGITAL BCA",
        "SEABANK INDONESIA",
        "BANK CIMB NIAGA",
        "BANK KEB HANA",
        "BANK MANDIRI",
        "BANK DANAMON",
        "BANK PERMATA",
        "BANK CIMB",
        "BANK JAGO",
        "BANK BNI",
        "BANK BRI",
        "BANK BCA",
        "PERMATA",
        "DANAMON",
        "OCBC",
        "BTN",
        "BSI",
        "BCA",
        "BRI",
        "BNI",
    ],
    key=len,
    reverse=True,
)

# Explicit billers, e-wallets, and VA aggregators observed in authentic references
EWALLET_BILLER_NAMES = sorted(
    [
        "BPJS Kesehatan Keluarga",
        "Doku VA Aggregator",
        "Finnet Indonesia, PT",
        "Yayasan Sasmita Jaya",
        "Telkomsel Prepaid",
        "Paket data axis",
        "XL/AXIS Prepaid",
        "PBB Jabar Banten",
        "GoPay Customer",
        "MEDIA INDONUSA",
        "Top-up e-money",
        "PLN Postpaid",
        "Transferpay",
        "ShopeePay",
        "Xendit 88608",
        "Instamoney",
        "Danatopup",
        "FIF Group",
        "3 Prepaid",
        "Alfagift",
        "Midtrans",
        "Duitku",
        "Faspay",
        "i.saku",
        "Gopay",
        "OVO",
        "DANA",
        "PLN",
    ],
    key=len,
    reverse=True,
)

ECOMMERCE_PLATFORMS = [
    "Shopee Indonesia",
    "Tokopedia",
    "TikTok",
    "Blibli",
    "Lazada",
]


def _is_bic_code(text: str) -> bool:
    """Checks if a remark is an official BIC code in parentheses, e.g. (CENAIDJA)."""
    return bool(re.match(r"^\([A-Z0-9]{6,12}\)$", text.strip()))


def _apply_remark_mode(
    lines: List[str],
    remark_mode: str = "keep",
    preserve_bic: bool = True,
) -> List[str]:
    """
    Applies remark handling for 4-line BI Fast / Payroll descriptions:
      - 'keep': keep Line 4 as-is
      - 'omit': drop Line 4 (3 lines) unless preserve_bic=True and Line 4 is a BIC code
      - 'dash': replace non-BIC Line 4 with '-' (4 lines)
    """
    if len(lines) < 4:
        return lines
    remark = lines[3].strip()
    if preserve_bic and _is_bic_code(remark):
        return lines
    if remark_mode == "omit":
        return lines[:3]
    if remark_mode == "dash":
        return [lines[0], lines[1], lines[2], "-"]
    return lines


class TransactionSyntaxRuleV2:
    """V2 parsing and formatting rules with multi-word bank/biller support."""

    @staticmethod
    def identify_category(text: str) -> TransactionCategory:
        """Determines transaction category cleanly from raw description text."""
        clean = " ".join(text.split())
        upper = clean.upper()

        if (
            "PT BENDI NASHA NIAGA INDUSTRI" in upper
            or "GAJI" in upper
            or "UPAH" in upper
            or clean.startswith("Pengkreditan gaji")
        ):
            return TransactionCategory.PAYROLL_CORPORATE

        if any(clean.lower().startswith(f) for f in ("biaya", "bunga", "pajak")):
            return TransactionCategory.BANK_FEES_ADMIN

        if re.search(r"Transfer\s+BI\s*Fast", clean, re.IGNORECASE):
            return TransactionCategory.BI_FAST

        if re.search(r"Transfer\s+(?:QR\s+)?(?:dari|ke|antar)\s+(?:BANK\s+)?MANDIRI", clean, re.IGNORECASE):
            return TransactionCategory.MANDIRI_INHOUSE

        if "Penarikan tunai" in clean:
            return TransactionCategory.ATM_WITHDRAWAL

        if "Pembayaran QR" in clean:
            return TransactionCategory.QRIS_PAYMENT

        if any(p.lower() in clean.lower() for p in ECOMMERCE_PLATFORMS):
            return TransactionCategory.ECOMMERCE

        if any(b.lower() in clean.lower() for b in EWALLET_BILLER_NAMES):
            return TransactionCategory.EWALLET_BILLER

        return TransactionCategory.GENERAL_TRANSFER

    @staticmethod
    def format_payroll_corporate(
        text: str,
        remark_mode: str = "keep",
        preserve_bic: bool = True,
    ) -> List[str]:
        clean = " ".join(text.split())

        if clean.lower().startswith("pengkreditan gaji"):
            m = re.match(r"^(Pengkreditan\s+gaji)\s+(.*)$", clean, re.IGNORECASE)
            if m:
                return ["Pengkreditan gaji", m.group(2).strip()]
            return [clean]

        # Handle BI Fast payroll formatting
        if re.search(r"Transfer\s+BI\s*Fast", clean, re.IGNORECASE):
            lines = TransactionSyntaxRuleV2.format_bi_fast(
                clean, remark_mode=remark_mode, preserve_bic=preserve_bic
            )
            return lines

        # Fallback if newline-separated
        parts = [p.strip() for p in text.split("\n") if p.strip()]
        return parts[:4] if parts else [clean]

    @staticmethod
    def format_bi_fast(
        text: str,
        remark_mode: str = "keep",
        preserve_bic: bool = True,
    ) -> List[str]:
        """
        Formats BI Fast transactions:
          Line 1: Transfer BI Fast
          Line 2: Dari/Ke [BANK_NAME] (or just Dari/Ke if no bank name)
          Line 3: [NAME] [ACCOUNT_NUMBER]
          Line 4 (Optional): [REMARK / BIC]
        """
        clean = " ".join(text.split())
        m_hdr = re.match(r"^(Transfer\s+BI\s*Fast)\s+(Dari|Ke)\b\s*(.*)$", clean, re.IGNORECASE)
        if not m_hdr:
            parts = [p.strip() for p in text.split("\n") if p.strip()]
            return parts[:4] if parts else [clean]

        line1 = "Transfer BI Fast" if "fast" in m_hdr.group(1).lower() else m_hdr.group(1)
        # Preserve original 'Transfer BI FAST' if explicitly uppercase in input
        if "BI FAST" in m_hdr.group(1):
            line1 = "Transfer BI FAST"
        dir_word = "Dari" if m_hdr.group(2).lower() == "dari" else "Ke"
        rest = m_hdr.group(3).strip()

        # Match explicit multi-word bank name at start of rest
        bank_name = ""
        for b in BI_FAST_BANKS:
            m_b = re.match(rf"^({re.escape(b)})\b\s*(.*)$", rest, re.IGNORECASE)
            if m_b:
                matched_bank = m_b.group(1).strip()
                # Normalize common casing
                if matched_bank.upper() in {"BCA", "BRI", "BNI", "BTN", "BSI", "OCBC"}:
                    bank_name = matched_bank.upper()
                else:
                    bank_name = matched_bank.upper()
                rest = m_b.group(2).strip()
                break

        line2 = f"{dir_word} {bank_name}".strip()

        # Separate Line 3 ([NAME] [DIGITS]) and optional Line 4 ([REMARK])
        m_acc = re.search(r"^(.*?\s+\d{6,20})\s+(.+)$", rest)
        if m_acc:
            line3 = m_acc.group(1).strip()
            remark = m_acc.group(2).strip()
            lines = [line1, line2, line3, remark]
        else:
            lines = [line1, line2, rest] if rest else [line1, line2]

        return _apply_remark_mode(lines, remark_mode=remark_mode, preserve_bic=preserve_bic)

    @staticmethod
    def format_mandiri_inhouse(text: str) -> List[str]:
        """
        Handles:
          1. Transfer antar Mandiri (4-line disbursement/payroll with Transfer Fee)
          2. Transfer QR dari/ke BANK MANDIRI (3 lines: header / name / No. Ref. ...)
          3. Transfer dari/ke BANK MANDIRI (2 or 3 lines: header / name+acct / optional remark)
        """
        clean = " ".join(text.split())

        # 1. Transfer QR dari/ke BANK MANDIRI
        m_qr = re.match(
            r"^(Transfer\s+QR\s+(?:dari|ke)\s+BANK\s+MANDIRI)\s+(.*?)\s+(No\.\s*Ref\.\s*\S+)$",
            clean,
            re.IGNORECASE,
        )
        if m_qr:
            return [m_qr.group(1).strip(), m_qr.group(2).strip(), m_qr.group(3).strip()]

        # 2. Transfer antar Mandiri (4-line pattern with DARI ... and Transfer Fee)
        if clean.lower().startswith("transfer antar mandiri"):
            m_fee = re.match(
                r"^(Transfer\s+antar\s+Mandiri)\s+(DARI\s+.+?)\s+(Transfer\s+Fee(?:\s+\S+)?)$",
                clean,
                re.IGNORECASE,
            )
            if m_fee:
                mid = m_fee.group(2).strip()
                fee_line = m_fee.group(3).strip()
                # Split mid into Line 2 (DARI <SENDER>) and Line 3 (<DETAIL/ID>)
                # Check known detail markers first
                m_det = re.match(
                    r"^(DARI\s+.+?)\s+((?:DTL\s*-|UL\s+|UP\s+|-[A-Za-z0-9]+|DANA\d+|GoPay\s+Bank\s+Transfer|\d{12,}).*)$",
                    mid,
                )
                if m_det:
                    return [m_fee.group(1).strip(), m_det.group(1).strip(), m_det.group(2).strip(), fee_line]
                # Fallback if newline separated
                parts = [p.strip() for p in text.split("\n") if p.strip()]
                if len(parts) >= 3:
                    return parts[:4]
                return [m_fee.group(1).strip(), mid, fee_line]

        # 3. Standard Transfer dari/ke BANK MANDIRI
        m_std = re.match(
            r"^(Transfer\s+(?:dari|ke|antar)\s+(?:BANK\s+)?MANDIRI)\s+(.*)$",
            clean,
            re.IGNORECASE,
        )
        if m_std:
            hdr_raw = m_std.group(1).strip()
            if "antar mandiri" in hdr_raw.lower():
                hdr = "Transfer antar Mandiri"
            elif "dari" in hdr_raw.lower():
                hdr = "Transfer dari BANK MANDIRI"
            else:
                hdr = "Transfer ke BANK MANDIRI"

            rest = m_std.group(2).strip()
            # Check if there's a trailing remark after the 10-16 digit account number
            m_rem = re.match(r"^(.*?\s+\d{10,16})\s+(.+)$", rest)
            if m_rem:
                return [hdr, m_rem.group(1).strip(), m_rem.group(2).strip()]
            return [hdr, rest]

        parts = [p.strip() for p in text.split("\n") if p.strip()]
        return parts[:4] if parts else [clean]

    @staticmethod
    def format_atm_withdrawal(text: str) -> List[str]:
        clean = " ".join(text.split())
        if "tanpa kartu" in clean.lower():
            m = re.search(r"(Penarikan\s+tunai\s+tanpa\s+kartu)\s+(Di\s+ATM\s+.*?)\s+(\d{10,13})$", clean, re.IGNORECASE)
            if m:
                return [m.group(1).strip(), m.group(2).strip(), m.group(3).strip()]
            parts = [p.strip() for p in text.split("\n") if p.strip()]
            if len(parts) >= 2:
                return parts[:3]

        m = re.search(r"(Penarikan\s+tunai\s+di\s+ATM(?:\s+Merah\s+Putih)?)\s+(.*)", clean, re.IGNORECASE)
        if m:
            return [m.group(1).strip(), m.group(2).strip()]

        parts = [p.strip() for p in text.split("\n") if p.strip()]
        return parts[:2] if len(parts) >= 2 else [clean]

    @staticmethod
    def format_qris_payment(text: str) -> List[str]:
        clean = " ".join(text.split())
        m = re.search(r"(Pembayaran\s+QR)\s+(ke\s+.*?)\s+(\d{10,16})$", clean, re.IGNORECASE)
        if m:
            return [m.group(1).strip(), m.group(2).strip(), m.group(3).strip()]
        parts = [p.strip() for p in text.split("\n") if p.strip()]
        if len(parts) in (2, 3):
            return parts
        return [clean]

    @staticmethod
    def format_ecommerce(text: str) -> List[str]:
        clean = " ".join(text.split())
        m = re.search(
            r"(Pembayaran\s+(?:Shopee Indonesia|Tokopedia|TikTok|Blibli|Lazada))\s+(.*)",
            clean,
            re.IGNORECASE,
        )
        if m:
            return [m.group(1).strip(), m.group(2).strip()]
        parts = [p.strip() for p in text.split("\n") if p.strip()]
        return parts[:2] if len(parts) >= 2 else [clean]

    @staticmethod
    def format_ewallet_biller(text: str) -> List[str]:
        """Formats multi-word biller/e-wallet/VA descriptions into 2 lines."""
        clean = " ".join(text.split())

        # Match explicit multi-word biller names first
        for b in EWALLET_BILLER_NAMES:
            if b.lower().startswith("top-up"):
                m = re.match(rf"^({re.escape(b)})\s+(\S+)$", clean, re.IGNORECASE)
            else:
                m = re.match(rf"^(Pembayaran\s+{re.escape(b)})\s+(\S+)$", clean, re.IGNORECASE)
            if m:
                return [m.group(1).strip(), m.group(2).strip()]

        # Generic 2-line Pembayaran <Biller...> <Digits>
        m_gen = re.match(r"^(Pembayaran\s+.+?)\s+(\d{8,20})$", clean, re.IGNORECASE)
        if m_gen:
            return [m_gen.group(1).strip(), m_gen.group(2).strip()]

        # Check Transfer ke Bank lain with IDANA/biller ref
        m_other = re.match(r"^(Transfer\s+(?:dari|ke)\s+Bank\s+lain)\s+(.+?)\s+(\d{10,20})$", clean, re.IGNORECASE)
        if m_other:
            return [m_other.group(1).strip(), m_other.group(2).strip(), m_other.group(3).strip()]

        parts = [p.strip() for p in text.split("\n") if p.strip()]
        return parts[:4] if len(parts) >= 2 else [clean]

    @staticmethod
    def format_bank_fees(text: str) -> List[str]:
        """Formats 1-line, 2-line, and 3-line bank fees and admin charges."""
        clean = " ".join(text.split())

        # 3-line Biller Fee: Biaya transaksi bank / Pembayaran <Multi-word Biller> / <Ref>
        m_biller = re.match(r"^(Biaya\s+transaksi\s+bank)\s+(Pembayaran\s+.+?)\s+(\d{8,22})$", clean, re.IGNORECASE)
        if m_biller:
            return [m_biller.group(1).strip(), m_biller.group(2).strip(), m_biller.group(3).strip()]

        # 2-line Payment Fee: Biaya pembayaran <Biller> / <Ref>
        m_pay_fee = re.match(r"^(Biaya\s+pembayaran\s+.+?)\s+(\d{8,20})$", clean, re.IGNORECASE)
        if m_pay_fee:
            return [m_pay_fee.group(1).strip(), m_pay_fee.group(2).strip()]

        # 2-line ATM Card Replacement Fee
        m_card = re.match(r"^(Biaya\s+penggantian\s+kartu\s+ATM)\s+(Bank\s+Mandiri.*)$", clean, re.IGNORECASE)
        if m_card:
            return [m_card.group(1).strip(), m_card.group(2).strip()]

        # 1-line standard fees (Biaya administrasi rekening, Biaya transfer BI Fast, Biaya saldo minimum, etc.)
        parts = [p.strip() for p in text.split("\n") if p.strip()]
        if len(parts) >= 2:
            return parts[:3]
        return [clean]

    @staticmethod
    def format_general_transfer(text: str) -> List[str]:
        """Handles EDC transactions, Transfer QR to other banks, and inter-bank non-BI-Fast transfers."""
        clean = " ".join(text.split())

        # 1. Transaksi di EDC (2 lines)
        m_edc = re.match(r"^(Transaksi\s+di\s+EDC)\s+(.+)$", clean, re.IGNORECASE)
        if m_edc:
            return [m_edc.group(1).strip(), m_edc.group(2).strip()]

        # 2. Transfer QR ke/dari Bank <X> (3 lines)
        m_qr = re.match(
            r"^(Transfer\s+QR\s+(?:dari|ke)\s+Bank\s+[A-Za-z0-9]+)\s+(.*?)\s+(No\.\s*Ref\.\s*\S+)$",
            clean,
            re.IGNORECASE,
        )
        if m_qr:
            return [m_qr.group(1).strip(), m_qr.group(2).strip(), m_qr.group(3).strip()]

        # 3. Transfer dari/ke Bank lain (2 or 3 lines)
        m_lain = re.match(r"^(Transfer\s+(?:dari|ke)\s+Bank\s+lain)\s+(.+)$", clean, re.IGNORECASE)
        if m_lain:
            return [m_lain.group(1).strip(), m_lain.group(2).strip()]

        # 4. Generic Pembayaran <Biller> <Digits>
        m_pay = re.match(r"^(Pembayaran\s+.+?)\s+(\d{8,20})$", clean, re.IGNORECASE)
        if m_pay:
            return [m_pay.group(1).strip(), m_pay.group(2).strip()]

        parts = [p.strip() for p in text.split("\n") if p.strip()]
        return parts[:4] if parts else [clean]
