import 'dart:io';
import 'dart:isolate';
import 'dart:math' as math;

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:image/image.dart' as img;
import 'package:tflite_flutter/tflite_flutter.dart';

import '../core/constants/waste_data.dart';
import '../core/localization/app_locale.dart';
import 'classifier_types.dart';

export 'classifier_types.dart';

class ClassifierService {
  static final ClassifierService instance = ClassifierService._init();
  Interpreter? _interpreter;
  List<String> _labels = [];
  bool _isInitialized = false;

  ClassifierService._init();

  static const int inputSize = 224;

  Future<void> initialize() async {
    if (_isInitialized) return;

    try {
      final labelData = await rootBundle.loadString('assets/models/labels.txt');
      _labels = labelData
          .split('\n')
          .map((e) => e.trim())
          .where((e) => e.isNotEmpty)
          .toList();

      final options = InterpreterOptions()..threads = 2;
      _interpreter = await Interpreter.fromAsset(
        'assets/models/texcycle_model.tflite',
        options: options,
      );

      _isInitialized = true;
      debugPrint('Model TFLite & Labels berhasil dimuat (Native Mode).');
    } catch (e) {
      debugPrint('Error inisialisasi TFLite model: $e');
    }
  }

  Future<ClassificationResult> classifyImage(dynamic imageInput) async {
    if (!_isInitialized) {
      await initialize();
    }

    try {
      Uint8List imageBytes;
      if (imageInput is File) {
        imageBytes = await imageInput.readAsBytes();
      } else if (imageInput is Uint8List) {
        imageBytes = imageInput;
      } else {
        throw Exception('Format gambar tidak didukung');
      }

      if (_interpreter == null || _labels.isEmpty) {
        throw StateError('Model TFLite belum siap.');
      }

      final inputType = _interpreter!.getInputTensor(0).type;
      final bool isUint8Input = inputType == TensorType.uint8;

      // Dekode, crop-resize, dan bangun buffer input di background isolate
      // agar UI tidak frame-drop saat inferensi.
      final flatBuffer = await Isolate.run(
        () => _decodeAndBuildInputBuffer(imageBytes, isUint8Input),
      );
      final inputBuffer = isUint8Input
          ? (flatBuffer as Uint8List).reshape([1, inputSize, inputSize, 3])
          : (flatBuffer as Float32List).reshape([1, inputSize, inputSize, 3]);

      final outputTensor = _interpreter!.getOutputTensor(0);
      final outputShape = outputTensor.shape;
      final outputType = outputTensor.type;

      final outputLength = outputShape.last;
      dynamic outputBuffer;

      if (outputType == TensorType.uint8) {
        outputBuffer = List<int>.filled(outputLength, 0).reshape(outputShape);
      } else {
        outputBuffer = List<double>.filled(
          outputLength,
          0.0,
        ).reshape(outputShape);
      }

      _interpreter!.run(inputBuffer, outputBuffer);

      List<double> probabilities = [];
      if (outputBuffer is List && outputBuffer.isNotEmpty) {
        var rawList = outputBuffer[0] as List;
        if (outputType == TensorType.uint8) {
          probabilities = rawList.map((e) => (e as int) / 255.0).toList();
        } else {
          probabilities = _normalizeProbabilities(
            rawList.map((e) => (e as num).toDouble()).toList(),
          );
        }
      }

      if (probabilities.length != _labels.length) {
        throw StateError(
          'Output model (${probabilities.length}) tidak cocok dengan jumlah label (${_labels.length}).',
        );
      }

      int bestIndex = 0;
      double maxScore = -1.0;
      for (int i = 0; i < probabilities.length; i++) {
        if (probabilities[i] > maxScore) {
          maxScore = probabilities[i];
          bestIndex = i;
        }
      }

      final predictedJenisId = _labels[bestIndex];
      final category = WasteData.getCategory(predictedJenisId);

      ConfidenceTier tier;
      bool isConfident;
      bool isUncertain;
      bool isReject;
      String pesan;

      if (maxScore >= 0.70) {
        tier = ConfidenceTier.high;
        isConfident = true;
        isUncertain = false;
        isReject = false;
        pesan = AppLocale.isEn
            ? 'Textile waste identified with high confidence.'
            : 'Objek limbah tekstil teridentifikasi dengan tingkat keyakinan tinggi.';
      } else if (maxScore >= 0.50) {
        tier = ConfidenceTier.uncertain;
        isConfident = true;
        isUncertain = true;
        isReject = false;
        pesan = AppLocale.isEn
            ? 'Moderate AI confidence (${(maxScore * 100).toStringAsFixed(1)}%). Marked for manual verification.'
            : 'Tingkat keyakinan AI sedang (${(maxScore * 100).toStringAsFixed(1)}%). Hasil ditandai Perlu Verifikasi.';
      } else {
        tier = ConfidenceTier.reject;
        isConfident = false;
        isUncertain = true;
        isReject = true;
        pesan = AppLocale.isEn
            ? 'Object could not be recognized (${(maxScore * 100).toStringAsFixed(1)}%). Please retake with adequate lighting at 30-40 cm.'
            : 'Objek tidak dapat dikenali (${(maxScore * 100).toStringAsFixed(1)}%). Harap foto ulang dengan pencahayaan cukup dan jarak 30-40 cm.';
      }

      return ClassificationResult(
        jenisId: category.id,
        labelNama: category.nama,
        isB3: category.isB3,
        confidence: maxScore,
        tier: tier,
        isConfident: isConfident,
        isUncertain: isUncertain,
        isReject: isReject,
        pesanValidasi: pesan,
      );
    } catch (e) {
      debugPrint('Error saat inferensi TFLite: $e');
      final unknownCat = WasteData.getCategory('unknown');
      return ClassificationResult(
        jenisId: unknownCat.id,
        labelNama: unknownCat.nama,
        isB3: false,
        confidence: 0.0,
        tier: ConfidenceTier.reject,
        isConfident: false,
        isUncertain: true,
        isReject: true,
        pesanValidasi: AppLocale.isEn
            ? 'On-device AI inference failed. Please retake the photo.'
            : 'Gagal menjalankan inferensi AI lokal. Harap coba foto ulang.',
      );
    }
  }

