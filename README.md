# TexCycle (Prototype v1.3.0)

**TexCycle** is an offline Flutter mobile prototype designed to help micro-scale garment workshops (UMKM) sort textile waste, follow basic hazardous (B3) handling checklists, and browse step-by-step fabric upcycling guides.

> **Current Status & Limitations:**
> The app UI, waste category guides, DIY tutorials, local scan history, bilingual switch, and CSV export are functional. However, **camera waste classification is still experimental**—the bundled `.tflite` model has not been trained on real field workshop photos yet and should be retrained before field use. A curated starter set of **224 open-source images** and a Colab notebook are included in this repository for initial experimentation.

---

## Key Features

- **8-Class Textile Waste Sorting Reference:** Distinguishes upcyclable scraps (large, medium, and small fabric scraps, thread waste, roll packaging) from hazardous (B3) waste (liquid dye/chemicals, dry WWTP sludge, oil-contaminated rags).
- **Hazardous (B3) Handling Checklist:** 5-step safety and disposal workflow aligned with general local environmental guidelines (DLH).
- **Offline DIY Upcycling Guides:** 6 step-by-step craft guides with duration and difficulty filters.
- **Offline-First & Bilingual UI:** Supports English and Indonesian inside the app, stores scan logs locally with SQLite, and exports history to CSV.

---

## Quick Start

```bash
# 1. Install dependencies
flutter pub get

# 2. Run on Chrome or Android
flutter run -d chrome
flutter run -d android

# 3. Run unit and widget tests
flutter test
```

---

<details>
<summary><strong>Technical Details, Starter Dataset & Project Structure</strong></summary>

### Target Waste Classes (8)
- **Non-B3 (Upcyclable):** `kain_besar`, `kain_sedang`, `kain_kecil`, `benang`, `kemasan`
- **B3 (Hazardous):** `limbah_cair`, `sludge`, `majun`

### Starter Training Dataset
- [`dataset_texcycle_verified/`](dataset_texcycle_verified/) contains **224 visually audited open-source images** sourced from Wikimedia Commons, Hugging Face Fabrics, and TrashNet, with source and license records in [`manifest.csv`](dataset_texcycle_verified/metadata/manifest.csv).
- Use [`texcycle_training.ipynb`](texcycle_training.ipynb) in Google Colab to train and export updated `assets/models/texcycle_model.tflite` weights. Adding real workshop photos is recommended, particularly for minority classes (`majun`, `kain_kecil`, and `sludge`).

### Repository Structure
```text
├── .github/workflows/flutter_ci.yml   # GitHub Actions format, analyze, and test CI
├── assets/
│   ├── diagrams/                      # App flowchart and database schema diagrams
│   ├── icons/                         # App icon assets
│   └── models/                        # MobileNetV2 TFLite model & labels.txt
├── dataset_texcycle_verified/         # 224 starter open-source images + manifest.csv
├── scripts/                           # Dataset collection and visual QA scripts
├── lib/                               # Flutter application source (views, services, database, locale)
├── test/                              # Unit and widget tests
├── DOKUMENTASI_TEXCYCLE.md            # Full documentation (Indonesian)
├── DOKUMENTASI_TEXCYCLE_EN.md         # Full documentation (English)
└── texcycle_training.ipynb            # TFLite training notebook
```

</details>

<details>
<summary><strong>Ringkasan Bahasa Indonesia</strong></summary>

**TexCycle** adalah prototipe aplikasi mobile offline (Flutter) untuk membantu UMKM konveksi memilah limbah tekstil, memahami panduan dasar penanganan limbah B3, serta mencari ide pemanfaatan ulang kain perca (*upcycling*). Antarmuka, panduan, riwayat lokal, dan ekspor CSV sudah berjalan, sedangkan fitur deteksi kamera masih tahap eksperimen dan memerlukan pelatihan ulang dengan foto limbah lapangan asli (tersedia 224 gambar awal open-source dan notebook Colab di repositori ini). Dokumentasi lengkap tersedia di [DOKUMENTASI_TEXCYCLE.md](DOKUMENTASI_TEXCYCLE.md).

</details>
