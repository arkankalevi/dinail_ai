// Uji halaman web: memuat halaman dari server, memilih foto, kirim, lalu cek tampilan hasil.
// Pakai: node tests/web/test_page.mjs http://localhost:8000 data/raw/FOTO_006.jpg [foto_benda.jpg]
import { JSDOM } from "jsdom";
import fs from "node:fs";

const base = process.argv[2] || "http://localhost:8000";
const photo = process.argv[3] || "data/raw/FOTO_006.jpg";
let failed = 0;
const check = (name, ok) => { console.log((ok ? "PASS " : "FAIL ") + name); if (!ok) failed++; };

async function run(fileBytes, name, type) {
  const dom = await JSDOM.fromURL(base + "/", {
    runScripts: "dangerously", resources: "usable", pretendToBeVisual: true,
    beforeParse(w) {
      w.fetch = (u, o) => fetch(new URL(u, base).href, o);   // fetch & FormData bawaan Node
      w.FormData = FormData; w.File = File;
      w.URL.createObjectURL = () => "blob:test";
    },
  });
  await new Promise((r) => dom.window.addEventListener("load", r));
  const d = dom.window.document;
  const input = d.getElementById("file");
  if (fileBytes) {
    Object.defineProperty(input, "files", { value: [new File([fileBytes], name, { type })], configurable: true });
    input.dispatchEvent(new dom.window.Event("change"));
  }
  d.getElementById("form").dispatchEvent(new dom.window.Event("submit", { cancelable: true }));
  for (let i = 0; i < 100; i++) {                          // tunggu hasil (maks ~10 detik)
    await new Promise((r) => setTimeout(r, 100));
    const res = !d.getElementById("result").classList.contains("hidden");
    const err = !d.getElementById("error").classList.contains("hidden");
    if (res || err) break;
  }
  return d;
}

// 1) tanpa foto -> pesan
let d = await run(null);
check("tanpa foto: pesan error tampil", d.getElementById("error").textContent.includes("Pilih foto"));

// 2) foto valid -> kartu hasil
d = await run(fs.readFileSync(photo), "foto.jpg", "image/jpeg");
check("foto valid: kartu hasil tampil", !d.getElementById("result").classList.contains("hidden"));
check("foto valid: ada badge", ["Foto layak", "Foto ditolak"].includes(d.getElementById("verdict").textContent));
check("tidak ada pilihan jenis foto", d.getElementById("photo_type") === null);
check("foto valid: 5 baris pemeriksaan", d.querySelectorAll("#checks li").length === 5);
check("foto valid: jumlah kuku tampil", d.getElementById("checks").textContent.includes("kuku utuh"));
check("foto valid: catatan ukuran dicek admin", d.getElementById("measure").textContent.includes("admin"));
check("foto valid: JSON mentah terisi", d.getElementById("raw").textContent.includes("is_eligible"));

// 2b) foto benda -> ditolak, tangan tidak terdeteksi
const objPath = process.argv[4];
if (objPath && fs.existsSync(objPath)) {
  d = await run(fs.readFileSync(objPath), "benda.jpg", "image/jpeg");
  check("foto benda: ditolak", d.getElementById("verdict").textContent === "Foto ditolak");
  check("foto benda: alasan tangan tidak terdeteksi", d.getElementById("reasons").textContent.includes("tidak terdeteksi"));
}

// 3) file bukan gambar -> pesan error dari API
d = await run(Buffer.from("bukan gambar"), "a.jpg", "image/jpeg");
check("file rusak: pesan error tampil", d.getElementById("error").textContent.includes("gambar"));
check("file rusak: kartu hasil tersembunyi", d.getElementById("result").classList.contains("hidden"));

// 4) tipe salah -> 415
d = await run(Buffer.from("%PDF"), "a.pdf", "application/pdf");
check("tipe salah: pesan format JPG/PNG", d.getElementById("error").textContent.includes("JPG"));

console.log(failed ? `\n${failed} GAGAL` : "\nSEMUA LULUS");
process.exit(failed ? 1 : 0);
