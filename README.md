# Layanan AI Validasi Foto Ukuran Kuku (Dinail.co)

Bagian AI dari Capstone Project Asah 2026 (tim A26-CS222), fitur milik Arkan Kalevi: **validasi kualitas foto ukuran** dan **layanan model AI yang dapat dipanggil aplikasi** (FastAPI).

## Permasalahan
Customer dinail.co mengirim foto tangan dengan koin sebagai patokan. Foto sering buram, miring, tanpa koin, bukan tangan, atau kukunya terpotong, sehingga konfirmasi lama dan ukuran berisiko meleset. Layanan ini memeriksa foto lebih dulu dan menolaknya dengan alasan dan saran perbaikan.

Yang **tidak** dikerjakan di repo ini: deteksi koin lengkap dan saran nomor ukuran (modul AI lain). Hasil ukur di respons API berupa slot `measurement` berisi `null` dan `needs_admin_check: true`.

## Aturan kelayakan
Foto **layak** hanya bila:
1. tajam dan tidak miring,
2. koin patokan terlihat,
3. kuku **terdeteksi**, **semuanya utuh** di dalam foto (tidak menyentuh tepi), dan jumlahnya **1** (jempol), **4** (empat jari), atau **5** (semua jari).

Selain itu foto **ditolak** dengan alasan dan saran perbaikan. Tidak ada status "cek manual". Input jenis foto tidak ada; jumlah kuku yang menentukan.

## Cara kerja
Foto di-decode (koreksi EXIF) dan dikecilkan ke sisi terpanjang 1024 px, lalu:

| Pemeriksaan | Metode |
|---|---|
| Kuku | **U-Net kecil (ONNX, dijalankan lewat OpenCV DNN)** menghasilkan peta peluang kuku; peluang ≥ 0,7, lalu penyaringan ukuran, pengecualian koin, dan kemiripan ukuran antar-kuku. Komponen yang menyentuh tepi foto = kuku terpotong |
| Tangan | Ada kuku terdeteksi, atau landmark MediaPipe Hands. Tanpa keduanya: `NOT_A_HAND`; tangan ada tetapi 0 kuku: `NAILS_NOT_VISIBLE` |
| Buram | Ketajaman tanpa-referensi: seberapa banyak tepi kuat hilang bila gambar di-blur lagi, per sumbu horizontal/vertikal (diambil yang terkecil agar blur gerak ikut terdeteksi). Lulus bila skor ≥ 0,45, dan skor di area kuku ≥ 0,40 |
| Miring | Orientasi gradien Sobel dilipat modulo 90 derajat, threshold 11 derajat |
| Tanpa patokan | `HoughCircles` (`HOUGH_GRADIENT_ALT`, radius 2,5%–10% sisi terpanjang) + dukungan tepi ≥ 0,4. Pengecekan sederhana, bukan pengukur skala. Lingkaran yang menutupi kuku diabaikan |

Detektor kuku: lihat `experiments/nail_detector/README.md` (data latih, label semu, hasil, batasan).

## Penanganan data terbatas
Hanya 32 foto asli tim (16 sesi), tanpa foto tambahan dari pemilik. Maka:
1. Split per sesi (seed 42): train 8 sesi, val 4, test 4. Customer per sesi belum diketahui.
2. Contoh tidak layak dibuat sintetis dengan OpenCV/NumPy dari foto di split yang sama: blur (Gaussian σ 1,5–6, blur gerak, resolusi rendah), rotasi, koin dihapus, tangan dihapus, frame dipotong di ujung jari. Contoh: `results/contoh_sintetis.jpg`. Total 179 gambar (32 asli, 147 sintetis); foto asli dan sintetis dilaporkan terpisah.
3. Detektor kuku dilatih dari dataset kuku publik (114 gambar beranotasi), lalu disesuaikan dengan label semu dari foto tim sesi train dan 60 foto benda negatif dari data tambahan DS.

## Perbandingan 4 konfigurasi ketajaman (metrik sama, kalibrasi di train, dibandingkan di val)
Hanya ukuran ketajaman global yang berbeda; pemeriksaan lain identik. Threshold hasil kalibrasi otomatis.

| Konfigurasi | Acc val | Precision | Recall | F1 | TN/FP/FN/TP |
|---|---|---|---|---|---|
| A. Laplacian lokal (p90) | 0,867 | 0,878 | 0,973 | 0,923 | 3/5/1/36 |
| B. Tenengrad (p95) | 0,844 | 0,841 | 1,000 | 0,914 | 1/7/0/37 |
| C. Laplacian global | 0,844 | 0,875 | 0,946 | 0,909 | 3/5/2/35 |
| **D. Re-blur per sumbu** | 0,844 | 0,875 | 0,946 | 0,909 | 3/5/2/35 |

