# Layanan AI Validasi Foto Ukuran Kuku (Dinail.co)

Bagian AI dari Capstone Project Asah 2026 (tim A26-CS222), fitur milik Arkan Kalevi: **validasi kualitas foto ukuran** dan **layanan model AI yang dapat dipanggil aplikasi** (FastAPI). Kontrak API mengikuti dokumen dari Hima dan FS: `POST /v1/analyze` (lihat `docs/api_contract.md`).

## Permasalahan
Customer dinail.co mengirim foto jempol dan foto empat jari dengan koin sebagai patokan. Foto sering buram, miring, tanpa koin, bukan tangan, atau kukunya terpotong, sehingga konfirmasi lama dan ukuran berisiko meleset. Layanan ini memeriksa foto lebih dulu dan menolaknya dengan alasan dan saran perbaikan. Bila `coin` dikirim, layanan juga menghitung skala px/mm dan lebar kuku (mm) dari `nail_width_px`; saran nomor ukuran selalu `null` (tabel konversi pemilik belum ada).

## Revisi terbaru: status penerapan
| # | Persyaratan | Penerapan |
|---|---|---|
| 1 | Foto benda (bukan tangan/jari/kuku) ditolak; pemeriksaan "tangan terdeteksi" tidak boleh lulus. **Model dilatih dengan dataset open source gratis** | `src/handcls.py`: MobileNetV3-small pralatih ImageNet + kepala logistik yang dilatih dari dataset open source; akurasi uji tertahan 306 dari 308 (99,4%). Foto benda: `NOT_A_HAND`, `checks.hand.pass = false`. Detail: `experiments/hand_classifier/` |
| 2 | Foto empat jari, ada koin, tajam, tidak miring, jenis "empat jari": semua pemeriksaan lulus, termasuk kuku utuh | 29 dari 32 foto tim lulus dengan jenis fotonya (lihat hasil); 3 foto valid masih ditolak keliru (Batasan) |
| 3 | Foto empat jari dengan jenis "jempol": tetap terdeteksi 4 kuku, bukan 1 | `checks.nails.detected` melaporkan jumlah sebenarnya; ditolak `THUMB_TOO_MANY` dengan pesan "Terdeteksi 4 kuku, bukan 1 kuku jempol" |
| 4 | Foto buram ditolak, pemeriksaan tidak dilanjutkan, customer diminta upload ulang dengan syarat foto berikutnya | pemeriksaan berhenti di ketajaman; item lain `skipped`; pesan unggah ulang berisi syarat: tidak miring/blur/buram, kuku terlihat dan tidak terpotong, ada koin patokan |

Persyaratan sebelumnya (dua jenis foto, miring/tanpa koin/kuku terpotong ditolak, koin terlihat tidak boleh ditolak, kontrak `/v1/analyze`) tetap berlaku.

## Urutan pemeriksaan
Pemeriksaan berhenti di tahap pertama yang gagal:
1. **Ketajaman** (skor ≥ 0,35). Buram: `BLURRY`, sisanya tidak diperiksa, customer diminta upload ulang.
2. **Foto tangan** (peluang tangan ≥ 0,7). Bukan tangan: `NOT_A_HAND`, sisanya tidak diperiksa.
3. **Miring** (≤ 15 derajat), **koin patokan**, dan **kuku** (jumlah, tidak terpotong, sesuai jenis foto).

## Cara kerja
Foto di-decode (JPEG/PNG/WebP, koreksi EXIF) dan dikecilkan ke sisi terpanjang 1024 px untuk analisis; koordinat koin dikembalikan ke piksel gambar asli.

