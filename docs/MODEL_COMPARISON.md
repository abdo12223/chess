# Model Comparison: MobileNetV1, ChessCNN, and ResNet-18

Comparison of the three trained chess-piece classifiers in this repository, using their saved checkpoints and the held-out test split (`data/test`, 1,018 images, 13 classes).

- **Evaluation date:** 2026-12-27
- **Input:** single RGB square, resized to the resolution listed for each model
- **Metrics:** recomputed directly from the saved checkpoints; the results match the values recorded in the training notebooks

> **Naming note:** `models/best_cnn.pt` contains a **ResNet-18**, while `models/chess_cnn_scratch.pt` contains the custom **ChessCNN** trained from scratch.

---

## Overview

| Model | Input | Parameters | MACs / image | FLOPs / image | Checkpoint size | Test accuracy | Macro F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **MobileNetV1** (`models/MobileNetV1.pt`) | 64×64 | 1,619,789 (1.62M) | 40.00M | 80.01M | 6.28 MiB | 99.41% | 0.9939 |
| **ChessCNN / CNN** (`models/chess_cnn_scratch.pt`) | 64×64 | 2,193,997 (2.19M) | 43.39M | 86.78M | 8.38 MiB | 99.80% | 0.9981 |
| **ResNet-18** (`models/best_cnn.pt`) | 128×128 | 11,183,181 (11.18M) | 592.19M | 1.184G | 42.74 MiB | 100.00% | 1.0000 |

- **MACs** = multiply-accumulate operations (one multiply + one add) for `Conv2d` and `Linear` layers only.
- **FLOPs** ≈ 2 × MACs; BatchNorm, ReLU, pooling, and softmax are excluded.
- Computations are per single image at each model's **native input resolution** (batch size 1).

---

## 1. Model and training setup

| Model | Checkpoint | Architecture | Initialization | Input | Normalization | Optimizer | Epochs | Batch size | Best val accuracy |
|---|---|---|---|---|---|---:|---:|---:|---:|
| **MobileNetV1** | `models/MobileNetV1.pt` | Custom MobileNetV1: `Conv(3→32, s2)` + 11 depthwise-separable blocks (`32→64→128→256→512→512`) + global avg pool + `Linear(512→13)` | Random (from scratch) | 64×64 | Dataset mean/std | Adam (`lr=1e-3`) | 25 | 64 | 100.00% |
| **ChessCNN** | `models/chess_cnn_scratch.pt` | Custom CNN: 3 conv blocks (`3→32→64→128`) each followed by ReLU + MaxPool, then `Linear(8192→256)` + Dropout(0.3) + `Linear(256→13)` | Random (from scratch) | 64×64 | Dataset mean/std | Adam (`lr=1e-3`) | 25 | 64 | 100.00% |
| **ResNet-18** | `models/best_cnn.pt` | `torchvision.models.resnet18` with `fc` replaced by `Dropout(0.3)` + `Linear(512→13)` | ImageNet-pretrained | 128×128 | ImageNet mean/std | AdamW (`lr=1e-3`, `wd=1e-4`) | 7 | 32 | 100.00% |

Dataset normalization values: `mean=(0.6146, 0.5712, 0.5262)`, `std=(0.2717, 0.2655, 0.2731)`.  
ImageNet normalization values: `mean=(0.485, 0.456, 0.406)`, `std=(0.229, 0.224, 0.225)`.

Training augmentation:

- **MobileNetV1 / ChessCNN:** `RandomCrop(64, padding=4, reflect)` + `ColorJitter(0.2, 0.2, 0.1)` + `GaussianBlur(p=0.2)`.
- **ResNet-18:** `RandomRotation(10°)` + `ColorJitter(0.15, 0.15)`.

Sources: `Notebook/MobileNet.ipynb`, `Notebook/train_scrath.ipynb`, `Notebook/model_training.ipynb`.

---

## 2. Accuracy metrics on `data/test`

Test split: **1,018 images**, 13 classes.

