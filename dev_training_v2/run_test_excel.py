"""
Test Runner for User Test Files (`dev_training_v2/test_files/`)
Validates Excel mutation templates with V2 DescriptionModelEngine & consistency checks
without touching main production modules.
"""

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from parse_excel_template import parse_xara_excel_template
from dev_training_v2.description_model_v2 import DescriptionModelEngineV2

TEST_FILES_DIR = Path(__file__).resolve().parent / "test_files"


def test_excel_file(excel_path: Path, remark_mode: str = "omit") -> None:
    print(f"\n=== TESTING EXCEL: {excel_path.name} (remark_mode={remark_mode}) ===")
    cfg = parse_xara_excel_template(str(excel_path))
    txs = cfg.get("transactions", [])
    print(f"Header Nama: {cfg['header'].get('nama')} | Periode: {cfg['header'].get('periode')} | Total Tx: {len(txs)}")

    warnings_total = 0
    for tx in txs:
        uraian = tx.get("uraian", "")
        res = DescriptionModelEngineV2.format(uraian, remark_mode=remark_mode)
        cons = DescriptionModelEngineV2.validate_transaction_consistency(
            uraian, tx.get("tipe", ""), tx.get("nominal", "")
        )
        status = "OK" if (res["is_safe"] and cons["valid"]) else "WARN"
        if status != "OK":
            warnings_total += 1
        print(
            f"  Tx {tx['no']:02d} [{tx['tipe'] or '?':2s} {tx['nominal']:>14s}] "
            f"-> {res['category']:18s} ({res['line_count']}L, maxW={res['max_line_width']:5.1f}pt, {status})"
        )
        for line in res["lines"]:
            print(f"      | {line}")
        for w in cons["warnings"]:
            print(f"      ! WARNING: {w}")

    print(f"Summary: {len(txs)} transactions checked, {warnings_total} warnings.")


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else None
    if target:
        test_excel_file(Path(target))
    else:
        xlsx_files = sorted(TEST_FILES_DIR.glob("*.xlsx"))
        if not xlsx_files:
            print(f"No .xlsx files found in {TEST_FILES_DIR}")
        for xp in xlsx_files:
            test_excel_file(xp)
