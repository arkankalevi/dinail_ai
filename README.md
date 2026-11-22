# Layanan AI Validasi Foto Ukuran Kuku (Dinail.co)

Bagian AI dari Capstone Project Asah 2026 (tim A26-CS222), fitur milik Arkan Kalevi: **validasi kualitas foto ukuran** dan **layanan model AI yang dapat dipanggil aplikasi** (FastAPI).

## Permasalahan
Customer dinail.co mengirim foto jempol dan empat jari dengan koin sebagai patokan. Foto sering buram, miring, tanpa koin, atau kukunya terpotong, sehingga konfirmasi lama dan ukuran berisiko meleset. Layanan ini memeriksa foto lebih dulu dan menolaknya dengan alasan dan saran perbaikan.

Yang **tidak** dikerjakan di repo ini: deteksi koin lengkap dan saran nomor ukuran (modul AI lain). Hasil ukur di respons API berupa slot `measurement` berisi `null` dan `needs_admin_check: true`.

## Cara kerja
Foto di-decode (koreksi EXIF), dikecilkan ke sisi terpanjang 1024 px, lalu diperiksa:

| Pemeriksaan | Metode (OpenCV / MediaPipe) |
|---|---|
| Buram | Varians Laplacian global (konfigurasi terpilih) |
| Miring | Orientasi gradien Sobel dilipat modulo 90 derajat |
| Tanpa patokan | `HoughCircles` (`HOUGH_GRADIENT_ALT`) + dukungan tepi (pengecekan sederhana, bukan pengukur skala). Lingkaran di ujung jari (landmark MediaPipe) diabaikan |
| Bukan tangan | Tidak ada landmark MediaPipe Hands dan luas mask tangan sangat kecil (mask: warna meja di sekitar koin + GrabCut) |
| Kuku terpotong | Ujung jari dari landmark MediaPipe berada di margin tepi frame atau di luar frame |

## Penanganan data terbatas
Hanya 32 foto asli (16 sesi, hampir semuanya layak), dan tidak ada foto tambahan dari pemilik. Maka:
1. Split per sesi (seed 42): train 8 sesi, val 4, test 4. Customer per sesi belum diketahui.
2. Contoh tidak layak dibuat sintetis dengan OpenCV/NumPy dari foto di split yang sama (blur, rotasi, koin dihapus, tangan dihapus, frame dipotong di ujung jari). Contoh: `results/contoh_sintetis.jpg`.
3. Total 179 gambar (32 asli, 147 sintetis). Angka foto asli dan sintetis dilaporkan terpisah.

## Perbandingan 3 konfigurasi (metrik sama, kalibrasi di train, dibandingkan di val)
Hanya ukuran ketajaman yang berbeda; pemeriksaan lain identik.

| Konfigurasi | Acc | Precision | Recall | F1 | Spesifisitas foto asli | TN/FP/FN/TP |
|---|---|---|---|---|---|---|
| A. Laplacian lokal (p90) | 0,867 | 0,943 | 0,892 | 0,917 | 0,75 | 6/2/4/33 |
| B. Tenengrad (p95) | 0,800 | 0,833 | 0,946 | 0,886 | 0,12 | 1/7/2/35 |
| C. Laplacian global | 0,844 | 0,969 | 0,838 | 0,899 | 0,88 | 7/1/6/31 |

**Dipilih: C** (keputusan tim). Presisi tertinggi dan paling jarang salah menolak foto layak asli (spesifisitas 0,88). A sedikit lebih unggul di F1 tetapi threshold-nya tinggi dan lebih sering menolak foto asli yang agak lembut. B menolak hampir semua foto asli.

## Hasil akhir di set test (threshold dibekukan, tidak disetel di test)
| Set | n | Accuracy | Precision | Recall | F1 | TN / FP / FN / TP |
|---|---|---|---|---|---|---|
| Test (semua) | 45 | 0,800 | 0,912 | 0,838 | 0,873 | 5 / 3 / 6 / 31 |

Confusion matrix (baris aktual layak/tidak layak, kolom prediksi layak/tidak layak): `[[5, 3], [6, 31]]`.
Recall per kategori: blur 1,00 | miring 1,00 | bukan tangan 1,00 | tanpa koin 0,88 | **kuku terpotong 0,00**.
Foto asli saja (8 foto layak): 5 diterima, 3 ditolak keliru.
Daftar kasus gagal: `results/kasus_gagal_test.csv`.