| Pemeriksaan | Metode |
|---|---|
| Buram | ketajaman tanpa-referensi: seberapa banyak tepi kuat hilang bila gambar di-blur lagi, per sumbu (diambil yang terkecil agar blur gerak terdeteksi). Lulus bila skor ≥ 0,35 (dan ≥ 0,30 di area kuku) |
| Foto tangan | **pengklasifikasi tangan vs benda** (ONNX via OpenCV DNN), dilatih dari dataset open source; lulus bila peluang ≥ 0,7 |
| Kuku | **U-Net kecil (ONNX, OpenCV DNN)** menghasilkan peta peluang kuku (≥ 0,7); komponen disaring (ukuran, ≥ 0,5x komponen terbesar, keyakinan ≥ 0,85, bukan area koin). Pada foto empat jari, landmark MediaPipe Hands (ujung telunjuk sampai kelingking, ≥ 3% dari tepi) yang punya bukti kuku ikut menegaskan jumlah kuku. Komponen yang menyentuh tepi foto = kuku terpotong |
| Jenis foto | `thumb` butuh tepat 1 kuku (dua kandidat berjauhan, ≥ 5 radius kuku, dianggap 1 kuku + bercak); `four_fingers` butuh ≥ 4 kuku; 3 atau lebih pada `thumb` ditolak |
| Miring | orientasi gradien Sobel dilipat modulo 90 derajat, threshold 15 derajat |
| Koin patokan | `HoughCircles` (`HOUGH_GRADIENT_ALT`, radius 2%–16% sisi terpanjang), dukungan tepi ≥ 0,40; peringkat berdasarkan penampilan koin (relief tinggi, keabu-abuan) lalu dukungan tepi; lingkaran di ujung jari diabaikan. Pengecekan sederhana |
| Skala dan ukuran | `scale = diameter_px / diameter_mm` (tabel diameter resmi), `width_mm = nail_width_px / scale` |

Pengklasifikasi tangan: `experiments/hand_classifier/README.md`. Detektor kuku: `experiments/nail_detector/README.md`.

## Penanganan data terbatas
Hanya 32 foto asli tim (16 jempol + 16 empat jari; nomor ganjil = jempol, genap = empat jari), tanpa foto tambahan dari pemilik.
1. Split per sesi (seed 42): train 8 sesi, val 4, test 4. Customer per sesi belum diketahui.
2. Contoh tidak layak dibuat sintetis dari foto di split yang sama: blur, rotasi 20–45 derajat, koin dihapus, tangan dihapus, frame dipotong di tengah kuku teratas. Contoh: `results/contoh_sintetis.jpg`. Total 167 gambar (32 asli, 135 sintetis); angka foto asli dan sintetis dilaporkan terpisah.
3. Detektor kuku dilatih dari dataset kuku publik lalu disesuaikan dengan label semu foto tim sesi train; pengklasifikasi tangan dilatih dari dataset open source (`data/public/README.md`).

## Perbandingan 4 konfigurasi ketajaman (metrik sama, kalibrasi di train, dibandingkan di val n=42)
Hanya ukuran ketajaman global yang berbeda; pemeriksaan lain identik.

| Konfigurasi | Acc val | Precision | Recall | F1 | TN/FP/FN/TP |
|---|---|---|---|---|---|
| A. Laplacian lokal (p90) | 0,976 | 1,000 | 0,971 | 0,985 | 8/0/1/33 |
| B. Tenengrad (p95) | 0,952 | 1,000 | 0,941 | 0,970 | 8/0/2/32 |
| C. Laplacian global | 0,976 | 1,000 | 0,971 | 0,985 | 8/0/1/33 |
| **D. Re-blur per sumbu** | 0,976 | 1,000 | 0,971 | 0,985 | 8/0/1/33 |

Di set val yang kecil, A, C, dan D sama. **Dipilih D** karena metrik berbasis varians Laplacian bergantung pada isi gambar dan meloloskan foto buram saat diuji langsung, sedangkan D memisahkan foto asli dari blur: foto asli median 0,64 (semua ≥ 0,40); blur Gaussian σ=1,5 median 0,30; σ≥2,5, blur gerak, dan resolusi rendah semuanya di bawah 0,35. Threshold 0,35 ditetapkan manual.

