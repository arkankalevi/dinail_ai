# Kontrak API Layanan AI Validasi Foto, v1.0

Versi dari tim AI (Arkan). Belum disetujui FS: kalau ada perubahan nama atau field, kabari dan versi dinaikkan.
Sumber kebenaran mesin: `docs/openapi.json` (juga tersedia di `/docs` dan `/openapi.json` pada server), `docs/response.schema.json`, dan `docs/error.schema.json`.

## Ringkasan
| | |
|---|---|
| Base URL | `http://<host>:8000` (atau domain VPS, lihat `deploy/DEPLOY.md`) |
| Autentikasi | Header `X-API-Key` bila server menyetel `API_KEY`. Tanpa `API_KEY` di server, tidak diperlukan. |
| Pemanggil | Back-end Express (server ke server). Frontend tidak memanggil layanan ini langsung. |
| Batas waktu | Layanan menargetkan < 10 detik per foto. Disarankan timeout klien 15 detik. |
| Konkurensi | Satu foto diproses per waktu (antrean). Kirim berurutan. |

## `GET /health`
```json
{"status": "ok", "api_version": "1.0", "config": "C_laplacian_global", "auth_required": false}
```

## `POST /validate-photo`
`multipart/form-data`

| Field | Wajib | Nilai |
|---|---|---|
| `file` | ya | JPG atau PNG, maksimal 10 MB (`MAX_UPLOAD_MB`) |
| `photo_type` | tidak | `thumb` atau `four_fingers` (dicatat saja, belum memengaruhi pemeriksaan) |
| `coin_type` | tidak | Diteruskan ke slot ukur; belum dipakai |

Contoh:
```bash
curl -X POST http://HOST:8000/validate-photo \
  -H "X-API-Key: KUNCI_ANDA" \
  -F "file=@foto_jempol.jpg;type=image/jpeg" -F "photo_type=thumb"
```

### Respons 200: foto layak
```json
{
  "api_version": "1.0",
  "status": "ok",
  "is_eligible": true,
  "rejection_reasons": [],
  "suggestions": [],
  "checks": {
    "blur": {"passed": true, "score": 424.77},
    "tilt": {"passed": true, "angle_deg": 0.9},
    "hand_detected": {"passed": true},
    "nail_complete": {"passed": true},
    "reference_coin_present": {"passed": true}
  },
  "measurement": {"nail_width_mm": null, "suggested_size": null, "needs_admin_check": true},
  "processing_time_ms": 539
}
```

### Respons 200: foto ditolak
```json
{
  "api_version": "1.0",
  "status": "ok",
  "is_eligible": false,
  "rejection_reasons": [{"code": "BLURRY", "message": "Foto buram."}],
  "suggestions": ["Tahan HP dengan stabil dan pastikan fokus sebelum memotret."],
  "checks": {
    "blur": {"passed": false, "score": 11.3},
    "tilt": {"passed": true, "angle_deg": 1.2},
    "hand_detected": {"passed": true},
    "nail_complete": {"passed": true},
    "reference_coin_present": {"passed": true}
  },
  "measurement": {"nail_width_mm": null, "suggested_size": null, "needs_admin_check": true},
  "processing_time_ms": 610
}
```
`rejection_reasons[i]` berpasangan dengan `suggestions[i]` (indeks sama).

### Aturan
- `status` pada 200 selalu `"ok"`. Penolakan foto **bukan** error HTTP: `is_eligible` yang menentukan.
- `measurement` selalu ada. `nail_width_mm` dan `suggested_size` bernilai `null` sampai modul ukur tersambung; `needs_admin_check` selalu `true`. Ukuran tetap dicek admin.
- Kode alasan: `BLURRY`, `TILTED`, `NO_REFERENCE`, `NAIL_CUT_OFF`, `NOT_A_HAND`. Daftar bisa bertambah, jadi klien sebaiknya menampilkan `message` dan tidak gagal pada kode yang tidak dikenal.
- Deteksi `NAIL_CUT_OFF` belum andal (lihat README, bagian batasan). Jangan jadikan satu-satunya penentu.

### Respons error
`{"api_version": "1.0", "status": "error", "code": "...", "message": "..."}`

| HTTP | `code` | Kondisi |
|---|---|---|
| 400 | `INVALID_FILE` | file kosong, rusak, bukan gambar, atau `photo_type` tidak valid |
| 401 | `UNAUTHORIZED` | `X-API-Key` salah atau tidak ada (hanya bila server memakai API key) |
| 413 | `FILE_TOO_LARGE` | melebihi batas ukuran |
| 415 | `UNSUPPORTED_TYPE` | bukan JPG/PNG |
| 500 | `INTERNAL_ERROR` | kegagalan tak terduga |

## Saran penanganan di back-end (Express)
- Simpan foto ke Supabase Storage lebih dulu, lalu panggil layanan ini.
- Bila layanan error, timeout, atau 5xx: set status konsultasi **"menunggu cek manual"** dan lanjutkan (rencana cadangan di Project Plan). Jangan menolak customer.
- Bila `is_eligible: false`: tampilkan `rejection_reasons[].message` dan `suggestions[]` ke customer agar foto diulang.
- Bila `is_eligible: true`: simpan hasil ke konsultasi dan tampilkan di antrean admin (field `measurement` null berarti ukuran diisi admin).

## Riwayat versi
- v1.0: versi pertama; menambah `api_version`, skema Pydantic, header `X-API-Key` opsional, kode 401. Draf sebelumnya (v0, belum dipakai FS) tidak memuat `api_version`.