Di set val yang kecil, keempatnya nyaris sama. **Dipilih D** karena metrik berbasis varians Laplacian bergantung pada isi gambar dan meloloskan foto buram saat diuji langsung. Skor D memisahkan foto asli dari blur: foto asli median 0,64 (3 dari 32 di bawah 0,45); blur Gaussian σ=1,5 median 0,30 (31 dari 32 di bawah 0,45); blur gerak 9 px dan resolusi rendah ÷3 juga hampir semuanya di bawah 0,45. Threshold 0,45 ditetapkan manual dari tabel pemisahan itu (kalibrasi otomatis menghasilkan 0,5).

## Hasil akhir di set test (threshold dibekukan, tidak disetel di test)
| Set | n | Accuracy | Precision | Recall | F1 | TN / FP / FN / TP |
|---|---|---|---|---|---|---|
| Test (semua) | 45 | **0,867** | 0,919 | 0,919 | 0,919 | 5 / 3 / 3 / 34 |

Confusion matrix (baris aktual layak/tidak layak, kolom prediksi layak/tidak layak): `[[5, 3], [3, 34]]`.
Recall per kategori: blur 1,00 | miring 1,00 | bukan tangan 1,00 | tanpa koin 1,00 | **kuku terpotong 0,40**.
Dari 8 foto asli layak di test, 5 lolos. Kasus gagal: `results/kasus_gagal_test.csv`.

### Foto asli tim (32 foto): 18 lolos, 14 ditolak
| Ditolak | Alasan |
|---|---|
| FOTO_001, 002, 004, 020 | buram (001 dan 002 memang lembut; 004 dan 020 diragukan) |
| FOTO_003, 025, 026, 027 | koin tidak terdeteksi |
| FOTO_005, 008, 014 | jumlah kuku keliru (kesalahan detektor pada foto yang sebenarnya valid) |
| FOTO_006, 019, 020, 031 | kuku dinilai terpotong tepi |

**Sebagian besar penolakan foto asli adalah kesalahan detektor, bukan foto yang memang buruk.** Foto asli yang valid bisa ditolak.

### Uji skenario keluhan (pada 18 foto asli yang lolos; data di `scripts` tidak menyertakan foto)
| Skenario | Ditolak |
|---|---|
| Blur Gaussian σ=1,5 | 17 dari 18 |
| Blur Gaussian σ=2,5 | 18 dari 18 |
| Blur gerak 15 px | 18 dari 18 |
| Frame dipotong di ujung jari (kuku terpotong) | 18 dari 18 |
| Satu kuku disamarkan pada foto empat jari (kuku kurang lengkap) | 8 dari 9 |
| **Semua kuku disamarkan** (kuku tidak terlihat) | **13 dari 18** (5 masih lolos) |
| 40 foto benda nyata (koin di meja, tanpa tangan; tidak dipakai melatih) | 40 dari 40 (nol kuku terdeteksi) |

## Batasan model (jujur)
- Detektor kuku kecil dan dilatih dari data terbatas (114 gambar publik + 11 foto tim berlabel semu). Hitungan kuku tepat pada sekitar 12 dari 16 foto tim sesi val+test, sehingga **sekitar seperempat foto valid dapat ditolak** karena hitungan keliru. Parameter pasca-proses dipilih di foto itu, jadi angkanya optimistis, dan set test tidak sepenuhnya murni.
- Kuku yang disamarkan dengan inpainting masih terdeteksi pada 5 dari 18 foto; foto yang kukunya benar-benar tertutup belum diuji dengan foto nyata.
- Objek berwarna jenuh (mis. kotak merah/hijau) dapat terbaca sebagai kuku. Pada foto tangan utuh, potongan palsu kadang membuat hitungan lebih dari 5.
- Aturan "1, 4, atau 5 kuku" berarti foto dengan 2–3 kuku ditolak. Sistem tidak membedakan jempol dari jari lain (satu kuku tunggal dianggap jempol).
- Cek koin dapat mengira bentuk bulat lain sebagai koin; koin besar (radius > 10% sisi) tidak terdeteksi.
- Akurasi test didominasi sampel sintetis (37 dari 45 tidak layak) dan hanya 8 foto asli.
- Foto lebih beragam dan berlabel dari pemilik (target 50–100 customer) dan lebih banyak foto tim berlabel kuku akan memperbaiki detektor dan kalibrasi.