| Model | Test loss ↓ | Accuracy ↑ | Precision (macro) | Recall (macro) | F1 (macro) | F1 (weighted) | Misclassified |
|---|---:|---:|---:|---:|---:|---:|---:|
| **MobileNetV1** | 0.0227 | 99.41% (0.9941) | 0.9943 | 0.9937 | 0.9939 | 0.9941 | 6 / 1,018 |
| **ChessCNN** | 0.0099 | 99.80% (0.9980) | 0.9981 | 0.9981 | 0.9981 | 0.9980 | 2 / 1,018 |
| **ResNet-18** | 0.0015 | 100.00% (1.0000) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0 / 1,018 |

### Per-class accuracy

| Class | Test images | MobileNetV1 | ChessCNN | ResNet-18 |
|---|---:|---:|---:|---:|
| `b_b` | 78 | 100.00% | 100.00% | 100.00% |
| `b_k` | 80 | 97.50% | 100.00% | 100.00% |
| `b_n` | 80 | 100.00% | 100.00% | 100.00% |
| `b_p` | 80 | 100.00% | 97.50% | 100.00% |
| `b_q` | 80 | 100.00% | 100.00% | 100.00% |
| `b_r` | 79 | 100.00% | 100.00% | 100.00% |
| `empty` | 63 | 96.83% | 100.00% | 100.00% |
| `w_B` | 80 | 100.00% | 100.00% | 100.00% |
| `w_K` | 80 | 100.00% | 100.00% | 100.00% |
| `w_N` | 79 | 100.00% | 100.00% | 100.00% |
| `w_P` | 79 | 100.00% | 100.00% | 100.00% |
| `w_Q` | 80 | 100.00% | 100.00% | 100.00% |
| `w_R` | 80 | 97.50% | 100.00% | 100.00% |
| **Total** | **1,018** | **99.41%** | **99.80%** | **100.00%** |

### Misclassified test samples

| Model | Sample | True class | Predicted class | Confidence |
|---|---|---|---|---:|
| MobileNetV1 | `b_k/0042.jpg` | `b_k` | `w_K` | 0.712 |
| MobileNetV1 | `b_k/0077.jpg` | `b_k` | `b_q` | 0.961 |
| MobileNetV1 | `empty/0027.jpg` | `empty` | `w_B` | 0.545 |
| MobileNetV1 | `empty/0033.jpg` | `empty` | `w_P` | 0.614 |
| MobileNetV1 | `w_R/0038.jpg` | `w_R` | `w_P` | 0.986 |
| MobileNetV1 | `w_R/0048.jpg` | `w_R` | `w_P` | 0.994 |
| ChessCNN | `b_p/0024.jpg` | `b_p` | `w_P` | 0.702 |
| ChessCNN | `b_p/0025.jpg` | `b_p` | `w_P` | 0.728 |

ResNet-18 made no mistakes on the test split.

---

## 3. Model size and computation cost

| Metric | MobileNetV1 | ChessCNN | ResNet-18 |
|---|---:|---:|---:|
| Native input resolution | 64×64 | 64×64 | 128×128 |
| Parameters | 1,619,789 | 2,193,997 | 11,183,181 |
| Parameters (millions) | 1.62M | 2.19M | 11.18M |
| Buffers (BatchNorm stats) | 14,743 | 0 | 9,620 |
| Checkpoint tensor elements | 1,634,532 | 2,193,997 | 11,192,801 |
| Checkpoint file size | 6,588,975 B (6.28 MiB) | 8,782,245 B (8.38 MiB) | 44,812,619 B (42.74 MiB) |
| FP32 parameter memory | 6.18 MiB | 8.37 MiB | 42.66 MiB |
| Conv + Linear MACs (native) | 40,004,096 | 43,388,160 | 592,189,952 |
| FLOPs (≈2 × MACs, native) | 80,008,192 | 86,776,320 | 1,184,379,904 |
| MACs at 64×64 (same-input comparison) | 40,004,096 | 43,388,160 | 148,052,480 |
| FLOPs at 64×64 (≈2 × MACs) | 80,008,192 | 86,776,320 | 296,104,960 |

### Relative cost (MobileNetV1 = 1×)