## Hasil di set test (threshold dibekukan; foto sintetis memakai jenis foto asalnya)
| Set | n | Accuracy | Precision | Recall | F1 | TN / FP / FN / TP |
|---|---|---|---|---|---|---|
| Test (semua) | 41 | 0,951 | 0,943 | 1,000 | 0,971 | 6 / 2 / 0 / 33 |

Confusion matrix (baris aktual layak/tidak layak, kolom prediksi layak/tidak layak): `[[6, 2], [0, 33]]`. Recall per kategori tidak layak (blur, miring, tanpa koin, bukan tangan, kuku terpotong): 1,00 semuanya (kuku terpotong hanya 1 sampel di test).
**Dari 8 foto asli valid di test, 6 lulus.** Kasus gagal: `results/kasus_gagal_test.csv`.

### Foto asli tim (32): 29 lulus, 3 ditolak
FOTO_001 (jempol, kuku tidak terdeteksi), FOTO_008 (empat jari, 2 kuku terdeteksi), FOTO_014 (empat jari, 3 kuku terdeteksi). Ketiganya foto valid.

### Uji skenario (skrip `scripts/scenario_check.py`, pada 29 foto tim yang lulus)
| Skenario | Ditolak |
|---|---|
| Blur Gaussian σ=1,5 | 25 dari 29 |
| Blur Gaussian σ=2,5 | 29 dari 29 |
| Blur gerak 15 px | 29 dari 29 |
| Miring 25, 35, 45 derajat | 28 dari 29 (masing-masing) |
| Koin dihapus | 26 dari 29 |
| Dipotong di tengah kuku teratas (kuku terpotong) | 28 dari 29 |
| Jenis foto salah (empat jari dikirim sebagai jempol, dan sebaliknya) | 29 dari 29 |
| Semua kuku disamarkan (kuku tidak terlihat) | 22 dari 29 |
| Satu kuku disamarkan pada foto empat jari | **7 dari 16** |
| 40 foto benda nyata (koin di meja, tanpa tangan; tidak dipakai melatih) | 40 dari 40 (`NOT_A_HAND`) |

## Batasan (jujur)
- **Foto valid masih bisa ditolak:** 3 dari 32 foto tim (91% lulus). Foto empat jari yang kukunya berdekatan atau berkontras rendah, dan jempol di latar polos berkontras rendah, paling berisiko. Angka ini dari foto yang sama dengan tempat parameter dipilih, jadi optimistis; foto customer baru bisa berbeda.
- **Kuku kurang lengkap yang disamarkan sering lolos pada foto empat jari** (hanya 7 dari 16 ditolak): penegasan ujung jari MediaPipe dan detektor kuku menganggap bercak kulit di ujung jari sebagai kuku. Ini hasil pertukaran dengan naiknya foto valid yang lulus (dari 22 menjadi 29 dari 32). Pada foto nyata, jari yang terpotong tepi foto ditolak (28 dari 29).
- **Koin:** koin ditemukan di 32 dari 32 foto tim. Tanpa koin, sekitar 10% foto masih lolos karena lingkaran lain (kain bermotif, kuku) terbaca sebagai koin.
- **Ketajaman:** blur ringan (σ ≈ 1) bisa lolos; foto tajam berlatar polos atau beresolusi rendah bisa dinilai lebih lembut. Threshold dipilih dari foto tim.
- **Pengklasifikasi tangan** dilatih dari data negatif yang kecil (~230 gambar); benda dengan tampilan sangat berbeda belum teruji. Foto close-up satu kuku kadang dinilai bukan tangan.
- Jenis foto salah: satu foto empat jari yang hanya terhitung 2 kuku dapat diterima sebagai jempol (terlihat pada uji penuh 31 dari 32).
- Akurasi test didominasi sampel sintetis dan hanya 8 foto asli; set test sudah pernah dilihat saat pengembangan.
- Foto lebih beragam dan berlabel dari pemilik (target 50–100 customer) dan foto benda sehari-hari yang lebih beragam akan memperbaiki hasil.

