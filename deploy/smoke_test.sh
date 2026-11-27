#!/usr/bin/env bash
# Uji cepat layanan yang sudah berjalan.
#   bash deploy/smoke_test.sh http://IP_VPS KUNCI_API /path/foto.jpg
BASE="${1:?base url}"; KEY="${2:-}"; PHOTO="${3:?path foto}"
H=(); [ -n "$KEY" ] && H=(-H "X-API-Key: $KEY")
echo "-- /health";  curl -s -m 10 "$BASE/health"; echo
echo "-- tanpa key (harus 401 jika server memakai API key)"
curl -s -m 10 -o /dev/null -w "HTTP %{http_code}\n" -F "image=@$PHOTO;type=image/jpeg" -F "photo_type=thumb" "$BASE/v1/analyze"
echo "-- dengan key"
curl -s -m 20 -w "\nHTTP %{http_code}, total %{time_total}s\n" "${H[@]}" -F "image=@$PHOTO;type=image/jpeg" -F "photo_type=thumb" "$BASE/v1/analyze"
echo "-- file rusak (harus 422)"
echo "bukan gambar" > /tmp/rusak.jpg
curl -s -m 10 -o /dev/null -w "HTTP %{http_code}\n" "${H[@]}" -F "image=@/tmp/rusak.jpg;type=image/jpeg" "$BASE/v1/analyze"
