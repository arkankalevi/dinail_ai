# Layanan AI Validasi Foto Ukuran Kuku (Dinail.co)

Bagian AI dari Capstone Project Asah 2026 (tim A26-CS222), fitur milik Arkan Kalevi: **validasi kualitas foto ukuran** dan **layanan model AI yang dapat dipanggil aplikasi** (FastAPI). Kontrak API mengikuti dokumen dari Hima dan FS: `POST /v1/analyze` (lihat `docs/api_contract.md`).

## Permasalahan
Customer dinail.co mengirim foto jempol dan foto empat jari dengan koin sebagai patokan. Foto sering buram, miring, tanpa koin, bukan tangan, atau kukunya terpotong, sehingga konfirmasi lama dan ukuran berisiko meleset. Layanan ini memeriksa foto lebih dulu dan menolaknya dengan alasan dan saran perbaikan. Bila `coin` dikirim, layanan juga menghitung skala px/mm dan lebar kuku (mm) dari `nail_width_px`; saran nomor ukuran selalu `null` (tabel konversi pemilik belum ada).

## Revisi fitur: status penerapan
| # | Persyaratan | Penerapan |
|---|---|---|
| 1 | Dua jenis unggahan: jempol dan empat jari | field `photo_type` (`thumb` / `four_fingers`); halaman web punya dua pilihan. Bila tidak dikirim, jenis ditebak dari jumlah kuku |
| 2 | Foto miring, buram, tanpa koin, atau kuku terpotong ditolak dengan alasan | `quality.reasons` berisi alasan dan saran; kode di `quality.codes` |
| 3 | Empat jari: 4 jari terlihat, semua kuku jelas dan tidak terpotong | `four_fingers` butuh minimal 4 kuku terdeteksi dan tidak ada yang menyentuh tepi foto |
| 4 | Jempol: jempol dan kukunya terlihat | `thumb` butuh tepat 1 kuku terlihat; 3 atau lebih ditolak (`THUMB_TOO_MANY`) |
| 5 | Bukan foto tangan ditolak dengan alasan | tanpa kuku/tangan terdeteksi: `NOT_A_HAND` |
| 6 | Koin terlihat tidak boleh ditolak; tanpa koin ditolak | `NO_REFERENCE` hanya bila koin tidak ditemukan |
| 7 | Foto tajam, tidak miring: semua pemeriksaan Lulus | threshold longgar (ketajaman ≥ 0,35, miring ≤ 15 derajat); **tidak terjamin untuk semua foto**, lihat Batasan |

## Cara kerja
Foto di-decode (JPEG/PNG/WebP, koreksi EXIF) dan dikecilkan ke sisi terpanjang 1024 px untuk analisis; koordinat koin dikembalikan ke piksel gambar asli.

| Pemeriksaan | Metode |
|---|---|
| Kuku | **U-Net kecil (ONNX, OpenCV DNN)** menghasilkan peta peluang kuku (peluang ≥ 0,7). Komponen disaring: ukuran masuk akal, ≥ 0,5x komponen terbesar, keyakinan ≥ 0,85, bukan area koin. Komponen yang menyentuh tepi foto = kuku terpotong |
| Tangan | ada kuku terdeteksi, atau landmark MediaPipe Hands. Tanpa keduanya: `NOT_A_HAND`; tangan ada tetapi 0 kuku: `NAILS_NOT_VISIBLE` |
| Jenis foto | `thumb` butuh tepat 1 kuku; `four_fingers` butuh ≥ 4 kuku |
| Buram | ketajaman tanpa-referensi: seberapa banyak tepi kuat hilang bila gambar di-blur lagi, per sumbu (diambil yang terkecil agar blur gerak terdeteksi). Lulus bila skor ≥ 0,35 dan skor di area kuku ≥ 0,30 |
| Miring | orientasi gradien Sobel dilipat modulo 90 derajat, threshold 15 derajat |
| Koin patokan | `HoughCircles` (`HOUGH_GRADIENT_ALT`, radius 2%–16% sisi terpanjang) + dukungan tepi ≥ 0,45; lingkaran yang menimpa kuku atau tepat di ujung jari diabaikan; harus berpenampilan koin (relief cukup, tidak sejenuh kulit). Pengecekan sederhana |
| Skala dan ukuran | `scale = diameter_px / diameter_mm` (tabel diameter resmi), `width_mm = nail_width_px / scale` |

Detektor kuku: `experiments/nail_detector/README.md`.