| Metric | MobileNetV1 | ChessCNN | ResNet-18 |
|---|---:|---:|---:|
| Parameters | 1.00× | 1.35× | 6.90× |
| MACs at native resolution | 1.00× | 1.08× | 14.80× |
| MACs at 64×64 | 1.00× | 1.08× | 3.70× |
| Checkpoint size | 1.00× | 1.33× | 6.80× |

Notes:

- ResNet-18 is evaluated at its deployed 128×128 input. At a matched 64×64 input it would still require about **3.7×** the MACs of MobileNetV1.
- Checkpoint file sizes are the actual `.pt` files, which include model weights, BatchNorm buffers, class names, and preprocessing metadata.
- MobileNetV1's depthwise-separable convolutions keep MACs low, but those layers are typically memory-bandwidth bound and may not translate directly into proportionally lower latency on every CPU/runtime.

---

## 4. Measured CPU inference latency (supplementary)

Measured on CPU only (no CUDA), with 4 PyTorch threads on an AMD Ryzen 5 5500H, PyTorch 2.16.0+cpu, `torch.inference_mode()`, after warm-up. Values are median latency.

| Model | Batch 1 (single square) | Batch 64 (one full board) |
|---|---:|---:|
| MobileNetV1 | 3.24 ms | 62.55 ms |
| ChessCNN | 1.17 ms | 52.06 ms |
| ResNet-18 | 12.61 ms | 324.11 ms |

Latency is hardware- and runtime-dependent and should be re-measured on the deployment target (especially on GPU, where depthwise layers may perform differently).

---

## 5. Summary and trade-offs

| Model | Strengths | Weaknesses |
|---|---|---|
| **MobileNetV1** | Smallest checkpoint (6.28 MiB), fewest parameters (1.62M), lowest MACs (40.00M) | Lowest test accuracy of the three (99.41%, 6 errors); slower than ChessCNN on the measured CPU |
| **ChessCNN** | 99.80% test accuracy (2 errors) with lowest measured CPU latency; compact 64×64 pipeline | Slightly more parameters (2.19M) and MACs (43.39M) than MobileNetV1; larger checkpoint (8.38 MiB); not supported by the default app loader |
| **ResNet-18** | Best accuracy (100%, 0 errors, test loss 0.0015/1.0000 F1); best generalization capacity; current default app model | Heaviest by far: ~6.9× parameters, ~14.8× MACs at 128×128, ~6.8× checkpoint size vs MobileNetV1; highest latency |

**Practical reading:**

- **ResNet-18** is the accuracy winner and the model wired into the application by default. Its cost is justified when accuracy headroom and ImageNet-pretrained features matter more than model size or CPU time.
- **ChessCNN** offers the best accuracy-per-millisecond on the tested CPU: only 2 test errors with 64×64 inputs and about 6× lower full-board latency than ResNet-18.
- **MobileNetV1** is the most compact model in memory and FLOPs, but its depthwise blocks did not produce the lowest latency on this CPU, and it had the most test errors (6).

**Caveat:** All three models are near or at the ceiling on the clean 1,018-image test split (99.41%–100%), so the gap of 6 → 2 → 0 errors is small and does not by itself prove superior live-screen robustness. The dataset is a single fixed split, and live-screen accuracy has not been established here. These numbers come from a single evaluation run on `data/test`.

---

## 6. Methodology

- Loaded each checkpoint with `torch.load(..., weights_only=True)` and inferred preprocessing from its metadata (`img_size`, `mean`, `std`, `classes`).
- Evaluated all 1,018 test images with the exact per-model eval pipeline; computed accuracy, macro/weighted precision, recall, F1, log loss, and per-class accuracy.
- Counted MACs with forward hooks on every `Conv2d` and `Linear` layer:
  - Conv2d: `outputs × (in_channels / groups) × kernel_h × kernel_w`
  - Linear: `outputs × in_features`
- Approximated FLOPs as `2 × MACs`.
- Reported checkpoint sizes from the actual files on disk and FP32 parameter memory as `parameters × 4 bytes`.
