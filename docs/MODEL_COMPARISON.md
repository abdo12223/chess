# Model Comparison: MobileNetV1, ChessCNN, and ResNet-18

Comparison of the three trained chess-piece classifiers in this repository, using their saved checkpoints and the held-out test split (`data/test`, 1,018 images, 13 classes).

- **Evaluation date:** 2026-12-27
- **Input:** single RGB square, resized to the resolution listed for each model
- **Metrics:** recomputed directly from the saved checkpoints; the results match the values recorded in the training notebooks

> **Naming note:** `models/best_cnn.pt` contains a **ResNet-18**, while `models/chess_cnn_scratch.pt` contains the custom **ChessCNN** trained from scratch.

> **MobileNetV1 update:** the comparison reflects the current `models/MobileNetV1.pt` checkpoint (`alpha=0.75`, initial stride 1, 6 depthwise-separable blocks).

---

## Overview

| Model | Input | Parameters | MACs / image | FLOPs / image | Checkpoint size | Test accuracy | Macro F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **MobileNetV1** (`models/MobileNetV1.pt`) | 64×64 | 158,845 (0.16M) | 43.39M | 86.79M | 0.65 MiB | 99.90% | 0.9990 |
| **ChessCNN / CNN** (`models/chess_cnn_scratch.pt`) | 64×64 | 2,193,997 (2.19M) | 43.39M | 86.78M | 8.38 MiB | 99.80% | 0.9981 |
| **ResNet-18** (`models/best_cnn.pt`) | 128×128 | 11,183,181 (11.18M) | 592.19M | 1.184G | 42.74 MiB | 100.00% | 1.0000 |

- **MACs** = multiply-accumulate operations (one multiply + one add) for `Conv2d` and `Linear` layers only.
- **FLOPs** ≈ 2 × MACs; BatchNorm, ReLU, pooling, and softmax are excluded.
- Computations are per single image at each model's **native input resolution** (batch size 1).

---

## 1. Model and training setup

| Model | Checkpoint | Architecture | Initialization | Input | Normalization | Optimizer | Epochs | Batch size | Best val accuracy |
|---|---|---|---|---|---|---:|---:|---:|---:|
| **MobileNetV1** | `models/MobileNetV1.pt` | Custom MobileNetV1 with width multiplier `alpha=0.75`: `Conv(3→24, s1)` + 6 depthwise-separable blocks (`24→48→96→96→192→192→384`) + global avg pool + `Linear(384→13)` | Random (from scratch) | 64×64 | Dataset mean/std | Adam (`lr=1e-3`) | 25 | 64 | 100.00% |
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
| **MobileNetV1** | 0.0231 | 99.90% (0.9990) | 0.9991 | 0.9990 | 0.9990 | 0.9990 | 1 / 1,018 |
| **ChessCNN** | 0.0099 | 99.80% (0.9980) | 0.9981 | 0.9981 | 0.9981 | 0.9980 | 2 / 1,018 |
| **ResNet-18** | 0.0015 | 100.00% (1.0000) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0 / 1,018 |

### Per-class accuracy

| Class | Test images | MobileNetV1 | ChessCNN | ResNet-18 |
|---|---:|---:|---:|---:|
| `b_b` | 78 | 100.00% | 100.00% | 100.00% |
| `b_k` | 80 | 100.00% | 100.00% | 100.00% |
| `b_n` | 80 | 100.00% | 100.00% | 100.00% |
| `b_p` | 80 | 100.00% | 97.50% | 100.00% |
| `b_q` | 80 | 98.75% | 100.00% | 100.00% |
| `b_r` | 79 | 100.00% | 100.00% | 100.00% |
| `empty` | 63 | 100.00% | 100.00% | 100.00% |
| `w_B` | 80 | 100.00% | 100.00% | 100.00% |
| `w_K` | 80 | 100.00% | 100.00% | 100.00% |
| `w_N` | 79 | 100.00% | 100.00% | 100.00% |
| `w_P` | 79 | 100.00% | 100.00% | 100.00% |
| `w_Q` | 80 | 100.00% | 100.00% | 100.00% |
| `w_R` | 80 | 100.00% | 100.00% | 100.00% |
| **Total** | **1,018** | **99.90%** | **99.80%** | **100.00%** |

### Misclassified test samples

| Model | Sample | True class | Predicted class | Confidence |
|---|---|---|---|---:|
| MobileNetV1 | `b_q/0075.jpg` | `b_q` | `b_k` | 0.302 |
| ChessCNN | `b_p/0024.jpg` | `b_p` | `w_P` | 0.702 |
| ChessCNN | `b_p/0025.jpg` | `b_p` | `w_P` | 0.728 |

ResNet-18 made no mistakes on the test split.

---

## 3. Model size and computation cost

| Metric | MobileNetV1 | ChessCNN | ResNet-18 |
|---|---:|---:|---:|
| Native input resolution | 64×64 | 64×64 | 128×128 |
| Parameters | 158,845 | 2,193,997 | 11,183,181 |
| Parameters (millions) | 0.16M | 2.19M | 11.18M |
| Buffers (BatchNorm stats) | 3,373 | 0 | 9,620 |
| Checkpoint tensor elements | 162,218 | 2,193,997 | 11,192,801 |
| Checkpoint file size | 677,899 B (0.65 MiB) | 8,782,245 B (8.38 MiB) | 44,812,619 B (42.74 MiB) |
| FP32 parameter memory | 0.61 MiB | 8.37 MiB | 42.66 MiB |
| Conv + Linear MACs (native) | 43,393,920 | 43,388,160 | 592,189,952 |
| FLOPs (≈2 × MACs, native) | 86,787,840 | 86,776,320 | 1,184,379,904 |
| MACs at 64×64 (same-input comparison) | 43,393,920 | 43,388,160 | 148,052,480 |
| FLOPs at 64×64 (≈2 × MACs) | 86,787,840 | 86,776,320 | 296,104,960 |

