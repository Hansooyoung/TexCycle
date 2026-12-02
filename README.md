# TexCycle

TexCycle is an offline Flutter prototype for sorting textile workshop waste, checking hazardous (B3) handling procedures, and browsing upcycling guides. It is built for micro-scale garment workshops (UMKM) that need waste sorting and record keeping without internet access.

## Current Status & Limitations

TexCycle is currently an **active prototype**.

- **What works today:** Offline 8-class on-device image classification (Android/iOS), 3-tier confidence gating, local SQLite scan history with search and filtering, CSV report export, 6 offline DIY upcycling tutorials, and runtime Indonesian/English UI switching.
- **Model limitations:** The bundled TFLite model is trained on 290 visually audited open-source images (70.69% held-out validation accuracy across 58 samples). It performs well on thread spools (`benang`), packaging (`kemasan`), and large fabric scraps (`kain_besar`), while minority classes (`kain_kecil` with 11 images and `majun` with 14 images) still require real workshop photos before field deployment.
- **Verification scope:** Automated unit and widget tests (`17/17`) and CI checks pass; end-to-end camera and hardware smoke testing on physical Android devices is still pending.
- **Web mode:** Running in Chrome uses a color-based simulator and in-memory storage rather than native TFLite and SQLite.

## Key Features

- **8-Class Textile Waste Taxonomy:** Separates 5 upcyclable Non-B3 classes (`kain_besar`, `kain_sedang`, `kain_kecil`, `benang`, `kemasan`) and 3 hazardous B3 classes (`limbah_cair`, `sludge`, `majun`).
- **3-Tier Confidence Validation:** Routes high-confidence predictions directly to results, flags moderate predictions (50–70%) for manual verification, and rejects low-confidence captures (<50%).
- **B3 Handling Checklists:** Displays 5-step environmental agency (DLH) handling procedures whenever hazardous waste is detected, plus a 7-day B3 alert banner on the home dashboard.
- **Offline DIY Upcycling Guides:** Provides 6 step-by-step craft tutorials filtered by material category, with duration and difficulty labels.
- **Local History & CSV Export:** Stores compressed scan records in SQLite with 30-day summary statistics, debounced text search, category filters, and shareable CSV reports.
- **Bilingual Interface:** Switches between Indonesian (`id`) and English (`en`) in-app from Settings.

## Quick Start

### Run the Flutter App

```bash
flutter pub get
flutter test
flutter run -d android   # Native TFLite + SQLite
flutter run -d chrome    # Web simulator preview
```

### Retrain the On-Device Model Locally

Add field photos into the class folders under `dataset_texcycle_verified/` and run the deterministic training script (requires Python 3.11/3.12 with `tensorflow-cpu`, `pillow`, `scikit-learn`, and `numpy`):

```bash
python scripts/train_tflite_model.py
```

The script trains a two-phase MobileNetV2 classifier with balanced class weights, exports the quantized model to `assets/models/texcycle_model.tflite`, and writes held-out TFLite Interpreter metrics to `dataset_texcycle_verified/metadata/model_eval_report.json`. You can also run `texcycle_training.ipynb` on Google Colab.

## Technical Details & Evaluation

<details>
<summary>Model Evaluation, Dataset Provenance & Project Structure</summary>

### TFLite Interpreter Benchmark (Held-Out Validation Split)

Evaluated directly through the quantized TFLite Interpreter (`N = 58`, stratified 80/20 split of 290 verified images, `2.59 MB` model size, `44.1 ms/image` on CPU, `70.69%` overall accuracy):

| Class | Precision | Recall | F1-Score | Val Support | Train Samples |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `benang` | 0.90 | 1.00 | 0.95 | 9 | 37 |
| `kemasan` | 0.80 | 1.00 | 0.89 | 12 | 48 |
| `kain_besar` | 0.69 | 0.75 | 0.72 | 12 | 46 |
| `kain_sedang` | 0.67 | 0.60 | 0.63 | 10 | 42 |
| `limbah_cair` | 1.00 | 0.40 | 0.57 | 5 | 18 |
| `sludge` | 0.43 | 0.60 | 0.50 | 5 | 21 |
| `kain_kecil` | 0.00 | 0.00 | 0.00 | 2 | 9 |
| `majun` | 0.00 | 0.00 | 0.00 | 3 | 11 |

