"""
Description Model Engine V2 (Staging)
Adds empirical glyph-width measurement (TTInterphases-Regular 8.0pt),
configurable remark_mode ('keep' / 'omit' / 'dash'), and cross-column
consistency validation (Description vs Type CR/DB & Nominal).
"""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from .syntax_rules_v2 import TransactionCategory, TransactionSyntaxRuleV2

MODULE_DIR = Path(__file__).resolve().parent
DEFAULT_CHAR_WIDTHS_PATH = MODULE_DIR / "char_widths.json"

DESC_COL_MAX_WIDTH = 240.00   # pt (X=124.00 .. X=364.00)
EMPIRICAL_MAX_WIDTH = 195.00  # pt (25-ref observed max was 188.80 pt)
ROW_PITCH = 46.00             # pt


class DescriptionModelEngineV2:
    """V2 inference engine with width safety and consistency checks."""

    _char_widths_cache: Optional[Dict[str, float]] = None

    @classmethod
    def get_char_widths(cls) -> Dict[str, float]:
        if cls._char_widths_cache is None:
            if DEFAULT_CHAR_WIDTHS_PATH.exists():
                with open(DEFAULT_CHAR_WIDTHS_PATH, "r", encoding="utf-8") as f:
                    cls._char_widths_cache = json.load(f)
            else:
                cls._char_widths_cache = {" ": 2.08}
        return cls._char_widths_cache

    @classmethod
    def estimate_line_width(cls, line: str) -> float:
        """Estimates rendered width (pt) of a line in TTInterphases-Regular 8.0pt."""
        widths = cls.get_char_widths()
        # Fallback average glyph width for unseen chars (~4.6pt at 8pt)
        return round(sum(widths.get(ch, 4.6) for ch in line), 2)

    @classmethod
    def format(
        cls,
        raw_text: str,
        remark_mode: str = "keep",
        preserve_bic: bool = True,
    ) -> Dict[str, Any]:
        """
        Parses and formats raw description text according to V2 rules.
        `remark_mode`: 'keep' (training/reference default), 'omit' (3-line BI Fast), or 'dash' ('-').
        """
        if not raw_text or not raw_text.strip():
            return {
                "category": TransactionCategory.GENERAL_TRANSFER.value,
                "lines": [""],
                "formatted_text": "",
                "line_count": 1,
                "line_widths": [0.0],
                "max_line_width": 0.0,
                "target_top_offset": 0.0,
                "estimated_height": 8.0,
                "max_width": DESC_COL_MAX_WIDTH,
                "is_height_safe": True,
                "is_width_safe": True,
                "is_safe": True,
            }

        text = raw_text.strip()
        cat = TransactionSyntaxRuleV2.identify_category(text)

        if cat == TransactionCategory.PAYROLL_CORPORATE:
            lines = TransactionSyntaxRuleV2.format_payroll_corporate(
                text, remark_mode=remark_mode, preserve_bic=preserve_bic
            )
        elif cat == TransactionCategory.BI_FAST:
            lines = TransactionSyntaxRuleV2.format_bi_fast(
                text, remark_mode=remark_mode, preserve_bic=preserve_bic
            )
        elif cat == TransactionCategory.MANDIRI_INHOUSE:
            lines = TransactionSyntaxRuleV2.format_mandiri_inhouse(text)
        elif cat == TransactionCategory.ATM_WITHDRAWAL:
            lines = TransactionSyntaxRuleV2.format_atm_withdrawal(text)
        elif cat == TransactionCategory.QRIS_PAYMENT:
            lines = TransactionSyntaxRuleV2.format_qris_payment(text)
        elif cat == TransactionCategory.ECOMMERCE:
            lines = TransactionSyntaxRuleV2.format_ecommerce(text)
        elif cat == TransactionCategory.EWALLET_BILLER:
            lines = TransactionSyntaxRuleV2.format_ewallet_biller(text)
        elif cat == TransactionCategory.BANK_FEES_ADMIN:
            lines = TransactionSyntaxRuleV2.format_bank_fees(text)
        else:
            lines = TransactionSyntaxRuleV2.format_general_transfer(text)

        if len(lines) > 4:
            lines = lines[:4]

        line_count = len(lines)
        formatted_text = "\n".join(lines)
        line_widths = [cls.estimate_line_width(l) for l in lines]
        max_line_width = max(line_widths) if line_widths else 0.0

        if line_count == 1:
            target_top_offset = 0.00
            estimated_height = 8.00
        elif line_count == 2:
            target_top_offset = -5.00
            estimated_height = 18.00
        elif line_count == 3:
            target_top_offset = -10.00
            estimated_height = 28.00
        else:
            target_top_offset = -15.00
            estimated_height = 38.00

        is_height_safe = estimated_height <= (ROW_PITCH - 7.00)
        is_width_safe = max_line_width <= DESC_COL_MAX_WIDTH
        is_safe = is_height_safe and is_width_safe

        return {
            "category": cat.value,
            "lines": lines,
            "formatted_text": formatted_text,
            "line_count": line_count,
            "line_widths": line_widths,
            "max_line_width": max_line_width,
            "target_top_offset": target_top_offset,
            "estimated_height": estimated_height,
            "max_width": DESC_COL_MAX_WIDTH,
            "is_height_safe": is_height_safe,
            "is_width_safe": is_width_safe,
            "is_safe": is_safe,
        }

    @staticmethod
    def _parse_nominal_float(nominal_str: Any) -> Optional[float]:
        if nominal_str is None:
            return None
        if isinstance(nominal_str, (int, float)):
            return float(nominal_str)
        s = str(nominal_str).strip().replace("+", "").replace("-", "").replace(".", "").replace(",", ".").replace(" ", "")
        if not s:
            return None
        try:
            return float(s)
        except ValueError:
            return None

    @classmethod
    def validate_transaction_consistency(
        cls,
        raw_text: str,
        tipe: str,
        nominal: Any,
    ) -> Dict[str, Any]:
        """
        Cross-column consistency validator (Description vs Type CR/DB & Nominal).
        Flags anomalies without fabricating values.
        """
        res = cls.format(raw_text)
        cat = res["category"]
        t_upper = str(tipe or "").strip().upper()
        abs_val = cls._parse_nominal_float(nominal)
        warnings: List[str] = []

        upper_text = " ".join(raw_text.split()).upper()

        if cat == TransactionCategory.ATM_WITHDRAWAL.value:
            if t_upper and t_upper != "DB":
                warnings.append(f"ATM_WITHDRAWAL seharusnya bertipe DB, terbaca '{t_upper}'")
            if abs_val is not None and (abs_val <= 0 or abs_val % 50000 != 0):
                warnings.append(f"Nominal penarikan tunai ATM ({abs_val:,.2f}) bukan kelipatan 50.000")

        elif cat == TransactionCategory.BANK_FEES_ADMIN.value:
            if t_upper and t_upper != "DB":
                warnings.append(f"BANK_FEES_ADMIN seharusnya bertipe DB, terbaca '{t_upper}'")
            if abs_val is not None and "BIAYA TRANSFER BI FAST" in upper_text and abs(abs_val - 2500.0) > 0.01:
                warnings.append(f"Biaya transfer BI Fast umumnya 2.500,00, terbaca {abs_val:,.2f}")

        elif cat == TransactionCategory.QRIS_PAYMENT.value:
            if t_upper and t_upper != "DB":
                warnings.append(f"QRIS_PAYMENT seharusnya bertipe DB, terbaca '{t_upper}'")

        elif cat == TransactionCategory.PAYROLL_CORPORATE.value:
            if t_upper and t_upper != "CR":
                warnings.append(f"PAYROLL_CORPORATE seharusnya bertipe CR, terbaca '{t_upper}'")

        elif cat in (TransactionCategory.BI_FAST.value, TransactionCategory.MANDIRI_INHOUSE.value):
            if re.search(r"\bDARI\b", upper_text) and not re.search(r"\bKE\b", upper_text):
                if t_upper and t_upper != "CR":
                    warnings.append(f"Transfer berpola 'Dari' seharusnya CR, terbaca '{t_upper}'")
            elif re.search(r"\bKE\b", upper_text) and not re.search(r"\bDARI\b", upper_text):
                if t_upper and t_upper != "DB":
                    warnings.append(f"Transfer berpola 'Ke' seharusnya DB, terbaca '{t_upper}'")

        if not res["is_width_safe"]:
            warnings.append(
                f"Lebar baris ({res['max_line_width']:.2f} pt) melebihi batas kolom ({DESC_COL_MAX_WIDTH:.2f} pt)"
            )

        return {
            "category": cat,
            "valid": len(warnings) == 0,
            "warnings": warnings,
            "max_line_width": res["max_line_width"],
        }
