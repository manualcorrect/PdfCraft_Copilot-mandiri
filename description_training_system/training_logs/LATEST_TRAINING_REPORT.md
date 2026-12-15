# Laporan Monitoring Sistem Logika Training Keterangan
**Waktu Eksekusi:** `2026-12-15T22:07:55.842964`  
**Dataset Ground Truth:** `347 Sampel Transaksi Resmi Bank Mandiri`

---

## 1. Ringkasan Metrik Akurasi & Keamanan Spasial

| Metrik Evaluasi | Hasil Model | Target Baku | Status |
| :--- | :---: | :---: | :---: |
| **Akurasi Klasifikasi Kategori** | **96.54%** | $\ge 95.0\%$ | ✅ PASS |
| **Akurasi Pemisahan Baris (Line Count)** | **90.2%** | $\ge 95.0\%$ | ⚠️ REVIEW |
| **Kepatuhan Keamanan Spasial (Zero-Collision)** | **100.0%** | $100.0\%$ | ✅ PASS |
| **Hasil Uji Kasus Khusus (Edge Cases)** | **12 / 12** | $100\%$ | ✅ SEMUA LULUS |
| **Uji Integritas Nominal & Zero-Offset** | **6 / 6** | $100\%$ | ✅ SEMUA LULUS |

---

## 2. Performa Berdasarkan Kategori Transaksi

| Kategori Transaksi | Total Sampel | Akurasi Kategori | Akurasi Format Baris |
| :--- | :---: | :---: | :---: |
| `ATM_WITHDRAWAL` | 28 | 100.0% | 100.0% |
| `BANK_FEES_ADMIN` | 26 | 96.2% | 100.0% |
| `BI_FAST` | 55 | 100.0% | 65.5% |
| `ECOMMERCE` | 4 | 100.0% | 50.0% |
| `EWALLET_BILLER` | 22 | 77.3% | 77.3% |
| `GENERAL_TRANSFER` | 39 | 84.6% | 84.6% |
| `MANDIRI_INHOUSE` | 9 | 100.0% | 77.8% |
| `PAYROLL_CORPORATE` | 9 | 100.0% | 100.0% |
| `QRIS_PAYMENT` | 155 | 100.0% | 100.0% |

---

## 3. Hasil Pengujian Kasus Khusus (Mandatory Regression Tests)

### TC-01-TX18-PAYROLL: Galang Jul Tx 18 / Salman Apr Row 14 Corporate Payroll [✅ PASS]
- **Kategori Prediksi:** `PAYROLL_CORPORATE` (Target: `PAYROLL_CORPORATE`)
- **Offset Vertikal ($dY$):** `-15.0 pt` dari garis dasar baris
- **Penyusunan Baris Prediksi:**
  1. `Transfer BI Fast`
  2. `Dari BCA`
  3. `PT BENDI NASHA NIAGA INDUSTRI 5411078192`
  4. `(CENAIDJA)`

### TC-02-BIFAST-FLAT: Single-line BI Fast with Bank and Remark [✅ PASS]
- **Kategori Prediksi:** `PAYROLL_CORPORATE` (Target: `PAYROLL_CORPORATE`)
- **Offset Vertikal ($dY$):** `-15.0 pt` dari garis dasar baris
- **Penyusunan Baris Prediksi:**
  1. `Transfer BI Fast`
  2. `Dari BCA`
  3. `KARINA AMALIA DARMAW 2452998221`
  4. `CICIL UPAH MEI 2026`

### TC-03-MANDIRI-INHOUSE: In-house Mandiri Transfer with Account Number [✅ PASS]
- **Kategori Prediksi:** `MANDIRI_INHOUSE` (Target: `MANDIRI_INHOUSE`)
- **Offset Vertikal ($dY$):** `-5.0 pt` dari garis dasar baris
- **Penyusunan Baris Prediksi:**
  1. `Transfer dari BANK MANDIRI`
  2. `SIGIT BUDHI ARYONO 1550009926679`

### TC-04-ATM-CARDLESS: Cardless ATM Cash Withdrawal (3 lines) [✅ PASS]
- **Kategori Prediksi:** `ATM_WITHDRAWAL` (Target: `ATM_WITHDRAWAL`)
- **Offset Vertikal ($dY$):** `-10.0 pt` dari garis dasar baris
- **Penyusunan Baris Prediksi:**
  1. `Penarikan tunai tanpa kartu`
  2. `Di ATM SRG AM PURI ANGREK 0`
  3. `089622130569`

### TC-05-QR-PAYMENT: QRIS Merchant Payment (3 lines) [✅ PASS]
- **Kategori Prediksi:** `QRIS_PAYMENT` (Target: `QRIS_PAYMENT`)
- **Offset Vertikal ($dY$):** `-10.0 pt` dari garis dasar baris
- **Penyusunan Baris Prediksi:**
  1. `Pembayaran QR`
  2. `ke Kantin Ka Rin`
  3. `507016923183`

### TC-06-BANK-FEE: Single-line Bank Fee [✅ PASS]
- **Kategori Prediksi:** `BANK_FEES_ADMIN` (Target: `BANK_FEES_ADMIN`)
- **Offset Vertikal ($dY$):** `0.0 pt` dari garis dasar baris
- **Penyusunan Baris Prediksi:**
  1. `Biaya administrasi rekening`

