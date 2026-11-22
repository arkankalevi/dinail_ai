# Layanan AI Validasi Foto Ukuran Kuku (Dinail.co)

Bagian AI dari Capstone Project Asah 2026 (tim A26-CS222), fitur milik Arkan Kalevi: **validasi kualitas foto ukuran** dan **layanan model AI yang dapat dipanggil aplikasi** (FastAPI).

## Permasalahan
Customer dinail.co mengirim foto tangan dengan koin sebagai patokan. Foto sering buram, miring, tanpa koin, bukan tangan, atau kukunya terpotong, sehingga konfirmasi lama dan ukuran berisiko meleset. Layanan ini memeriksa foto lebih dulu dan menolaknya dengan alasan dan saran perbaikan.

Yang **tidak** dikerjakan di repo ini: deteksi koin lengkap dan saran nomor ukuran (modul AI lain). Hasil ukur di respons API berupa slot `measurement` berisi `null` dan `needs_admin_check: true`.

## Hasil pemeriksaan: tiga status
| Status | Arti | Tindakan back-end |
|---|---|---|
| **Layak** (`is_eligible: true`) | Tangan, jari, dan kuku **terverifikasi** utuh; koin ada; tajam; tidak miring | lanjut ke antrean admin |
| **Perlu cek manual** (`review_required: true`) | Tangan terlihat, tetapi jari/kuku belum bisa dipastikan utuh | status "menunggu cek manual", jangan tolak customer |
| **Ditolak** | Ada alasan lain (buram, miring, tanpa koin, bukan tangan, jari/kuku terpotong) | tampilkan alasan dan saran, minta foto ulang |

**Aturan utama:** semua pemeriksaan tangan dan kuku butuh **bukti positif**. Foto yang tidak bisa dibuktikan memuat tangan tidak boleh lolos.

## Cara kerja
Foto di-decode (koreksi EXIF), dikecilkan ke sisi terpanjang 1024 px, lalu diperiksa. Input jenis foto (jempol/empat jari) **sudah dihapus**: layanan tidak memakainya.

| Pemeriksaan | Metode (OpenCV / MediaPipe) |
|---|---|
| Buram | Ketajaman tanpa-referensi: seberapa banyak tepi kuat hilang bila gambar di-blur lagi (`GaussianBlur` σ=2), dihitung per sumbu horizontal/vertikal dan diambil yang terkecil agar blur gerak ikut terdeteksi. Lulus bila skor ≥ 0,45 |
| Miring | Orientasi gradien Sobel dilipat modulo 90 derajat, threshold 11 derajat |
| Tanpa patokan | `HoughCircles` (`HOUGH_GRADIENT_ALT`, radius 2,5%–10% sisi terpanjang) + dukungan tepi ≥ 0,4. Pengecekan sederhana, bukan pengukur skala. Lingkaran di ujung jari (landmark MediaPipe) diabaikan |
| Tangan terdeteksi | Landmark MediaPipe Hands, atau mask tangan yang masuk akal (warna meja di sekitar koin + GrabCut, luas ≥ 2%). Tanpa keduanya: `NOT_A_HAND` |
| Jari dan kuku utuh | Terverifikasi hanya bila landmark MediaPipe ditemukan **dan** kelima ujung jari berada di dalam frame (margin 2%). Bila ujung jari di luar frame: `NAIL_CUT_OFF`. Bila tangan terlihat tetapi landmark tidak ditemukan: `NAILS_UNVERIFIED` (cek manual) |

## Penanganan data terbatas
Hanya 32 foto asli tim (16 sesi, hampir semuanya layak), tanpa foto tambahan dari pemilik. Maka:
1. Split per sesi (seed 42): train 8 sesi, val 4, test 4. Customer per sesi belum diketahui.
2. Contoh tidak layak dibuat sintetis dengan OpenCV/NumPy dari foto di split yang sama: blur (Gaussian σ 1,5–6, blur gerak, resolusi rendah), rotasi, koin dihapus, tangan dihapus, frame dipotong di ujung jari. Contoh: `results/contoh_sintetis.jpg`. Total 179 gambar (32 asli, 147 sintetis); foto asli dan sintetis dilaporkan terpisah.

## Perbandingan 4 konfigurasi ketajaman (metrik sama, kalibrasi di train, dibandingkan di val)
Hanya ukuran ketajaman yang berbeda; pemeriksaan lain identik.