## Batasan model (jujur)
- Akurasi 0,80 tepat di target minimal, dan didominasi sampel sintetis (37 dari 45). Estimasi pada foto asli hanya dari 8 foto, jadi kasar.
- **Kuku terpotong tidak terdeteksi andal** (recall 0,00 di test). MediaPipe hanya mendeteksi sekitar setengah foto karena foto kita memperlihatkan jari tanpa telapak. Cek berbasis mask segmentasi tidak memisahkan foto layak dan terpotong sehingga dimatikan.
- FOTO_001 dan FOTO_002 (kontras rendah) ditolak sebagai buram, dan koin pucat di FOTO_023 serta koin aus di FOTO_027 tidak terdeteksi. Perlu dicek apakah label "layak" untuk foto itu tepat.
- Pengecekan koin dapat mengira kuku atau bentuk bulat lain sebagai koin (6 dari 32 sampel tanpa-koin sintetis lolos).
- Foto sintetis punya artefak yang berbeda dari foto buruk asli customer.
- Foto lebih beragam dari pemilik (target 50–100 customer) akan memperbaiki kalibrasi dan evaluasi.

## Sumber data dan library
- Data: foto ukuran kuku milik tim dinail.co (hanya untuk capstone, tanpa wajah dan nama customer). Dataset publik dari DS (`03_dataset_publik`) baru berisi daftar dan skrip unduh, belum dipakai.
- Library: OpenCV (opencv-python-headless), MediaPipe Hands 0.10.14, NumPy, pandas, scikit-learn, FastAPI, Uvicorn, python-multipart, Pydantic, httpx, jsonschema, pytest.
- Fitur generatif AI dengan API proprietary (checklist Main Quest) **belum dikerjakan**, sengaja ditunda.

## Menjalankan
```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
- Web uji: `http://localhost:8000/`
- Dokumentasi API otomatis: `http://localhost:8000/docs`
- Variabel opsional: `MAX_UPLOAD_MB` (default 10), `API_KEY` (bila diisi, `/validate-photo` wajib header `X-API-Key`)

### Endpoint
- `GET /health`
- `POST /validate-photo` (multipart: `file` JPG/PNG; opsional `photo_type` = `thumb`|`four_fingers`, `coin_type`)

Respons: `is_eligible`, `rejection_reasons` (kode: `BLURRY`, `TILTED`, `NO_REFERENCE`, `NAIL_CUT_OFF`, `NOT_A_HAND`), `suggestions`, `checks`, `measurement`, `processing_time_ms`. Error: 400 `INVALID_FILE`, 401 `UNAUTHORIZED`, 413 `FILE_TOO_LARGE`, 415 `UNSUPPORTED_TYPE`, 500 `INTERNAL_ERROR`. Kontrak lengkap v1.0 di `docs/api_contract.md`, `docs/openapi.json`, dan `docs/*.schema.json` (versi dari tim AI, belum disetujui FS).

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
node tests/web/test_page.mjs http://localhost:8000 data/raw/FOTO_006.jpg
```
Hasil uji saat ini: 16 tes pytest lulus, 9 pemeriksaan halaman web lulus (jsdom), dan jalur deploy (virtualenv bersih + nginx reverse proxy + API key + batas ukuran + rate limit) berhasil diuji secara lokal. Deploy ke VPS sebenarnya belum dilakukan.
Latensi di mesin pengembang: rata-rata 0,72 detik, maksimal 1,73 detik per foto (batas 10 detik). Uji ulang di VPS tim.

## Mereproduksi hasil
```bash
python scripts/build_dataset.py                  # sintetis + fitur -> results/features.csv
python scripts/evaluate.py C_laplacian_global    # kalibrasi + perbandingan (train/val)
cp results/thresholds.json app/thresholds.json
python scripts/evaluate_test.py                  # evaluasi akhir (test)
```

## Struktur
```
app/        layanan FastAPI + halaman web (static/index.html) + schemas + thresholds.json
src/        preprocessing, checks, hand, hand_grabcut, features, synth
scripts/    build_dataset, evaluate, evaluate_test
tests/      pytest (API, kontrak, halaman) + tests/web (jsdom)
data/       README, labels (foto mentah tidak disertakan)
results/    fitur, perbandingan, hasil test, kasus gagal, contoh sintetis
deploy/     systemd, nginx, setup_vps.sh, smoke_test.sh, DEPLOY.md
docs/       kontrak API v1.0, openapi.json, JSON Schema
```
