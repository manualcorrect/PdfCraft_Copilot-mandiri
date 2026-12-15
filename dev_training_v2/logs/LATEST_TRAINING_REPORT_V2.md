# Laporan Evaluasi Training V2 (Staging - 25 Referensi)
**Waktu Eksekusi:** `2026-12-03T17:23:39.920452`  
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
| Regression Tests | **10/10 PASS** |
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