| Konfigurasi | Acc val | Precision | Recall | F1 | TN/FP/FN/TP |
|---|---|---|---|---|---|
| A. Laplacian lokal (p90) | 0,889 | 0,921 | 0,946 | 0,933 | 5/3/2/35 |
| B. Tenengrad (p95) | 0,867 | 0,919 | 0,919 | 0,919 | 5/3/3/34 |
| C. Laplacian global | 0,911 | 0,923 | 0,973 | 0,947 | 5/3/1/36 |
| **D. Re-blur per sumbu** | 0,911 | 0,923 | 0,973 | 0,947 | 5/3/1/36 |

Di set val yang kecil, keempatnya nyaris sama. **Dipilih D** karena metrik berbasis varians Laplacian (A, B, C) bergantung pada isi gambar: konfigurasi C, yang sebelumnya dipilih, meloloskan foto buram saat diuji langsung. Skor D lebih stabil antar isi gambar dan memisahkan foto asli dari blur:

| Kondisi pada 32 foto asli | Skor D (median) | Di bawah 0,45 |
|---|---|---|
| Foto asli | 0,64 | 3 dari 32 |
| Blur Gaussian σ=1,0 | 0,44 | 18 dari 32 |
| Blur Gaussian σ=1,5 | 0,30 | 31 dari 32 |
| Blur gerak 9 px | 0,22–0,27 | 31 dari 32 |
| Resolusi rendah (÷3) | 0,34 | 30 dari 32 |

Threshold 0,45 ditetapkan manual dari tabel ini (kalibrasi otomatis menghasilkan 0,47). Blur ringan σ≈1 sebagian lolos (dianggap agak lembut). Tiga foto asli di bawah 0,45 (FOTO_001, 002, 020) ikut ditolak.

## Hasil akhir di set test (threshold dibekukan, tidak disetel di test)
"Positif" = tidak layak (ditolak atau cek manual). Foto yang butuh cek manual dihitung sebagai tidak lolos otomatis.

| Set | n | Accuracy | Precision | Recall | F1 | TN / FP / FN / TP |
|---|---|---|---|---|---|---|
| Test (semua) | 45 | 0,822 | 0,854 | 0,946 | 0,897 | 2 / 6 / 2 / 35 |

Confusion matrix (baris aktual layak/tidak layak, kolom prediksi layak/tidak layak): `[[2, 6], [2, 35]]`.
Recall per kategori: blur 1,00 | miring 1,00 | bukan tangan 1,00 | tanpa koin 1,00 | kuku terpotong 0,60.
**Pada 8 foto asli layak di test, hanya 2 lolos otomatis** (lihat bagian berikut). Kasus gagal: `results/kasus_gagal_test.csv`.

### Foto asli tim (32 foto)
| Status | Jumlah |
|---|---|
| Layak | 10 |
| Perlu cek manual (`NAILS_UNVERIFIED`) | 17 |
| Ditolak | 5 (FOTO_001, 002, 020 buram; FOTO_015 kuku terpotong; FOTO_027 koin tidak terdeteksi) |

MediaPipe hanya menemukan tangan di 12 dari 32 foto tim, dan itu penyebab utama 17 foto masuk cek manual. Foto jempol hampir selalu masuk cek manual karena MediaPipe butuh telapak untuk mendeteksi tangan.

### Pemeriksaan tambahan pada foto benda (data tambahan dari DS, hanya untuk verifikasi, tidak di-commit)
- 40 foto koin di meja tanpa tangan: 37 ditolak `NOT_A_HAND`, 3 masuk cek manual (mask salah mengira bayangan sebagai tangan), **0 lolos sebagai layak**.
- 40 foto tangan utuh tanpa koin: semuanya ditolak `NO_REFERENCE`; 34 juga ditandai buram karena foto stok beresolusi rendah.

## Batasan model (jujur)
- **Sistem belum menghitung dan melihat kuku.** Verifikasi "jari dan kuku utuh" bergantung pada kerangka tangan MediaPipe (lima ujung jari harus berada di dalam frame). Jumlah kuku (1 atau 4 atau 5) tidak dihitung, dan MediaPipe memprediksi kerangka lengkap walau sebagian jari tidak terlihat, jadi kuku yang tertutup masih bisa lolos. Syarat "lima jari" artinya kelima ujung jari terdeteksi di dalam frame.
- **Banyak foto asli masuk cek manual** (17 dari 32) karena MediaPipe tidak menemukan tangan di foto yang hanya memperlihatkan jari tanpa telapak, terutama foto jempol.
- Eksperimen detektor kuku (U-Net kecil dari 114 gambar publik, CPU) hanya mencapai IoU 0,22, sehingga belum dipakai. Skrip dan catatan ada di `experiments/nail_detector/`; perlu dilatih lebih lama di Colab dengan data tambahan.
- Akurasi test (0,822) didominasi sampel sintetis (37 dari 45 tidak layak) dan hanya 8 foto asli; estimasi untuk foto asli kasar. Set test sudah pernah dilihat saat pengembangan, jadi tidak sepenuhnya murni.
- Cek koin dapat mengira kuku atau bentuk bulat lain sebagai koin bila MediaPipe tidak menemukan tangan. Foto koin besar (radius > 10% sisi) tidak terdeteksi.
- Foto sintetis punya artefak yang berbeda dari foto buruk asli customer. Label draf foto tim belum diverifikasi.
- Foto lebih beragam dan berlabel dari pemilik (target 50–100 customer) tetap diperlukan.

