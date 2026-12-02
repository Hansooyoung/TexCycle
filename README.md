# TexCycle (v1.3.0 Prototype)

> **Status Reminder (EN):** The camera AI waste-scanning feature (`assets/models/texcycle_model.tflite`) **does not work normally yet** because **a real textile waste training dataset is not available yet**. Current TFLite weights come from the starter pipeline in [texcycle_training.ipynb](texcycle_training.ipynb), and the app displays an in-development prototype notice on the home screen (`beta` branch).
>
> **Catatan Status (ID):** Fitur pemindaian kamera AI (`assets/models/texcycle_model.tflite`) **belum berfungsi normal** karena **dataset training limbah tekstil asli belum tersedia**. Bobot model saat ini masih berasal dari pipeline awal di [texcycle_training.ipynb](texcycle_training.ipynb), dan layar beranda aplikasi menampilkan penanda prototipe dalam pengembangan (branch `beta`).

---

## Overview (EN)

**TexCycle** is an offline Flutter mobile prototype for textile waste sorting, hazardous (B3) handling SOP guidance, and upcycling tutorials for micro-scale garment workshops (UMKM).

- **Waste Taxonomy (8 Target Classes):**
  - **Non-B3 (Upcyclable):** `kain_besar` (large fabric scraps), `kain_sedang` (medium fabric scraps), `kain_kecil` (small fabric trimmings), `benang` (thread/cord scraps), `kemasan` (roll packaging plastic & cardboard cores).
  - **B3 (Hazardous):** `limbah_cair` (dye/chemical liquid), `sludge` (dry textile WWTP sludge), `majun` (oil-contaminated rags), paired with a 5-step DLH handling checklist.
- **DIY Upcycling Guides:** 6 offline step-by-step craft guides (`lib/core/constants/diy_data.dart`) with duration and difficulty filters.
- **Bilingual UI & Local Storage:** In-app Indonesian (`id`) / English (`en`) switch (`lib/core/localization/app_locale.dart`), local SQLite history (`sqflite`), and CSV export (`share_plus`).
- **Known Limitation:** Camera inference in `lib/services/classifier_service_io.dart` requires retraining `assets/models/texcycle_model.tflite` on real labeled textile waste photos before field use.

---

## Ringkasan (ID)

**TexCycle** adalah prototipe aplikasi mobile Flutter offline untuk pemilahan limbah tekstil, panduan SOP penanganan limbah B3, dan tutorial pemanfaatan ulang (*upcycling*) bagi konveksi skala mikro (UMKM).

- **Kategori Limbah (8 Kelas Target):**
  - **Non-B3 (Dapat Diolah):** `kain_besar` (perca besar), `kain_sedang` (perca sedang), `kain_kecil` (serpihan perca), `benang` (sisa benang/tali), `kemasan` (plastik & karton gulungan).
  - **B3 (Berbahaya):** `limbah_cair` (pewarna/kimia), `sludge` (lumpur IPAL kering), `majun` (kain terkontaminasi oli), lengkap dengan panduan penanganan 5 langkah sesuai SOP DLH.
- **Panduan DIY Upcycling:** 6 tutorial kerajinan offline (`lib/core/constants/diy_data.dart`) dengan filter durasi dan tingkat kesulitan.
- **UI Dwibahasa & Penyimpanan Lokal:** Pilihan bahasa Indonesia (`id`) / Inggris (`en`) (`lib/core/localization/app_locale.dart`), riwayat SQLite lokal (`sqflite`), dan ekspor CSV (`share_plus`).
- **Keterbatasan Saat Ini:** Inferensi kamera pada `lib/services/classifier_service_io.dart` belum siap pakai di lapangan karena model `assets/models/texcycle_model.tflite` masih perlu dilatih ulang memakai dataset foto limbah tekstil asli.

---

## Project Structure / Struktur Proyek

```text
├── .github/workflows/flutter_ci.yml      # GitHub Actions format, analyze & test CI
├── assets/
│   ├── icons/                            # App icon assets
│   └── models/
│       ├── texcycle_model.tflite         # Placeholder/starter TFLite model (needs real training data)
│       └── labels.txt                    # 8 waste class labels
├── lib/
│   ├── core/constants/                   # diy_data.dart, waste_data.dart
│   ├── core/database/                    # SQLite helper (IO & web stubs)
│   ├── core/localization/                # app_locale.dart (ID/EN strings)
│   ├── models/scan_record.dart           # Scan history record model
│   ├── services/                         # TFLite classifier & CSV export services
│   ├── views/                            # Splash, Home, Scan, Result, Guide, History, Settings
│   └── main.dart                         # App entry point
├── test/                                 # Unit and widget tests
├── DOKUMENTASI_TEXCYCLE.md               # Dokumentasi teknis (ID)
├── DOKUMENTASI_TEXCYCLE_EN.md            # Technical documentation (EN)
├── texcycle_training.ipynb               # MobileNetV2 TFLite training notebook
└── pubspec.yaml
```

---

## Running & Testing / Menjalankan & Pengujian

```bash
# Install dependencies / Pasang dependensi
flutter pub get

# Run app on Chrome or Android / Jalankan di Chrome atau Android
flutter run -d chrome
flutter run -d android

# Run unit & widget tests / Jalankan pengujian
flutter test
```

## Documentation / Dokumentasi

- [Dokumentasi Teknis (Bahasa Indonesia)](DOKUMENTASI_TEXCYCLE.md)
- [Technical Documentation (English)](DOKUMENTASI_TEXCYCLE_EN.md)