## Sumber data dan library
- Foto ukuran kuku milik tim dinail.co (hanya untuk capstone, tanpa wajah dan nama customer).
- **Model kuku dilatih dari dataset `nails_segmentation` (ejakunskas, Roboflow Universe, CC BY 4.0)**; sitasi di `data/public/README.md`. 11k Hands dan foto koin dari data tambahan DS hanya dipakai untuk verifikasi dan contoh negatif; tidak di-commit.
- Library layanan: OpenCV (opencv-python-headless, termasuk `cv2.dnn` untuk ONNX), MediaPipe Hands 0.10.14, NumPy, SciPy, pandas, scikit-learn, FastAPI, Uvicorn, python-multipart, Pydantic, httpx, jsonschema, pytest. PyTorch hanya untuk melatih (`experiments/`), tidak dibutuhkan di VPS.
- Fitur generatif AI dengan API proprietary (checklist Main Quest) **belum dikerjakan**, sengaja ditunda.

## Menjalankan
```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
- Web uji: `http://localhost:8000/` (unggah satu foto; tampil layak atau ditolak beserta alasan dan jumlah kuku)
- Dokumentasi API otomatis: `http://localhost:8000/docs`
- Variabel opsional: `MAX_UPLOAD_MB` (default 10), `API_KEY` (bila diisi, `/validate-photo` wajib header `X-API-Key`), `NAIL_MODEL` (jalur model ONNX)

### Endpoint
- `GET /health`
- `POST /validate-photo` (multipart: `file` JPG/PNG; opsional `coin_type`)

Respons: `is_eligible`, `rejection_reasons` (kode: `BLURRY`, `TILTED`, `NO_REFERENCE`, `NOT_A_HAND`, `NAILS_NOT_VISIBLE`, `NAIL_CUT_OFF`, `NAILS_INCOMPLETE`), `suggestions`, `checks`, `measurement`, `processing_time_ms`. Kontrak v1.2: `docs/api_contract.md`, `docs/openapi.json`, `docs/*.schema.json` (versi dari tim AI, belum disetujui FS).

## Deploy online (VPS pribadi)
Paket deploy ada di `deploy/` (systemd + nginx + skrip pasang + smoke test). Langkah lengkap di `deploy/DEPLOY.md`:
```bash
sudo bash deploy/setup_vps.sh
bash deploy/smoke_test.sh http://IP_VPS KUNCI_API foto.jpg
```
File `models/nail_unet.onnx` ikut di repo dan dibutuhkan layanan.

## Uji
```bash
python -m pytest tests -q                       # API, kontrak/schema, API key, halaman (sebagian butuh foto di data/raw)
cd tests/web && npm install && cd ../..          # sekali saja
uvicorn app.main:app --port 8000 &
node tests/web/test_page.mjs http://localhost:8000 data/raw/FOTO_012.jpg [foto_benda.jpg]
```
Hasil uji saat ini: 24 tes pytest lulus dan 13 pemeriksaan halaman web lulus (jsdom). Latensi di mesin pengembang: rata-rata 0,35 detik, maksimal 0,64 detik per foto (batas 10 detik); uji ulang di VPS. Jalur deploy (virtualenv bersih + nginx + API key + batas ukuran + rate limit) diuji lokal; deploy ke VPS sebenarnya belum dilakukan.

## Mereproduksi hasil
```bash
python scripts/build_dataset.py                           # sintetis + fitur -> results/features.csv
python scripts/evaluate.py D_reblur_per_sumbu 0.45        # kalibrasi + perbandingan; 0.45 = threshold ketajaman manual
python scripts/evaluate_test.py                           # evaluasi akhir (test)
```
Threshold final ada di `app/thresholds.json` (termasuk `sharp_nail` 0,40 dan `allowed_counts` 1/4/5).

## Struktur
```
app/          layanan FastAPI + halaman web (static/index.html) + schemas + thresholds.json
src/          preprocessing, checks, nails (detektor kuku), hand, hand_grabcut, features, synth
models/       nail_unet.onnx
scripts/      build_dataset, evaluate, evaluate_test
experiments/  nail_detector (skrip latih + catatan)
tests/        pytest (API, kontrak, halaman) + tests/web (jsdom)
data/         README, labels (foto mentah tidak disertakan)
results/      fitur, perbandingan, hasil test, kasus gagal, contoh sintetis
deploy/       systemd, nginx, setup_vps.sh, smoke_test.sh, DEPLOY.md
docs/         kontrak API v1.2, openapi.json, JSON Schema
```
