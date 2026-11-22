# Kontrak API Layanan AI Validasi Foto, v1.1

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
{"status": "ok", "api_version": "1.1", "config": "D_reblur_per_sumbu", "auth_required": false}
```

## `POST /validate-photo`
`multipart/form-data`

| Field | Wajib | Nilai |
|---|---|---|
| `file` | ya | JPG atau PNG, maksimal 10 MB (`MAX_UPLOAD_MB`) |
| `coin_type` | tidak | Diteruskan ke slot ukur; belum dipakai |

Jenis foto (jempol/empat jari) **tidak lagi dikirim**; layanan tidak memakainya.

```bash
curl -X POST http://HOST:8000/validate-photo -H "X-API-Key: KUNCI_ANDA" -F "file=@foto.jpg;type=image/jpeg"
```

### Tiga hasil yang mungkin (HTTP 200)
| Kondisi | `is_eligible` | `review_required` | Tindakan back-end |
|---|---|---|---|
| Layak: tangan, jari, dan kuku terverifikasi utuh, koin ada, tajam, tidak miring | `true` | `false` | simpan dan tampilkan di antrean admin |
| Perlu cek manual: tangan terlihat tetapi jari/kuku belum bisa dipastikan utuh (`NAILS_UNVERIFIED` saja) | `false` | `true` | status konsultasi "menunggu cek manual"; jangan menolak customer |
| Ditolak: ada alasan lain | `false` | `false` | tampilkan `rejection_reasons[].message` dan `suggestions[]`, minta foto ulang |

### Contoh: layak
```json
{
  "api_version": "1.1", "status": "ok", "is_eligible": true, "review_required": false,
  "rejection_reasons": [], "suggestions": [],
  "checks": {
    "blur": {"passed": true, "score": 0.71},
    "tilt": {"passed": true, "angle_deg": 0.9},
    "hand_detected": {"passed": true},
    "nail_complete": {"passed": true, "verified": true},
    "reference_coin_present": {"passed": true}
  },
  "measurement": {"nail_width_mm": null, "suggested_size": null, "needs_admin_check": true},
  "processing_time_ms": 539
}
```

### Contoh: foto benda (bukan tangan)
```json
{
  "api_version": "1.1", "status": "ok", "is_eligible": false, "review_required": false,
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
    "nail_complete": {"passed": false, "verified": false},
    "reference_coin_present": {"passed": false}
  },
  "measurement": {"nail_width_mm": null, "suggested_size": null, "needs_admin_check": true},
  "processing_time_ms": 480
}
```
`rejection_reasons[i]` berpasangan dengan `suggestions[i]`.

### Aturan
- `blur.score` adalah skor ketajaman (0 sampai 1, makin besar makin tajam); lulus bila >= 0,45.
- **Semua pemeriksaan tangan dan kuku butuh bukti positif.** `hand_detected` lulus hanya bila tangan terdeteksi. `nail_complete.passed` lulus hanya bila jari dan kuku **terverifikasi** utuh (`verified: true`); bila tidak bisa diverifikasi, `verified: false` dan hasilnya perlu cek manual.
- `status` pada 200 selalu `"ok"`. Penolakan foto **bukan** error HTTP.
- `measurement` selalu ada; `nail_width_mm` dan `suggested_size` bernilai `null` sampai modul ukur tersambung; `needs_admin_check` selalu `true`.
- Kode alasan: `BLURRY`, `TILTED`, `NO_REFERENCE`, `NOT_A_HAND`, `NAIL_CUT_OFF`, `NAILS_UNVERIFIED`. Daftar bisa bertambah; tampilkan `message`, jangan gagal pada kode yang tidak dikenal.

### Respons error
`{"api_version": "1.1", "status": "error", "code": "...", "message": "..."}`

| HTTP | `code` | Kondisi |
|---|---|---|
| 400 | `INVALID_FILE` | file kosong, rusak, atau bukan gambar |
| 401 | `UNAUTHORIZED` | `X-API-Key` salah atau tidak ada (bila server memakai API key) |
| 413 | `FILE_TOO_LARGE` | melebihi batas ukuran |
| 415 | `UNSUPPORTED_TYPE` | bukan JPG/PNG |
| 500 | `INTERNAL_ERROR` | kegagalan tak terduga |

## Saran penanganan di back-end (Express)
- Simpan foto ke Supabase Storage lebih dulu, lalu panggil layanan ini.
- Layanan error, timeout, atau 5xx: set status konsultasi **"menunggu cek manual"** dan lanjutkan (rencana cadangan Project Plan).

## Riwayat versi
- **v1.1:** menghapus `photo_type`; menambah `review_required`, kode `NAILS_UNVERIFIED`, dan `checks.nail_complete.verified`; pemeriksaan tangan/kuku wajib bukti positif; metrik ketajaman diganti (skala 0 sampai 1).
- v1.0: versi pertama (menambah `api_version`, skema, `X-API-Key`, kode 401).