Full JSON metrics and confusion matrix: [model_eval_report.json](dataset_texcycle_verified/metadata/model_eval_report.json).

### Dataset Provenance

All 290 images in `dataset_texcycle_verified/` were filtered for open licenses, resolution, edge sharpness, SHA-256 deduplication, and visual contact-sheet inspection. Sources: Wikimedia Commons, Openverse CC (Flickr CC / Rawpixel CC0 / WordPress Photo Directory), Hugging Face `jiangbingo/textile-color-difference-dataset`, and `garythung/trashnet`. See [manifest.csv](dataset_texcycle_verified/metadata/manifest.csv) for per-image attribution and licenses.

### Project Structure

```text
├── .github/workflows/flutter_ci.yml      # Format, analyze, and test CI
├── assets/
│   ├── diagrams/                         # Flowchart & ERD diagrams (v1.3)
│   ├── icons/                            # App icon assets
│   └── models/
│       ├── texcycle_model.tflite         # Quantized MobileNetV2 TFLite model (2.59 MB)
│       └── labels.txt                    # 8 ordered waste class labels
├── dataset_texcycle_verified/            # 290 audited training images + manifest.csv
├── lib/
│   ├── core/constants/                   # diy_data.dart, waste_data.dart
│   ├── core/database/                    # SQLite helper (IO & Web)
│   ├── core/localization/                # app_locale.dart (ID/EN strings)
│   ├── models/scan_record.dart           # Scan record data model
│   ├── services/                         # TFLite classifier & CSV export
│   ├── views/                            # Splash, Home, Scan, Result, Guide, History, Settings
│   └── main.dart                         # App entry point
├── scripts/                              # Dataset collection, visual audit & CLI training scripts
├── test/                                 # Unit and widget tests
├── CHANGELOG.md                          # Version history
├── DOKUMENTASI_TEXCYCLE.md               # Technical documentation (ID)
├── DOKUMENTASI_TEXCYCLE_EN.md            # Technical documentation (EN)
├── LICENSE                               # MIT License
└── texcycle_training.ipynb               # Google Colab training notebook
```

</details>

## Documentation

- [Technical Documentation (English)](DOKUMENTASI_TEXCYCLE_EN.md)
- [Dokumentasi Teknis (Bahasa Indonesia)](DOKUMENTASI_TEXCYCLE.md)
- [Changelog](CHANGELOG.md)

<details>
<summary>Ringkasan Bahasa Indonesia</summary>

**TexCycle** adalah prototipe aplikasi mobile Flutter offline untuk membantu konveksi skala mikro (UMKM) memilah limbah tekstil, memeriksa prosedur penanganan limbah B3 sesuai SOP DLH, dan mengakses panduan daur ulang (*upcycling*).

- **Status saat ini:** Model TFLite lokal (`2,59 MB`) sudah dilatih pada 290 gambar open-source terverifikasi dengan akurasi validasi 70,69% (kuat pada `benang`, `kemasan`, dan `kain_besar`; kelas minor `kain_kecil` dan `majun` masih membutuhkan foto lapangan UMKM). Pengujian otomatis (`17/17`) lulus; uji kamera langsung pada perangkat Android fisik masih diperlukan sebelum pemakaian lapangan.
- **Fitur utama:** Klasifikasi 8 kelas limbah (5 Non-B3 & 3 B3), validasi keyakinan 3 tingkat, 5 prosedur wajib DLH untuk limbah B3, 6 tutorial DIY offline, riwayat SQLite lokal dengan ekspor CSV, serta pilihan bahasa Indonesia/Inggris.

</details>
