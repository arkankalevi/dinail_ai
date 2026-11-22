# Deploy ke VPS pribadi (Ubuntu 22.04/24.04)

Arsitektur: `internet -> nginx (port 80/443) -> uvicorn (127.0.0.1:8000) -> aplikasi FastAPI`, dikelola systemd (otomatis hidup ulang).
Hosting ini sesuai Project Plan (layanan AI FastAPI di VPS pribadi tim).

Rekomendasi minimum: 2 vCPU, 2 GB RAM (model MediaPipe dan OpenCV berjalan di CPU).

## 1. Ambil proyek di VPS
**Cara A: dari GitHub (disarankan).** Untuk repo privat, buat Personal Access Token (GitHub > Settings > Developer settings > Fine-grained tokens, izin `Contents: Read-only` untuk repo ini):
```bash
ssh USER@IP_VPS
git clone https://github.com/USERNAME/NAMA_REPO.git ~/dinail_ai_service
# saat diminta password, tempel token (bukan password akun)
```
Atau pakai deploy key SSH: `ssh-keygen -t ed25519`, tambahkan `~/.ssh/id_ed25519.pub` di Settings > Deploy keys repo, lalu `git clone git@github.com:USERNAME/NAMA_REPO.git`.

**Cara B: tanpa GitHub.** Dari laptop (folder proyek, tanpa `data/raw`):
```bash
scp -r dinail_ai_service  USER@IP_VPS:~/
```
Update berikutnya (Cara A): `cd ~/dinail_ai_service && git pull && sudo bash deploy/setup_vps.sh`.

## 2. Pasang
```bash
ssh USER@IP_VPS
cd ~/dinail_ai_service
sudo bash deploy/setup_vps.sh
```
Skrip akan: memasang paket (python3-venv, nginx), membuat pengguna `dinail`, menyalin ke `/opt/dinail-ai`, membuat virtualenv dan memasang dependensi, membuat **API key acak** di `/etc/dinail-ai.env` (ditampilkan sekali di layar, **simpan**), memasang service systemd dan konfigurasi nginx, lalu mengecek `/health`.

## 3. Uji dari luar VPS
Dari laptop, dengan satu foto uji:
```bash
bash deploy/smoke_test.sh http://IP_VPS KUNCI_API /path/ke/foto_uji.jpg
```
Hasil yang diharapkan: `/health` berisi `"auth_required":true`; tanpa key = **HTTP 401**; dengan key = **HTTP 200** dan JSON hasil (waktu total di bawah 10 detik); file rusak = **HTTP 400**.

Uji lewat browser: buka `http://IP_VPS/`, masukkan API key, unggah foto.

## 4. Operasional
| Keperluan | Perintah |
|---|---|
| Status | `systemctl status dinail-ai` |
| Log | `journalctl -u dinail-ai -f` |
| Restart | `sudo systemctl restart dinail-ai` |
| Ganti API key | edit `/etc/dinail-ai.env`, lalu `sudo systemctl restart dinail-ai` |
| Pantau CPU/RAM | `htop` atau `systemctl status dinail-ai` (baris Memory) |
| Update kode | salin ulang proyek, `sudo bash deploy/setup_vps.sh` (konfigurasi `/etc/dinail-ai.env` tidak ditimpa) |
| Firewall | `sudo ufw allow OpenSSH && sudo ufw allow 'Nginx Full' && sudo ufw enable` |

## 5. HTTPS (disarankan)
API key dikirim lewat header, jadi di HTTP biasa bisa disadap. Untuk uji cepat lewat IP tidak masalah, tetapi untuk dipakai FS sebaiknya pakai domain + HTTPS:
```bash
# ganti server_name _ di /etc/nginx/sites-available/dinail-ai dengan domain Anda, lalu:
sudo apt-get install -y certbot python3-certbot-nginx
sudo certbot --nginx -d domain-anda.example
```

## 6. Yang perlu diberikan ke FS
- Base URL (`https://domain-anda.example` atau `http://IP_VPS`)
- API key (kirim lewat saluran privat, bukan di repo)
- `docs/api_contract.md` dan `docs/openapi.json`

## Catatan
- Batas laju: 5 permintaan per detik per IP (burst 10), melebihi itu dijawab 429. Ubah di `deploy/nginx-dinail-ai.conf` jika perlu.
- Ukuran unggahan maksimal 10 MB (`MAX_UPLOAD_MB`); nginx menolak di atas 12 MB.
- `MemoryMax=1500M` di service melindungi VPS kecil; naikkan jika RAM lebih besar.
- Satu worker memproses satu foto per waktu. Untuk throughput lebih tinggi, naikkan `--workers` (tiap worker memuat model sendiri, sekitar beberapa ratus MB RAM).
