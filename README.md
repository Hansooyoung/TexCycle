# TexCycle (Prototipe v1.3.0)

**TexCycle** adalah prototipe aplikasi mobile offline (Flutter) untuk membantu usaha konveksi skala kecil (UMKM) memilah limbah tekstil, memahami langkah penanganan limbah berbahaya (B3), serta mencari ide pemanfaatan ulang kain perca (*upcycling*).

> **Status & Keterbatasan Saat Ini:**
> Antarmuka aplikasi, panduan pemilahan, panduan DIY, penyimpanan riwayat lokal, dan ekspor laporan sudah bisa dijalankan. Namun, **fitur deteksi kamera masih berada di tahap prototipe** — model klasifikasi yang terpasang belum siap dipakai langsung di lapangan karena masih perlu dilatih ulang memakai foto limbah tekstil asli. Sebagai bahan awal eksperimen, repositori ini menyertakan **224 gambar dari sumber terbuka** beserta notebook latihan untuk diuji coba di Google Colab.

---

## Fitur Utama

- **Pemilahan 8 Jenis Limbah Tekstil:** Membantu membedakan limbah yang masih bisa diolah (perca besar, perca sedang, serpihan kain, sisa benang, kemasan gulungan) dan limbah B3 (limbah cair pewarna, lumpur kering, kain majun berminyak).
- **Panduan Penanganan Limbah B3:** Daftar langkah penanganan 5 tahap sesuai arahan umum pengelolaan limbah berbahaya.
- **Ide Pemanfaatan Ulang (DIY):** 6 panduan kerajinan langkah demi langkah dari sisa kain, lengkap dengan filter durasi dan tingkat kesulitan.
- **Berjalan Offline & Dwibahasa:** Tersedia pilihan Bahasa Indonesia dan Bahasa Inggris, penyimpanan riwayat langsung di perangkat, serta ekspor riwayat ke berkas CSV.

---

## Cara Menjalankan

```bash
# 1. Pasang dependensi
flutter pub get

# 2. Jalankan aplikasi di Chrome atau Android
flutter run -d chrome
flutter run -d android

# 3. Jalankan pengujian
flutter test
```

---

<details>
<summary><strong>Detail Teknis, Dataset Awal & Struktur Proyek</strong></summary>

### Kategori Target (8 Kelas)
- **Non-B3:** `kain_besar`, `kain_sedang`, `kain_kecil`, `benang`, `kemasan`
- **B3:** `limbah_cair`, `sludge`, `majun`

### Dataset Latihan Awal
- Folder [`dataset_texcycle_verified/`](dataset_texcycle_verified/) berisi **224 gambar** yang dikurasi dari Wikimedia Commons, Hugging Face Fabrics, dan TrashNet, lengkap dengan catatan sumber dan lisensi di [`manifest.csv`](dataset_texcycle_verified/metadata/manifest.csv).
- Pelatihan ulang model `assets/models/texcycle_model.tflite` dapat dicoba melalui notebook [`texcycle_training.ipynb`](texcycle_training.ipynb) di Google Colab. Penambahan foto lapangan sangat disarankan, terutama untuk kelas `majun`, `kain_kecil`, dan `sludge`.

### Struktur Folder
```text
├── .github/workflows/flutter_ci.yml   # CI: format, analyze, dan test
├── assets/
│   ├── diagrams/                      # Diagram alur dan skema basis data
│   ├── icons/                         # Ikon aplikasi
│   └── models/                        # Model TFLite (MobileNetV2) & labels.txt
├── dataset_texcycle_verified/         # 224 gambar latihan open-source + manifest.csv
├── scripts/                           # Skrip pengumpulan & audit dataset
├── lib/                               # Kode aplikasi Flutter (views, services, database, locale)
├── test/                              # Pengujian unit dan widget
├── DOKUMENTASI_TEXCYCLE.md            # Dokumentasi lengkap (ID)
├── DOKUMENTASI_TEXCYCLE_EN.md         # Dokumentasi lengkap (EN)
└── texcycle_training.ipynb            # Notebook pelatihan model
```

</details>

<details>
<summary><strong>English Summary</strong></summary>

**TexCycle** is an offline Flutter mobile prototype designed to help small garment workshops sort textile waste, follow basic hazardous (B3) waste handling checklists, and browse DIY upcycling guides.

- **Current Limitation:** The app UI, offline guides, local history, and CSV export work out of the box, while camera classification is still experimental and needs retraining on real workshop photos before field use. A starter set of 224 open-source images and a Colab training notebook (`texcycle_training.ipynb`) are included in this repository.
- **Full Documentation:** See [DOKUMENTASI_TEXCYCLE_EN.md](DOKUMENTASI_TEXCYCLE_EN.md).

</details>