## Sumber data dan library
- Foto ukuran kuku milik tim dinail.co (hanya untuk capstone, tanpa wajah dan nama customer).
- Dataset publik dari DS (`03_dataset_publik`): dipakai hanya untuk verifikasi dan eksperimen, tidak di-commit; rincian dan sitasi di `data/public/README.md`.
- Library: OpenCV (opencv-python-headless), MediaPipe Hands 0.10.14, NumPy, SciPy, pandas, scikit-learn, FastAPI, Uvicorn, python-multipart, Pydantic, httpx, jsonschema, pytest.
- Fitur generatif AI dengan API proprietary (checklist Main Quest) **belum dikerjakan**, sengaja ditunda.

## Menjalankan
```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
- Web uji: `http://localhost:8000/` (unggah satu foto; tampil status layak, perlu cek manual, atau ditolak)
- Dokumentasi API otomatis: `http://localhost:8000/docs`
- Variabel opsional: `MAX_UPLOAD_MB` (default 10), `API_KEY` (bila diisi, `/validate-photo` wajib header `X-API-Key`)

### Endpoint
- `GET /health`
- `POST /validate-photo` (multipart: `file` JPG/PNG; opsional `coin_type`)

Respons: `is_eligible`, `review_required`, `rejection_reasons` (kode: `BLURRY`, `TILTED`, `NO_REFERENCE`, `NOT_A_HAND`, `NAIL_CUT_OFF`, `NAILS_UNVERIFIED`), `suggestions`, `checks`, `measurement`, `processing_time_ms`. Error: 400, 401, 413, 415, 500. Kontrak lengkap v1.1: `docs/api_contract.md`, `docs/openapi.json`, `docs/*.schema.json` (versi dari tim AI, belum disetujui FS).

## Deploy online (VPS pribadi)
Paket deploy ada di `deploy/` (systemd + nginx + skrip pasang + smoke test). Langkah lengkap di `deploy/DEPLOY.md`:
```bash
sudo bash deploy/setup_vps.sh
bash deploy/smoke_test.sh http://IP_VPS KUNCI_API foto.jpg
```

## Uji
```bash
python -m pytest tests -q                       # API, kontrak/schema, API key, halaman (sebagian butuh foto di data/raw)
cd tests/web && npm install && cd ../..          # sekali saja
uvicorn app.main:app --port 8000 &
node tests/web/test_page.mjs http://localhost:8000 data/raw/FOTO_006.jpg [foto_benda.jpg]
```
Hasil uji saat ini: 21 tes pytest lulus (API, kontrak, API key, foto benda, blur ringan, cek manual, halaman) dan 12 pemeriksaan halaman web lulus (jsdom). Jalur deploy (virtualenv bersih + nginx + API key + batas ukuran + rate limit) diuji lokal sebelum revisi ini; deploy ke VPS sebenarnya belum dilakukan.
Latensi di mesin pengembang: rata-rata 1,0 detik, maksimal 2,6 detik per foto (batas 10 detik). Uji ulang di VPS.

## Mereproduksi hasil
```bash
python scripts/build_dataset.py                           # sintetis + fitur -> results/features.csv
python scripts/evaluate.py D_reblur_per_sumbu 0.45        # kalibrasi + perbandingan; 0.45 = threshold ketajaman manual
cp results/thresholds.json app/thresholds.json
python scripts/evaluate_test.py                           # evaluasi akhir (test)
```

## Struktur
```
app/          layanan FastAPI + halaman web (static/index.html) + schemas + thresholds.json
src/          preprocessing, checks, hand, hand_grabcut, features, synth
scripts/      build_dataset, evaluate, evaluate_test
experiments/  nail_detector (eksperimen, belum dipakai)
tests/        pytest (API, kontrak, halaman) + tests/web (jsdom)
data/         README, labels (foto mentah tidak disertakan)
results/      fitur, perbandingan, hasil test, kasus gagal, contoh sintetis
deploy/       systemd, nginx, setup_vps.sh, smoke_test.sh, DEPLOY.md
docs/         kontrak API v1.1, openapi.json, JSON Schema
```