### Relative cost (MobileNetV1 = 1×)

| Metric | MobileNetV1 | ChessCNN | ResNet-18 |
|---|---:|---:|---:|
| Parameters | 1.00× | 13.81× | 70.40× |
| MACs at native resolution | 1.00× | 1.00× | 13.65× |
| MACs at 64×64 | 1.00× | 1.00× | 3.41× |
| Checkpoint size | 1.00× | 12.96× | 66.11× |

Notes:

- ResNet-18 is evaluated at its deployed 128×128 input. At a matched 64×64 input it would still require about **3.4×** the MACs of MobileNetV1 and ChessCNN.
- MobileNetV1 and ChessCNN have essentially identical MAC counts (43.39M; ChessCNN is 5,760 MACs lower, <0.02%), even though ChessCNN has **13.8× more parameters** and a **13× larger checkpoint** than MobileNetV1.
- Checkpoint file sizes are the actual `.pt` files, which include model weights, BatchNorm buffers, class names, and preprocessing metadata.
- MobileNetV1's depthwise-separable convolutions keep parameter count and MACs low, but those layers are typically memory-bandwidth bound and may not translate directly into proportionally lower latency on every CPU/runtime.

---

## 4. Measured CPU inference latency (supplementary)

Measured on CPU only (no CUDA), with 4 PyTorch threads on an AMD Ryzen 5 5500H, PyTorch 2.16.0+cpu, `torch.inference_mode()`, after warm-up. Values are median latency across three timing rounds.

| Model | Batch 1 (single square) | Batch 64 (one full board) |
|---|---:|---:|
| MobileNetV1 | 1.84 ms | 166.64 ms |
| ChessCNN | 1.19 ms | 48.62 ms |
| ResNet-18 | 11.11 ms | 317.92 ms |

Latency is hardware- and runtime-dependent and should be re-measured on the deployment target (especially on GPU, where depthwise layers may perform differently). Despite matching ChessCNN's MAC count, MobileNetV1 is about **3.4× slower batch-64** on this CPU, showing that MAC counts alone do not predict depthwise-convolution latency.

---

## 5. Summary and trade-offs

| Model | Strengths | Weaknesses |
|---|---|---|
| **MobileNetV1** | Smallest checkpoint (0.65 MiB), fewest parameters (0.16M); 99.90% test accuracy (1 error); MACs essentially tied with ChessCNN (43.39M) | ~3.4× slower batch-64 than ChessCNN despite matching MACs; depthwise blocks do not translate into proportionally lower measured latency |
| **ChessCNN** | 99.80% test accuracy (2 errors); lowest measured CPU latency (48.62 ms per full board); MACs essentially tied with MobileNetV1 (43.39M) | 13.8× more parameters (2.19M) and 13× larger checkpoint (8.38 MiB) than MobileNetV1; not supported by the default app loader |
| **ResNet-18** | Best accuracy (100%, 0 errors, test loss 0.0015/1.0000 F1); best generalization capacity; current default app model | Heaviest by far: ~70× parameters, ~13.7× MACs at 128×128, ~66× checkpoint size vs MobileNetV1; highest latency (317.92 ms per full board) |

**Practical reading:**

- **ResNet-18** is the accuracy winner and the model wired into the application by default. Its cost is justified when accuracy headroom and ImageNet-pretrained features matter more than model size or CPU time.
- **ChessCNN** offers the best accuracy-per-millisecond on the tested CPU: 99.80% (2 errors) with 64×64 inputs and about **6.5× lower full-board latency than ResNet-18** and **3.4× lower than MobileNetV1**.
- **MobileNetV1** is by far the most compact model (0.16M parameters, 0.65 MiB checkpoint) and reaches 99.90% (1 error) on the test split, with MACs on par with ChessCNN. Its full-board latency (166.64 ms) is about 3.4× slower than ChessCNN but about 1.9× faster than ResNet-18 on the tested CPU, likely due to memory-bound depthwise layers and high-resolution early feature maps.
- Accuracy differences are tiny: 0, 1, and 2 errors out of 1,018 images.

**Caveat:** All three models are near or at the ceiling on the clean 1,018-image test split (99.80%–100%), so the gap of 2 → 1 → 0 errors is not by itself evidence of superior live-screen robustness. The dataset is a single fixed split, and live-screen accuracy has not been established here. These numbers come from a single evaluation run on `data/test`.

---

## 6. Methodology

- Loaded each checkpoint with `torch.load(..., weights_only=True)` and inferred preprocessing from its metadata (`img_size`, `mean`, `std`, `classes`).
- Evaluated all 1,018 test images with the exact per-model eval pipeline; computed accuracy, macro/weighted precision, recall, F1, log loss, and per-class accuracy.
- Counted MACs with forward hooks on every `Conv2d` and `Linear` layer:
  - Conv2d: `outputs × (in_channels / groups) × kernel_h × kernel_w`
  - Linear: `outputs × in_features`
- Approximated FLOPs as `2 × MACs`.
- Reported checkpoint sizes from the actual files on disk and FP32 parameter memory as `parameters × 4 bytes`.
