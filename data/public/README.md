# Dataset publik (dari DS)

Folder `03_dataset_publik` dari DS berisi `daftar_dataset_publik.csv` dan `unduh_dataset_publik.py` (daftar dan skrip unduh), tanpa foto. Foto belum dipakai di repo ini.

Rencana pemakaian di bagian AI (hanya untuk uji dan contoh negatif; tidak dipakai untuk mengukur akurasi ukuran, sesuai batas pemakaian di Project Plan):
- **11k Hands:** foto tangan tanpa koin sebagai contoh negatif asli kategori "tanpa patokan" (`NO_REFERENCE`).
- **Dataset koin rupiah (Roboflow):** foto koin tanpa tangan sebagai contoh negatif asli kategori "bukan tangan" (`NOT_A_HAND`), dan tambahan uji deteksi koin.
- **Dataset segmentasi kuku (Roboflow):** foto tangan dengan kuku sebagai contoh tangan asli, dan kemungkinan acuan posisi kuku untuk cek kuku terpotong.

Sitasi wajib (CC BY 4.0 untuk dataset Roboflow) dan nama dataset dicantumkan di README setelah dipakai. Letakkan hasil unduhan di `data/public/` (tidak di-commit).
