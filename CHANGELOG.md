# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.4.0-beta.1] - 2026-12-02

### Added
- Reproducible two-phase MobileNetV2 TFLite training and evaluation script (`scripts/train_tflite_model.py`).
- Curated open-source training dataset (`dataset_texcycle_verified/`, 290 visually audited images across 8 classes) with license provenance (`manifest.csv`) and evaluation report (`model_eval_report.json`).
- Packaging (`Kemasan`) filter chip in `GuideView` to match existing packaging upcycling tutorial.
- Unit tests covering probability normalization (`ClassifierService.normalizeProbabilitiesForTest`) and packaging filter chip.
- `LICENSE` (MIT) and `CHANGELOG.md`.

### Changed
- Replaced starter placeholder weights in `assets/models/texcycle_model.tflite` with a quantized 2.59 MB MobileNetV2 model trained on 290 verified images (70.69% held-out validation accuracy, 44.1 ms/image CPU).
- Moved image decoding and tensor preparation in `ClassifierService` to a background isolate (`Isolate.run`).
- Updated `HomeView` prototype notice color palette and `ScanView` laser overlay to use actual viewfinder height (`LayoutBuilder`).
- Re-rendered system flowchart diagram (`v1.3`) with expanded `viewBox` to eliminate right-edge clipping.
- Standardized `README.md` and repository metadata to English-first technical documentation guidelines.

### Fixed
- Removed double pixel normalization (`[-1, 1]` applied twice) and broken linear probability compression in `lib/services/classifier_service_io.dart`.
- Replaced silent high-confidence error fallback (`0.85` `kain_sedang`) with explicit `ConfidenceTier.reject` handling.
- Enforced explicit `class_names` ordering in `texcycle_training.ipynb` to match `assets/models/labels.txt`.
- Aligned SQLite date comparison formatting (`yyyy-MM-dd HH:mm:ss`) in `DatabaseHelper` with saved record timestamps.
- Completed bilingual ID/EN localization across `SplashView`, `ScanView`, `ResultView`, and `HistoryView`, added 250 ms search debounce, and guarded local file operations with `kIsWeb`.
- Resolved GitHub Actions `flutter analyze` failure on Flutter 3.50+ via `analysis_options.yaml`.

## [1.3.0] - 2026-09-05

### Added
- Bilingual Indonesian (`id`) and English (`en`) UI switching via `AppLocale` and `AppText`.
- Generalized 8-class textile waste taxonomy without strict centimeter cutoffs.
- Local SQLite scan history with search, status filters, and CSV export via `share_plus`.
- Six offline DIY upcycling tutorials and 5-step DLH hazardous (B3) handling checklists.
- GitHub Actions CI workflow (`.github/workflows/flutter_ci.yml`).