  /// Menjalankan dekode, crop-resize, dan konversi tensor di isolate terpisah.
  /// Model MobileNetV2 TexCycle memiliki layer Rescaling(1/127.5, offset=-1)
  /// di dalam graf Keras sehingga input float32 tetap dalam rentang [0, 255].
  static Object _decodeAndBuildInputBuffer(
    Uint8List imageBytes,
    bool isUint8Input,
  ) {
    final originalImage = img.decodeImage(imageBytes);
    if (originalImage == null) {
      throw Exception('Gagal membaca format gambar.');
    }

    final resizedImage = img.copyResizeCropSquare(
      originalImage,
      size: inputSize,
    );

    if (isUint8Input) {
      final buffer = Uint8List(1 * inputSize * inputSize * 3);
      int pixelIndex = 0;
      for (var y = 0; y < inputSize; y++) {
        for (var x = 0; x < inputSize; x++) {
          final pixel = resizedImage.getPixel(x, y);
          buffer[pixelIndex++] = pixel.r.toInt();
          buffer[pixelIndex++] = pixel.g.toInt();
          buffer[pixelIndex++] = pixel.b.toInt();
        }
      }
      return buffer;
    } else {
      final buffer = Float32List(1 * inputSize * inputSize * 3);
      int pixelIndex = 0;
      for (var y = 0; y < inputSize; y++) {
        for (var x = 0; x < inputSize; x++) {
          final pixel = resizedImage.getPixel(x, y);
          buffer[pixelIndex++] = pixel.r.toDouble();
          buffer[pixelIndex++] = pixel.g.toDouble();
          buffer[pixelIndex++] = pixel.b.toDouble();
        }
      }
      return buffer;
    }
  }

  /// Jika output model sudah berupa probabilitas softmax [0..1] (sum ≈ 1),
  /// gunakan langsung tanpa menormalisasi ulang. Jika masih logits mentah,
  /// hitung softmax stabil dengan math.exp().
  static List<double> _normalizeProbabilities(List<double> scores) {
    if (scores.isEmpty) return [];

    final double minVal = scores.reduce(math.min);
    final double maxVal = scores.reduce(math.max);
    final double sum = scores.reduce((a, b) => a + b);

    if (minVal >= 0.0 && maxVal <= 1.0 && (sum - 1.0).abs() < 0.05) {
      return scores;
    }

    final expScores = scores.map((s) => math.exp(s - maxVal)).toList();
    final sumExp = expScores.reduce((a, b) => a + b);
    if (sumExp == 0 || !sumExp.isFinite) {
      return List<double>.filled(scores.length, 1.0 / scores.length);
    }
    return expScores.map((e) => e / sumExp).toList();
  }

  /// Helper publik untuk pengujian unit normalisasi probabilitas.
  @visibleForTesting
  static List<double> normalizeProbabilitiesForTest(List<double> scores) =>
      _normalizeProbabilities(scores);

  void dispose() {
    _interpreter?.close();
  }
}