## Penanganan data terbatas
Hanya 32 foto asli tim (16 jempol + 16 empat jari; nomor ganjil = jempol, genap = empat jari), tanpa foto tambahan dari pemilik.
1. Split per sesi (seed 42): train 8 sesi, val 4, test 4. Customer per sesi belum diketahui.
2. Contoh tidak layak dibuat sintetis dari foto di split yang sama: blur (Gaussian σ 1,5–6, blur gerak, resolusi rendah), rotasi 20–45 derajat, koin dihapus, tangan dihapus, frame dipotong di tengah kuku teratas. Contoh: `results/contoh_sintetis.jpg`. Total 167 gambar (32 asli, 135 sintetis); angka foto asli dan sintetis dilaporkan terpisah.
3. Detektor kuku dilatih dari dataset kuku publik (114 gambar) lalu disesuaikan dengan label semu dari foto tim sesi train dan 60 foto benda negatif.

## Perbandingan 4 konfigurasi ketajaman (metrik sama, kalibrasi di train, dibandingkan di val)
Hanya ukuran ketajaman global yang berbeda; pemeriksaan lain identik.

| Konfigurasi | Acc val | Precision | Recall | F1 | TN/FP/FN/TP |
|---|---|---|---|---|---|
| A. Laplacian lokal (p90) | 0,881 | 0,939 | 0,912 | 0,925 | 6/2/3/31 |
| B. Tenengrad (p95) | 0,881 | 0,939 | 0,912 | 0,925 | 6/2/3/31 |
| C. Laplacian global | 0,881 | 0,939 | 0,912 | 0,925 | 6/2/3/31 |
| **D. Re-blur per sumbu** | 0,881 | 0,939 | 0,912 | 0,925 | 6/2/3/31 |

**Keempatnya seri** di set val: kini keputusan lebih sering ditentukan oleh pemeriksaan kuku dan koin, bukan ketajaman. **Dipilih D** karena metrik berbasis varians Laplacian bergantung pada isi gambar dan meloloskan foto buram saat diuji langsung, sedangkan D memisahkan foto asli dari blur: foto asli median 0,64 (semua ≥ 0,40); blur Gaussian σ=1,5 median 0,30; σ≥2,5, blur gerak, dan resolusi rendah semuanya di bawah 0,35. Threshold 0,35 ditetapkan manual.

## Hasil di set test (threshold dibekukan; foto sintetis memakai jenis foto asalnya)
| Set | n | Accuracy | Precision | Recall | F1 | TN / FP / FN / TP |
|---|---|---|---|---|---|---|
| Test (semua) | 41 | 0,902 | 0,892 | 1,000 | 0,943 | 4 / 4 / 0 / 33 |

Confusion matrix (baris aktual layak/tidak layak, kolom prediksi layak/tidak layak): `[[4, 4], [0, 33]]`.
Recall per kategori tidak layak: blur, miring, tanpa koin, bukan tangan, dan kuku terpotong semuanya 1,00 (kuku terpotong hanya 1 sampel di test; lihat uji skenario di bawah).
**Dari 8 foto asli yang valid di test, hanya 4 lulus**: foto valid sering ditolak keliru. Kasus gagal: `results/kasus_gagal_test.csv`.

### Foto asli tim (32): 23 lulus, 9 ditolak
FOTO_006, 008, 010, 014, 026 (empat jari, hitungan kuku kurang), FOTO_019, 031 (jempol, ada dua kandidat kuku), FOTO_001 (kuku tidak terdeteksi), FOTO_024 (koin tidak ditemukan). Semuanya foto yang sebenarnya valid; penyebabnya kesalahan detektor.

### Uji skenario (skrip `scripts/scenario_check.py`, pada foto tim yang lulus)
| Skenario | Ditolak |
|---|---|
| Blur Gaussian σ=1,5 | 19 dari 22 |
| Blur Gaussian σ=2,5 | 22 dari 22 |
| Blur gerak 15 px | 22 dari 22 |
| Miring 25, 35, 45 derajat | 21 dari 22 (masing-masing) |
| Koin dihapus | 19 dari 22 |
| Dipotong di tengah kuku teratas (kuku terpotong) | 22 dari 22 |
| Jenis foto salah (empat jari dikirim sebagai jempol, dan sebaliknya) | 22 dari 22 |
| Satu kuku disamarkan pada foto empat jari | 11 dari 11 |
| Semua kuku disamarkan (kuku tidak terlihat) | 18 dari 22 |
| 40 foto benda nyata (koin di meja, tanpa tangan; tidak dipakai melatih) | 40 dari 40 |

