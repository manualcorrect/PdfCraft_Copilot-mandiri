# Laporan Evaluasi Training V2 (Staging - 25 Referensi)
**Waktu Eksekusi:** `2026-12-15T22:08:04.947171`  
**Dataset Unik (dari 25 Referensi Asli):** `642 Sampel`

## 1. Ringkasan Metrik
| Metrik | Hasil V2 |
| :--- | :---: |
| Akurasi Klasifikasi Kategori | **100.0%** (`642/642`) |
| Akurasi Jumlah Baris | **98.44%** (`632/642`) |
| Akurasi Susunan Baris Eksak | **98.44%** (`632/642`) |
| Keamanan Tinggi Vertikal | **100.0%** |
| Keamanan Lebar Horizontal | **100.0%** |
| Konsistensi Lintas Kolom (CR/DB/Nominal) | **100.0%** |
| Regression Tests | **13/13 PASS** |
| Uji Integritas Nominal & Zero-Offset | **6/6 PASS** |
| Uji Round-Trip PDF Nyata | **PASS** |

## 2. Performa per Kategori
| Kategori | Sampel | Kategori | Jumlah Baris | Susunan Baris Eksak |
| :--- | :---: | :---: | :---: | :---: |
| `ATM_WITHDRAWAL` | 42 | 100.0% | 100.0% | 100.0% |
| `BANK_FEES_ADMIN` | 36 | 100.0% | 100.0% | 100.0% |
| `BI_FAST` | 55 | 100.0% | 100.0% | 100.0% |
| `ECOMMERCE` | 2 | 100.0% | 100.0% | 100.0% |
| `EWALLET_BILLER` | 87 | 100.0% | 100.0% | 100.0% |
| `GENERAL_TRANSFER` | 17 | 100.0% | 100.0% | 100.0% |
| `MANDIRI_INHOUSE` | 99 | 100.0% | 93.9% | 93.9% |
| `PAYROLL_CORPORATE` | 7 | 100.0% | 100.0% | 100.0% |
| `QRIS_PAYMENT` | 297 | 100.0% | 98.7% | 98.7% |

## 3. Hasil Uji Round-Trip PDF Nyata (`master_page_1.pdf`)
- Row 1: lc=1/1, top=343.92 (exp=343.92, err=0.0), x0=124.0, x1=220.52 -> **PASS**
- Row 2: lc=2/2, top=384.66 (exp=384.92, err=-0.26), x0=124.0, x1=220.06 -> **PASS**
- Row 3: lc=3/3, top=425.92 (exp=425.92, err=0.0), x0=124.0, x1=239.12 -> **PASS**
- Row 4: lc=4/4, top=466.92 (exp=466.92, err=0.0), x0=124.0, x1=291.56 -> **PASS**
- Row 5: lc=3/3, top=517.92 (exp=517.92, err=0.0), x0=124.0, x1=181.52 -> **PASS**

## 4. Uji Regresi Wajib Integritas Nominal & Zero-Offset (`Excel = Single Source of Truth`)
- **FR-01-ZERO-OFFSET** (Excel Single Source of Truth (Offset = 0,00 & Blokir Baris 0)): **PASS** — Saldo bulat '1.498.768,00' terjaga tanpa +0,81 & baris nominal 0 ditolak.
- **FR-02-GATE-SUMIF1000** (Pre-Flight Gate & Rentang SUMIF > 200 Baris): **PASS** — Template v2 memiliki SUMIF E6:E1000, B28=EXACT_FROM_EXCEL, dan lulus uji 205 baris.
- **FR-03-SPLIT-TJ-REJECT-81** (Deteksi Split-TJ Kerning & Penolakan PDF +0,81): **PASS** — Regex split-TJ cocok & auditor independen berhasil menangkap/menolak PDF berselisih +0,81.
- **FR-04-REV-CONTINUITY** (Audit Zero-Offset & Kontinuitas Lintas Bulan (AUG-SEP-OKT)): **PASS** — Audit 0,00 offset & kontinuitas 3 bulan LULUS: AUG:OUTPUT_1(58tx), SEP:OUTPUT_3(50tx), OKT:OUTPUT_3(70tx).
- **FR-05-VISUAL-LINE-FONT-PARITY** (Visual Line Tolerance (<=3,5pt), 0 Font Asing & Anti-Wrap Overlap): **PASS** — Baseline-jitter grouping (<=3.5pt) LULUS; 0 font asing & line-break exact: SEP_OUT3(50tx), OKT_OUT3(70tx).
- **FR-06-XREF-RIGHT-ALIGN** (Integritas XRef /W [1 4 2] & Presisi Right-Edge Stream): **PASS** — Rumus lebar Bold /R2 valid (-100k x0=383.86); XRef /W [1 4 2], Header(567.00) & Saldo(571.00) presisi.