## Sumber data dan library
- Foto ukuran kuku milik tim dinail.co (hanya untuk capstone, tanpa wajah dan nama customer).
- Dataset open source (rincian dan lisensi di `data/public/README.md`): nails_segmentation (CC BY 4.0), Sign-Language-Digits (Apache-2.0), 11k Hands, foto koin dari DS, contoh OpenCV dan scikit-image; bobot MobileNetV3 pralatih ImageNet (timm, Apache-2.0). Data tidak di-commit.
- Library layanan: OpenCV (opencv-python-headless, termasuk `cv2.dnn` untuk ONNX), MediaPipe Hands 0.10.14, NumPy, SciPy, pandas, scikit-learn, FastAPI, Uvicorn, python-multipart, Pydantic, httpx, jsonschema, pytest. PyTorch dan timm hanya untuk melatih (`experiments/`), tidak dibutuhkan di VPS.
- Fitur generatif AI dengan API proprietary (checklist Main Quest) **belum dikerjakan**, sengaja ditunda.

## Menjalankan
```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
- Web uji: `http://localhost:8000/` (pilih jenis foto, unggah, tampil lulus atau ditolak beserta alasan; pemeriksaan yang dilewati tampil "Tidak diperiksa")
- Dokumentasi API otomatis: `http://localhost:8000/docs`
- Variabel opsional: `MAX_UPLOAD_MB` (default 12), `API_KEY` (bila diisi, `/v1/analyze` wajib header `X-API-Key`), `NAIL_MODEL`, `HAND_MODEL` (jalur model ONNX)

```bash
curl -X POST http://localhost:8000/v1/analyze -F "image=@foto.jpg;type=image/jpeg" -F "photo_type=four_fingers" -F "coin=500" -F "nail_width_px=80"
```

## Deploy online (VPS pribadi)
Paket deploy ada di `deploy/` (systemd + nginx + skrip pasang + smoke test). Langkah lengkap di `deploy/DEPLOY.md`:
```bash
sudo bash deploy/setup_vps.sh
bash deploy/smoke_test.sh http://IP_VPS KUNCI_API foto.jpg
```
File `models/nail_unet.onnx` dan `models/hand_cls.onnx` ikut di repo dan dibutuhkan layanan. Deploy ke VPS sebenarnya belum dilakukan; jalur deploy diuji lokal sebelum perubahan endpoint dan model ini dan perlu diuji ulang.

## Uji
```bash
python -m pytest tests -q                       # kontrak, validasi input, aturan kelayakan, halaman (sebagian butuh foto di data/raw)
cd tests/web && npm install && cd ../..          # sekali saja
uvicorn app.main:app --port 8000 &
node tests/web/test_page.mjs http://localhost:8000 data/raw/FOTO_012.jpg [foto_benda.jpg] [foto_buram.jpg]
python scripts/scenario_check.py [folder_foto_benda] # uji skenario keluhan
```
Hasil uji saat ini: 35 tes pytest lulus dan 17 pemeriksaan halaman web lulus (jsdom). Latensi di mesin pengembang: rata-rata 0,30 detik, maksimal 0,48 detik per foto (batas 10 detik); uji ulang di VPS.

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
src/          preprocessing, checks, nails (detektor kuku), handcls (pengklasifikasi tangan), hand, hand_grabcut, features, synth
models/       nail_unet.onnx, hand_cls.onnx
scripts/      build_dataset, evaluate, evaluate_test, scenario_check
experiments/  nail_detector, hand_classifier (skrip latih + catatan)
tests/        pytest + tests/web (jsdom)
data/         README, labels, public/README (foto mentah tidak disertakan)
results/      fitur, perbandingan, hasil test, kasus gagal, contoh sintetis
deploy/       systemd, nginx, setup_vps.sh, smoke_test.sh, DEPLOY.md
docs/         kontrak API v2.1, openapi.json, JSON Schema
```
