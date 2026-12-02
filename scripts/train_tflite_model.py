"""
TexCycle Reproducible On-Device TFLite Training & Verification Pipeline
=======================================================================
Industry-standard, deterministic CLI trainer for MobileNetV2 -> TFLite.

Key guarantees:
1. Train/Serve Parity: center-crop square + resize 224x224 RGB [0..255],
   matching `lib/services/classifier_service_io.dart` exactly.
2. Strict Label Ordering: reads `assets/models/labels.txt` directly.
3. Stratified 80/20 Split: ensures every class (including minority classes)
   is represented in both train and validation sets.
4. Balanced `class_weight` + 2-Phase Transfer Learning (Head Warmup -> Top-30 Fine-Tune).
5. Post-Export TFLite Verification: runs `tf.lite.Interpreter` directly on the
   held-out validation set to measure real quantized accuracy, macro-F1, and latency.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"

import numpy as np
import tensorflow as tf
from PIL import Image, ImageOps
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import StratifiedShuffleSplit
from tensorflow.keras import layers

ROOT = Path(__file__).resolve().parent.parent
DATASET_DIR = ROOT / "dataset_texcycle_verified"
LABELS_PATH = ROOT / "assets" / "models" / "labels.txt"
TFLITE_OUT = ROOT / "assets" / "models" / "texcycle_model.tflite"
REPORT_OUT = DATASET_DIR / "metadata" / "model_eval_report.json"

IMG_SIZE = 224
BATCH_SIZE = 16
SEED = 42

tf.keras.utils.set_random_seed(SEED)


def load_labels() -> list[str]:
    return [
        line.strip()
        for line in LABELS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def load_center_cropped_dataset(
    classes: list[str],
) -> tuple[np.ndarray, np.ndarray, list[str]]:
    images: list[np.ndarray] = []
    labels: list[int] = []
    paths: list[str] = []

    for idx, cls in enumerate(classes):
        cls_dir = DATASET_DIR / cls
        if not cls_dir.exists():
            raise FileNotFoundError(f"Missing class folder: {cls_dir}")
        for img_path in sorted(cls_dir.glob("*.jpg")):
            im = Image.open(img_path).convert("RGB")
            # Exact parity with Dart `img.copyResizeCropSquare(originalImage, size: 224)`
            im = ImageOps.fit(im, (IMG_SIZE, IMG_SIZE), method=Image.Resampling.BILINEAR)
            images.append(np.asarray(im, dtype=np.float32))
            labels.append(idx)
            paths.append(str(img_path.relative_to(ROOT)))

    return np.stack(images, axis=0), np.array(labels, dtype=np.int32), paths


def augment(x: tf.Tensor, y: tf.Tensor) -> tuple[tf.Tensor, tf.Tensor]:
    x = tf.image.random_flip_left_right(x)
    x = tf.image.random_flip_up_down(x)
    k = tf.random.uniform([], minval=0, maxval=4, dtype=tf.int32)
    x = tf.image.rot90(x, k=k)
    # Brightness/contrast/saturation in [0..255] space
    x = tf.image.random_brightness(x, max_delta=25.0)
    x = tf.image.random_contrast(x, lower=0.82, upper=1.18)
    x = tf.image.random_saturation(x, lower=0.85, upper=1.15)
    x = tf.clip_by_value(x, 0.0, 255.0)
    return x, y


def build_model(num_classes: int) -> tuple[tf.keras.Model, tf.keras.Model]:
    base_model = tf.keras.applications.MobileNetV2(
        input_shape=(IMG_SIZE, IMG_SIZE, 3),
        include_top=False,
        weights="imagenet",
    )
    base_model.trainable = False

    inputs = tf.keras.Input(shape=(IMG_SIZE, IMG_SIZE, 3), dtype=tf.float32, name="rgb_0_255")
    x = layers.Rescaling(1.0 / 127.5, offset=-1.0)(inputs)
    x = base_model(x, training=False)
    x = layers.GlobalAveragePooling2D()(x)
    x = layers.BatchNormalization()(x)
    x = layers.Dropout(0.35)(x)
    x = layers.Dense(128, activation="relu")(x)
    x = layers.Dropout(0.2)(x)
    outputs = layers.Dense(num_classes, activation="softmax", name="probabilities")(x)

    model = tf.keras.Model(inputs, outputs, name="TexCycle_MobileNetV2")
    return model, base_model


def evaluate_tflite(
    tflite_path: Path, x_val: np.ndarray, y_val: np.ndarray, classes: list[str]
) -> dict:
    interpreter = tf.lite.Interpreter(model_path=str(tflite_path))
    interpreter.allocate_tensors()
    in_det = interpreter.get_input_details()[0]
    out_det = interpreter.get_output_details()[0]

    preds: list[int] = []
    confs: list[float] = []
    latencies_ms: list[float] = []

    for i in range(len(x_val)):
        sample = np.expand_dims(x_val[i], axis=0).astype(in_det["dtype"])
        t0 = time.perf_counter()
        interpreter.set_tensor(in_det["index"], sample)
        interpreter.invoke()
        out = interpreter.get_tensor(out_det["index"])[0]
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        preds.append(int(np.argmax(out)))
        confs.append(float(np.max(out)))

    acc = float(np.mean(np.array(preds) == y_val))
    report_dict = classification_report(
        y_val, preds, target_names=classes, output_dict=True, zero_division=0
    )
    report_text = classification_report(
        y_val, preds, target_names=classes, zero_division=0
    )
    cm = confusion_matrix(y_val, preds).tolist()

    print("\n=== REAL TFLITE INTERPRETER VALIDATION REPORT ===")
    print(f"Input  tensor: shape={in_det['shape'].tolist()}, dtype={in_det['dtype']}")
    print(f"Output tensor: shape={out_det['shape'].tolist()}, dtype={out_det['dtype']}")
    print(f"Model  size  : {tflite_path.stat().st_size / (1024 * 1024):.2f} MB")
    print(f"TFLite Val Accuracy : {acc * 100:.2f}% ({int(np.sum(np.array(preds) == y_val))}/{len(y_val)})")
    print(f"Avg Confidence      : {np.mean(confs) * 100:.1f}%")
    print(f"Avg Latency (CPU)   : {np.mean(latencies_ms):.1f} ms/img")
    print(report_text)

    return {
        "tflite_size_mb": round(tflite_path.stat().st_size / (1024 * 1024), 3),
        "input_shape": in_det["shape"].tolist(),
        "input_dtype": str(in_det["dtype"]),
        "output_shape": out_det["shape"].tolist(),
        "output_dtype": str(out_det["dtype"]),
        "val_samples": int(len(y_val)),
        "val_accuracy": round(acc, 4),
        "macro_f1": round(float(report_dict["macro avg"]["f1-score"]), 4),
        "weighted_f1": round(float(report_dict["weighted avg"]["f1-score"]), 4),
        "avg_confidence": round(float(np.mean(confs)), 4),
        "avg_latency_ms_cpu": round(float(np.mean(latencies_ms)), 2),
        "per_class": {
            cls: {
                "precision": round(float(report_dict[cls]["precision"]), 4),
                "recall": round(float(report_dict[cls]["recall"]), 4),
                "f1": round(float(report_dict[cls]["f1-score"]), 4),
                "support": int(report_dict[cls]["support"]),
            }
            for cls in classes
        },
        "confusion_matrix": cm,
    }


def main() -> None:
    classes = load_labels()
    print(f"Classes ({len(classes)}): {classes}")

    x_all, y_all, _ = load_center_cropped_dataset(classes)
    print(f"Loaded {len(x_all)} verified images from {DATASET_DIR}")

    splitter = StratifiedShuffleSplit(n_splits=1, test_size=0.2, random_state=SEED)
    train_idx, val_idx = next(splitter.split(x_all, y_all))
    x_train, y_train = x_all[train_idx], y_all[train_idx]
    x_val, y_val = x_all[val_idx], y_all[val_idx]

    # Balanced inverse-frequency class weights
    counts = np.bincount(y_train, minlength=len(classes))
    class_weight = {
        i: float(len(y_train) / (len(classes) * max(counts[i], 1)))
        for i in range(len(classes))
    }
    print("Train distribution:", dict(zip(classes, counts.tolist())))
    print("Val   distribution:", dict(zip(classes, np.bincount(y_val, minlength=len(classes)).tolist())))

    train_ds = (
        tf.data.Dataset.from_tensor_slices((x_train, y_train))
        .shuffle(len(x_train), seed=SEED, reshuffle_each_iteration=True)
        .map(augment, num_parallel_calls=tf.data.AUTOTUNE)
        .batch(BATCH_SIZE)
        .prefetch(tf.data.AUTOTUNE)
    )
    val_ds = (
        tf.data.Dataset.from_tensor_slices((x_val, y_val))
        .batch(BATCH_SIZE)
        .prefetch(tf.data.AUTOTUNE)
    )

    model, base_model = build_model(len(classes))

    # --- Phase 1: Head Warmup (backbone frozen) ---
    print("\n--- Phase 1: Training Classification Head (18 epochs max) ---")
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=1e-3),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    model.fit(
        train_ds,
        validation_data=val_ds,
        epochs=18,
        class_weight=class_weight,
        callbacks=[
            tf.keras.callbacks.EarlyStopping(
                monitor="val_loss", patience=5, restore_best_weights=True
            )
        ],
        verbose=2,
    )

    # --- Phase 2: Fine-Tune Top 30 Layers of MobileNetV2 ---
    print("\n--- Phase 2: Fine-Tuning Top 30 MobileNetV2 Layers (12 epochs max) ---")
    base_model.trainable = True
    for layer in base_model.layers[:-30]:
        layer.trainable = False

    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=5e-5),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    model.fit(
        train_ds,
        validation_data=val_ds,
        epochs=12,
        class_weight=class_weight,
        callbacks=[
            tf.keras.callbacks.EarlyStopping(
                monitor="val_loss", patience=4, restore_best_weights=True
            ),
            tf.keras.callbacks.ReduceLROnPlateau(
                monitor="val_loss", factor=0.5, patience=2, min_lr=1e-6
            ),
        ],
        verbose=2,
    )

    # --- Export Quantized TFLite ---
    print("\n--- Exporting Quantized TFLite Model ---")
    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    tflite_bytes = converter.convert()
    TFLITE_OUT.write_bytes(tflite_bytes)
    print(f"Saved: {TFLITE_OUT} ({len(tflite_bytes) / (1024 * 1024):.2f} MB)")

    # --- Post-Export Real TFLite Verification ---
    eval_metrics = evaluate_tflite(TFLITE_OUT, x_val, y_val, classes)
    REPORT_OUT.write_text(json.dumps(eval_metrics, indent=2), encoding="utf-8")
    print(f"Saved evaluation report: {REPORT_OUT}")


if __name__ == "__main__":
    main()