### TC-07-ATM-DEBIT-CARD: Debit Card ATM Cash Withdrawal (2 lines) [✅ PASS]
- **Kategori Prediksi:** `ATM_WITHDRAWAL` (Target: `ATM_WITHDRAWAL`)
- **Offset Vertikal ($dY$):** `-5.0 pt` dari garis dasar baris
- **Penyusunan Baris Prediksi:**
  1. `Penarikan tunai di ATM`
  2. `BANK MANDIRI SRG AM PURI ANGREK 01`

### TC-08-DANATOPUP-FEE-PAIR: Danatopup Biller Bank Fee (3 lines) [✅ PASS]
- **Kategori Prediksi:** `BANK_FEES_ADMIN` (Target: `BANK_FEES_ADMIN`)
- **Offset Vertikal ($dY$):** `-10.0 pt` dari garis dasar baris
- **Penyusunan Baris Prediksi:**
  1. `Biaya transaksi bank`
  2. `Pembayaran Danatopup`
  3. `89508089622130569`

### TC-09-DANATOPUP-TRANSACTION: Danatopup Payment (2 lines) [✅ PASS]
- **Kategori Prediksi:** `EWALLET_BILLER` (Target: `EWALLET_BILLER`)
- **Offset Vertikal ($dY$):** `-5.0 pt` dari garis dasar baris
- **Penyusunan Baris Prediksi:**
  1. `Pembayaran Danatopup`
  2. `89508089622130569`

### TC-10-BIFAST-MULTIBANK-KEB-HANA: Multi-word Bank BI Fast (BANK KEB HANA) with '-' remark [✅ PASS]
- **Kategori Prediksi:** `BI_FAST` (Target: `BI_FAST`)
- **Offset Vertikal ($dY$):** `-15.0 pt` dari garis dasar baris
- **Penyusunan Baris Prediksi:**
  1. `Transfer BI Fast`
  2. `Dari BANK KEB HANA`
  3. `DEBORA DIAN FITRESIA 19164709001`
  4. `-`

### TC-11-MANDIRI-OUTGOING-INHOUSE: Outgoing Mandiri In-House Transfer (2 lines exact, no digit wrap) [✅ PASS]
- **Kategori Prediksi:** `MANDIRI_INHOUSE` (Target: `MANDIRI_INHOUSE`)
- **Offset Vertikal ($dY$):** `-5.0 pt` dari garis dasar baris
- **Penyusunan Baris Prediksi:**
  1. `Transfer ke BANK MANDIRI`
  2. `SAHRONI 1630007663340`

### TC-12-QR-CHATIME-SERANG: QRIS Merchant Payment Multi-word Brand (3 lines) [✅ PASS]
- **Kategori Prediksi:** `QRIS_PAYMENT` (Target: `QRIS_PAYMENT`)
- **Offset Vertikal ($dY$):** `-10.0 pt` dari garis dasar baris
- **Penyusunan Baris Prediksi:**
  1. `Pembayaran QR`
  2. `ke CHATIME RUKO SERANG AHM`
  3. `604613245025`


---

## 4. Uji Regresi Wajib Integritas Nominal & Zero-Offset (`Excel = Single Source of Truth`)

### FR-01-ZERO-OFFSET: Excel Single Source of Truth (Offset = 0,00 & Blokir Baris 0) [✅ PASS]
- Saldo bulat '1.498.768,00' terjaga tanpa +0,81 & baris nominal 0 ditolak.

### FR-02-GATE-SUMIF1000: Pre-Flight Gate & Rentang SUMIF > 200 Baris [✅ PASS]
- Template v2 memiliki SUMIF E6:E1000, B28=EXACT_FROM_EXCEL, dan lulus uji 205 baris.

### FR-03-SPLIT-TJ-REJECT-81: Deteksi Split-TJ Kerning & Penolakan PDF +0,81 [✅ PASS]
- Regex split-TJ cocok & auditor independen berhasil menangkap/menolak PDF berselisih +0,81.

### FR-04-REV-CONTINUITY: Audit Zero-Offset & Kontinuitas Lintas Bulan (AUG-SEP-OKT) [✅ PASS]
- Audit 0,00 offset & kontinuitas 3 bulan LULUS: AUG:OUTPUT_1(58tx), SEP:OUTPUT_3(50tx), OKT:OUTPUT_3(70tx).

### FR-05-VISUAL-LINE-FONT-PARITY: Visual Line Tolerance (<=3,5pt), 0 Font Asing & Anti-Wrap Overlap [✅ PASS]
- Baseline-jitter grouping (<=3.5pt) LULUS; 0 font asing & line-break exact: SEP_OUT3(50tx), OKT_OUT3(70tx).

### FR-06-XREF-RIGHT-ALIGN: Integritas XRef /W [1 4 2] & Presisi Right-Edge Stream [✅ PASS]
- Rumus lebar Bold /R2 valid (-100k x0=383.86); XRef /W [1 4 2], Header(567.00) & Saldo(571.00) presisi.

---
*Laporan ini dihasilkan secara otomatis oleh `DescriptionTrainerEvaluator` dan tersimpan secara permanen pada log monitoring.*
