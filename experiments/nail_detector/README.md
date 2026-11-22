# Eksperimen detektor kuku (belum dipakai layanan)

`train_nail_detector.py` melatih U-Net kecil (PyTorch) untuk segmentasi kuku dari dataset `nails_segmentation` (COCO polygon, 114 gambar) dan mengekspornya ke ONNX (rencana: inferensi lewat `cv2.dnn`, tanpa PyTorch di VPS).

**Status:** dilatih 3000 langkah di CPU satu inti, IoU validasi terbaik hanya **0,22** (loss hampir tidak turun). Belum layak untuk menghitung kuku, jadi **tidak terhubung ke layanan**.

**Untuk dilanjutkan di Colab (GPU):**
```bash
pip install torch onnx opencv-python-headless
python train_nail_detector.py --data /path/nails_segmentation_120_dengan_anotasi --steps 8000
```
Ide perbaikan: langkah lebih banyak, kanal U-Net lebih besar (`c=(16,32,64,128)`), tambah foto tim yang dianotasi (`--extra`), lalu pasang model ke layanan untuk menghitung dan memeriksa kuku utuh. Dataset publik tidak di-commit; sitasi dan lisensi ada di `data/public/README.md`.
