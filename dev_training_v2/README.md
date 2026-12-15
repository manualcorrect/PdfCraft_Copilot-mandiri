# PdfCraft Copilot — Staging Development V2 (25 Referensi)

Folder ini terisolasi dari modul utama (`src/` dan `description_training_system/`) untuk menguji pembaruan logika pengeditan **Keterangan** berdasarkan 25 dokumen referensi asli di `references/`.

## Struktur Folder
- `corpus_harvester_v2.py`: Memindai `references/` menggunakan path relatif, membangun `ground_truth_corpus_v2.json`, `char_widths.json` (lebar glif `TTInterphases-Regular 8.0pt`), dan `width_profile_v2.json`.
- `syntax_rules_v2.py`: Aturan klasifikasi 9 kategori, kamus bank BI Fast & biller multi-kata, aturan `Transfer antar Mandiri` 4 baris, `Transfer QR` 3 baris, `Transaksi di EDC`, serta `remark_mode` (`omit` / `keep` / `dash`).
- `description_model_v2.py`: Engine inferensi dengan pengukuran lebar horizontal (`line_widths`, `is_width_safe`) dan validasi konsistensi lintas kolom (`validate_transaction_consistency`).
- `evaluator_v2.py`: Benchmark akurasi korpus, regression tests, dan uji *round-trip* langsung pada `templates/master_page_1.pdf`.
- `test_files/`: Tempat menaruh file uji (`.xlsx` / `.pdf`), sudah berisi salinan `Template_Mutasi_PdfCraft_Copilot.xlsx`.
- `run_test_excel.py`: Skrip uji cepat untuk memeriksa pemformatan keterangan dan konsistensi transaksi dari file Excel di `test_files/`.

## Cara Menjalankan
```bash
# 1. Panen korpus & lebar glif dari references/
.venv\Scripts\python.exe dev_training_v2\corpus_harvester_v2.py

# 2. Jalankan benchmark & uji round-trip PDF
.venv\Scripts\python.exe dev_training_v2\evaluator_v2.py

# 3. Uji file Excel di dev_training_v2\test_files\
.venv\Scripts\python.exe dev_training_v2\run_test_excel.py
```
