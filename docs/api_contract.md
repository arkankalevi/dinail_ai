# Kontrak API Layanan AI Validasi Foto, v1.2

Versi dari tim AI (Arkan). Belum disetujui FS: kalau ada perubahan nama atau field, kabari dan versi dinaikkan.
Sumber kebenaran mesin: `docs/openapi.json` (juga di `/docs` dan `/openapi.json` pada server), `docs/response.schema.json`, `docs/error.schema.json`.

## Ringkasan
| | |
|---|---|
| Base URL | `http://<host>:8000` (atau domain VPS, lihat `deploy/DEPLOY.md`) |
| Autentikasi | Header `X-API-Key` bila server menyetel `API_KEY` |
| Pemanggil | Back-end Express (server ke server). Frontend tidak memanggil layanan ini langsung |
| Batas waktu | Layanan menargetkan < 10 detik per foto. Disarankan timeout klien 15 detik |
| Konkurensi | Satu foto diproses per waktu (antrean). Kirim berurutan |

## `GET /health`
```json
{"status": "ok", "api_version": "1.2", "config": "D_reblur_per_sumbu", "auth_required": false}
```

## `POST /validate-photo`
`multipart/form-data`

| Field | Wajib | Nilai |
|---|---|---|
| `file` | ya | JPG atau PNG, maksimal 10 MB (`MAX_UPLOAD_MB`) |
| `coin_type` | tidak | Diteruskan ke slot ukur; belum dipakai |

Jenis foto (jempol/empat jari) tidak dikirim; layanan menentukannya dari jumlah kuku yang terlihat.

```bash
curl -X POST http://HOST:8000/validate-photo -H "X-API-Key: KUNCI_ANDA" -F "file=@foto.jpg;type=image/jpeg"
```

### Aturan kelayakan
Foto **layak** (`is_eligible: true`) hanya bila semuanya terpenuhi:
1. Tajam, tidak miring.
2. Koin patokan terlihat.
3. Kuku terdeteksi, **semuanya utuh** (tidak menyentuh tepi foto), dan jumlahnya **1** (jempol), **4** (empat jari), atau **5** (semua jari).

Selain itu foto ditolak. Tidak ada status "cek manual" dari layanan ini.

### Contoh: layak (empat jari)
```json
{
  "api_version": "1.2", "status": "ok", "is_eligible": true,
  "rejection_reasons": [], "suggestions": [],
  "checks": {
    "blur": {"passed": true, "score": 0.711},
    "tilt": {"passed": true, "angle_deg": 0.9},
    "hand_detected": {"passed": true},
    "nail_complete": {"passed": true, "detected": 4, "complete": 4},
    "reference_coin_present": {"passed": true}
  },
  "measurement": {"nail_width_mm": null, "suggested_size": null, "needs_admin_check": true},
  "processing_time_ms": 1020
}
```

### Contoh: foto bukan tangan
```json
{
  "api_version": "1.2", "status": "ok", "is_eligible": false,
  "rejection_reasons": [
    {"code": "NO_REFERENCE", "message": "Koin patokan tidak terdeteksi."},
    {"code": "NOT_A_HAND", "message": "Tangan dan kuku tidak terdeteksi."}
  ],
  "suggestions": ["Letakkan koin utuh di samping tangan dan pastikan seluruh koin terlihat.",
                  "Foto harus memperlihatkan tangan dengan jari dan kuku yang jelas, bukan benda lain."],
  "checks": {
    "blur": {"passed": true, "score": 0.62},
    "tilt": {"passed": true, "angle_deg": 1.2},
    "hand_detected": {"passed": false},
    "nail_complete": {"passed": false, "detected": 0, "complete": 0},
    "reference_coin_present": {"passed": false}
  },
  "measurement": {"nail_width_mm": null, "suggested_size": null, "needs_admin_check": true},
  "processing_time_ms": 480
}
```
`rejection_reasons[i]` berpasangan dengan `suggestions[i]`.

### Kode alasan
| Kode | Arti |
|---|---|
| `BLURRY` | foto buram (skor ketajaman < 0,45, atau area kuku buram) |
| `TILTED` | foto miring |
| `NO_REFERENCE` | koin patokan tidak terdeteksi |
| `NOT_A_HAND` | tidak ada tangan atau kuku |
| `NAILS_NOT_VISIBLE` | tangan terdeteksi, tetapi kuku tidak terlihat |
| `NAIL_CUT_OFF` | ada kuku yang terpotong tepi foto |
| `NAILS_INCOMPLETE` | jumlah kuku utuh bukan 1, 4, atau 5 |

Daftar bisa bertambah; tampilkan `message`, jangan gagal pada kode yang tidak dikenal.

### Aturan lain
- `blur.score`: ketajaman 0 sampai 1 (makin besar makin tajam), lulus bila >= 0,45.
- `nail_complete.detected` = jumlah kuku terdeteksi, `complete` = jumlah yang utuh.
- `status` pada 200 selalu `"ok"`. Penolakan foto **bukan** error HTTP.
- `measurement` selalu ada; `nail_width_mm` dan `suggested_size` bernilai `null` sampai modul ukur tersambung; `needs_admin_check` selalu `true`.

### Respons error
`{"api_version": "1.2", "status": "error", "code": "...", "message": "..."}`

| HTTP | `code` | Kondisi |
|---|---|---|
| 400 | `INVALID_FILE` | file kosong, rusak, atau bukan gambar |
| 401 | `UNAUTHORIZED` | `X-API-Key` salah atau tidak ada (bila server memakai API key) |
| 413 | `FILE_TOO_LARGE` | melebihi batas ukuran |
| 415 | `UNSUPPORTED_TYPE` | bukan JPG/PNG |
| 500 | `INTERNAL_ERROR` | kegagalan tak terduga |

## Saran penanganan di back-end (Express)
- Simpan foto ke Supabase Storage lebih dulu, lalu panggil layanan ini.
- `is_eligible: false`: tampilkan `rejection_reasons[].message` dan `suggestions[]`, minta foto ulang.
- Layanan error, timeout, atau 5xx: set status konsultasi **"menunggu cek manual"** dan lanjutkan (rencana cadangan Project Plan).

## Riwayat versi
- **v1.2:** deteksi kuku sungguhan (U-Net); `nail_complete` kini berisi `detected` dan `complete`; kode baru `NAILS_NOT_VISIBLE` dan `NAILS_INCOMPLETE`; status "cek manual" (`review_required`, `NAILS_UNVERIFIED`) dihapus; kelayakan mensyaratkan 1, 4, atau 5 kuku utuh.
- v1.1: menghapus `photo_type`; menambah `review_required` dan `NAILS_UNVERIFIED` (dicabut di v1.2).
- v1.0: versi pertama.