## Batasan (jujur)
- **Foto valid tetap bisa ditolak.** Detektor kuku kecil dan dilatih dari data terbatas. Pada foto tim, 23 dari 32 foto valid lulus (sekitar 72%); foto empat jari paling sering ditolak karena jumlah kuku terdeteksi kurang dari 4. Jadi persyaratan "foto tajam, tidak miring harus selalu Lulus" belum terpenuhi untuk semua foto.
- **Koin:** koin ditemukan di 29–31 dari 32 foto tim. Tanpa koin, sekitar 15% foto masih lolos karena lingkaran lain (kain bermotif, kuku) terbaca sebagai koin. Koin aus atau berkilau dapat terlewat.
- **Ketajaman:** blur ringan (σ ≈ 1) bisa lolos; foto tajam beresolusi rendah atau berlatar polos bisa dinilai lebih lembut. Threshold dipilih dari foto tim.
- **Kuku disamarkan** (inpainting) masih lolos pada 4 dari 22; kuku yang benar-benar tertutup belum diuji dengan foto nyata.
- Objek berwarna jenuh dapat terbaca sebagai kuku; foto empat jari dengan jempol ikut terlihat bisa dihitung lebih dari empat kuku (tetap diterima).
- Akurasi test didominasi sampel sintetis dan hanya 8 foto asli; angka kecil dan set test sudah pernah dilihat saat pengembangan.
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
- Web uji: `http://localhost:8000/` (pilih jenis foto, unggah, tampil lulus atau ditolak beserta alasan)
- Dokumentasi API otomatis: `http://localhost:8000/docs`
- Variabel opsional: `MAX_UPLOAD_MB` (default 12), `API_KEY` (bila diisi, `/v1/analyze` wajib header `X-API-Key`), `NAIL_MODEL` (jalur model ONNX)

```bash
curl -X POST http://localhost:8000/v1/analyze -F "image=@foto.jpg;type=image/jpeg" -F "photo_type=four_fingers" -F "coin=500" -F "nail_width_px=80"
```

## Deploy online (VPS pribadi)
Paket deploy ada di `deploy/` (systemd + nginx + skrip pasang + smoke test). Langkah lengkap di `deploy/DEPLOY.md`:
```bash
sudo bash deploy/setup_vps.sh
bash deploy/smoke_test.sh http://IP_VPS KUNCI_API foto.jpg
```
File `models/nail_unet.onnx` ikut di repo dan dibutuhkan layanan. Deploy ke VPS sebenarnya belum dilakukan; jalur deploy diuji lokal sebelum perubahan endpoint ini dan perlu diuji ulang.

## Uji
```bash
python -m pytest tests -q                       # kontrak, validasi input, aturan kelayakan, halaman (sebagian butuh foto di data/raw)
cd tests/web && npm install && cd ../..          # sekali saja
uvicorn app.main:app --port 8000 &
node tests/web/test_page.mjs http://localhost:8000 data/raw/FOTO_012.jpg [foto_benda.jpg]
python scripts/scenario_check.py [folder_foto_benda] # uji skenario keluhan
```
Hasil uji saat ini: 33 tes pytest lulus dan 14 pemeriksaan halaman web lulus (jsdom). Latensi di mesin pengembang: rata-rata 0,38 detik, maksimal 0,66 detik per foto (batas 10 detik); uji ulang di VPS.

## Mereproduksi hasil
```bash
python scripts/build_dataset.py                           # sintetis + fitur -> results/features.csv
python scripts/evaluate.py D_reblur_per_sumbu 0.35        # perbandingan konfigurasi; 0.35 = threshold ketajaman manual
python scripts/evaluate_test.py                           # evaluasi akhir (test)
```
Threshold final: `app/thresholds.json`.

## Struktur
```
app/          layanan FastAPI (/v1/analyze) + halaman web + schemas + thresholds.json
src/          preprocessing, checks, nails (detektor kuku), hand, hand_grabcut, features, synth
models/       nail_unet.onnx
scripts/      build_dataset, evaluate, evaluate_test, scenario_check
experiments/  nail_detector (skrip latih + catatan)
tests/        pytest + tests/web (jsdom)
data/         README, labels (foto mentah tidak disertakan)
results/      fitur, perbandingan, hasil test, kasus gagal, contoh sintetis
deploy/       systemd, nginx, setup_vps.sh, smoke_test.sh, DEPLOY.md
docs/         kontrak API v2.0, openapi.json, JSON Schema
```
