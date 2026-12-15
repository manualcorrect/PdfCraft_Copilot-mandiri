# Aturan Wajib Template Mutasi & Sinkronisasi Excel ↔ PDF (PdfCraft Copilot)

Aturan ini berlaku mutlak untuk seluruh pembuatan, pengeditan, dan audit e-Statement Bank Mandiri di workspace `PdfCraft_Copilot` guna mencegah terulangnya bug selisih sen (`+0,81`), baris nol, maupun ketidaksinkronan Excel ↔ PDF.

## 1. Template Resmi
- Gunakan template master yang telah direvisi: `templates/Template_Mutasi_Master_Reconciled.xlsx` (salinan kerja: `E:\New folder\rekening\new\Template_Mutasi_Master_Reconciled.xlsx`).
- Dokumentasi lengkap aturan template berada di `E:\New folder\rekening\new\ATURAN_TEMPLATE_MUTASI.md`.

## 2. Aturan Mutlak (Zero-Tolerance)
1. **Excel = Single Source of Truth (Offset = 0,00)**:
   - DILARANG KERAS menambahkan atau mengurangi konstanta apa pun (seperti `+ 0.81`) saat membaca `Saldo Awal`, `Nominal`, `Saldo Berjalan`, atau `Saldo Akhir` dari Excel untuk ditulis ke PDF.
   - Seluruh angka pada PDF wajib persis sama dengan nilai mentah Excel hingga 2 angka desimal (`< 0.001`). Jika Excel bernilai bulat (`1498768`), PDF WAJIB tertulis `1.498.768,00`, bukan `,81`.
2. **Wajib Menimpa `Saldo Awal` & Baris Awal pada PDF Sumber (`0.pdf`)**:
   - Jangan pernah membiarkan `Saldo Awal` atau baris-baris awal pada `0.pdf` (atau `templates/master_page_*.pdf`) tidak diedit hanya karena angka bulatnya kebetulan sama dengan Excel. Seluruh nilai saldo wajib ditimpa sesuai Excel.
3. **Pre-Flight Gate Excel Sebelum Build PDF**:
   - Pastikan sheet `Header & Ringkasan` pada Excel memiliki `STATUS KELAYAKAN DOKUMEN` (`B26`) = `LULUS AUDIT (KLOP 100%)` (mencakup `D22:D25` dan kontrol anti-error `D28:D33` = `SESUAI`).
   - Pastikan tidak ada baris bernominal `0` atau celah kosong di `Tabel_Mutasi`, `B28 = EXACT_FROM_EXCEL`, dan `Periode Laporan` (`B12`) cocok dengan `Target Bulan & Tahun` (`B20`) tanpa spasi ganda.
   - Pastikan rentang `SUMIF` mencakup minimal `E6:E1000` (jangan `E6:E200`).
4. **Kontinuitas Antar Bulan (Excel → Excel)**:
   - Validasi `Saldo Awal` bulan baru dari `Saldo Akhir` Excel bulan sebelumnya — jangan pernah menyalin saldo ber-sen error dari PDF lama ke Excel baru.
5. **Skrip Audit & Suite Training Wajib Independen (Tanpa Modifikasi Nilai Excel)**:
   - Skrip verifikasi (`verify_*.py` / `src/financial_audit_validator.py`) DILARANG melakukan `+ 0.81` atau meng-hardcode angka summary.
   - Audit wajib memverifikasi 1-to-1 antara PDF output (`Header Page 1` + setiap baris transaksi) dengan nilai mentah Excel (`abs(pdf_val - excel_val) < 0.001`) serta kelengkapan jumlah baris aktif.
   - Setiap perubahan pada parser, builder, atau template wajib lulus uji training & regresi finansial (`FR-01` s.d. `FR-04`) melalui:
     - `python description_training_system/trainer_evaluator.py`
     - `python dev_training_v2/evaluator_v2.py`
