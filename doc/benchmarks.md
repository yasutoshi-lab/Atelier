# 端末ごとの生成速度

<!-- bench/report.py が bench/results/ から生成する。手で書き換えない -->

`bench/run.sh` で測った結果の一覧。端末ごとに、setup.sh の `--mode`（accuracy・balance）の予算で選ぶ DiT × TE の組み合わせを測っている。
測り方・条件・指標の定義は [bench/README.md](../bench/README.md) を参照。新しい端末で測る手順は
[新しい端末でベンチマークを測る](benchmark-guide.md) にある。測ったら `bench/report.py` でこの文書を作り直す。

今の仕様（#106）で測った結果はまだ無い。


## 旧仕様の結果（schema 1）

#106 より前の仕様で測った結果。TE はベースモデルの BF16 に固定し、端末に収まる DiT の量子化 × オフロード方式を総当たりで測った。GGUF は旧配布元（`abenzerps/Qwen-Image-2.1-Turbo-Quantized`）のもので、完全精度は公式の Qwen/Qwen-Image-2.1-Turbo の DiT。上の表とは直接比べない。

### 端末

| 端末 | 日付 | GPU | CPU | RAM | ドライバ | 詳細 |
|---|---|---|---|---|---|---|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 20261109 | RTX 3060 12 GiB | 11th Gen Intel(R) Core(TM) i5-11400F @ 2.60GHz | DDR4-3200・48 GiB（4 枚、OS から 46.9 GiB） | 620.70.06 | [summary](../bench/results/i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-20261109/summary.md)・[所見](../bench/results/i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-20261109/notes.md) |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | 20261109 | RTX A6000 48 GiB | AMD Ryzen 9 7950X 16-Core Processor | DDR5-5200・64 GiB（2 枚、OS から 61.9 GiB） | 575.51.03 | [summary](../bench/results/ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129-20261109/summary.md)・[所見](../bench/results/ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129-20261109/notes.md) |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | 20261109 | RTX PRO 6000 Blackwell Max-Q 96 GiB（2 枚のうち 1 枚を使用） | AMD Ryzen Threadripper PRO 7975WX 32-Cores | DDR5-5200・512 GiB（4 枚、OS から 503.2 GiB） | 575.51.03 | [summary](../bench/results/ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129-20261109/summary.md)・[所見](../bench/results/ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129-20261109/notes.md) |

### text-to-image（8 ステップ・CFG 1）

PSNR・SSIM は、端末ごとに最も精度の高い組み合わせ（「基準」）と比べた値。完全精度（公式の Qwen/Qwen-Image-2.1-Turbo の BF16）を測れた端末ではそれが基準で、測れなかった端末（Q8_0 で VRAM 不足があった、など）では Q8_0 が基準。端末をまたいでは比べない。

| 端末 | 量子化 | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | BF16（公式） | full-layer | 25.36 秒 | 2.124 秒 | 2.37 | 109.3 秒 | 7,197 MiB | 37,671 MiB | 基準 | 基準 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q8_0 | full-layer | 26.22 秒 | 2.389 秒 | 2.29 | 118.2 秒 | 6,425 MiB | 29,476 MiB | 37.25 dB | 0.9863 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q6_K | full-layer | 26.17 秒 | 2.381 秒 | 2.29 | 122.1 秒 | 6,375 MiB | 29,502 MiB | 33.3 dB | 0.9778 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q5_K_M | te-layer | 26.2 秒 | 2.39 秒 | 2.29 | 113.1 秒 | 10,923 MiB | 22,730 MiB | 28.09 dB | 0.9316 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q5_K_M | full-layer | 26.2 秒 | 2.386 秒 | 2.29 | 110.3 秒 | 6,347 MiB | 30,927 MiB | 28.09 dB | 0.9316 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q4_K_M | te-layer | 26.17 秒 | 2.389 秒 | 2.29 | 113.1 秒 | 10,091 MiB | 23,522 MiB | 25.8 dB | 0.9135 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q4_K_M | full-layer | 26.18 秒 | 2.38 秒 | 2.29 | 109.1 秒 | 6,313 MiB | 31,166 MiB | 25.8 dB | 0.9135 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q4_0 | te-layer | 26.2 秒 | 2.39 秒 | 2.29 | 110.2 秒 | 10,091 MiB | 21,303 MiB | 22.79 dB | 0.8876 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q4_0 | full-layer | 26.19 秒 | 2.38 秒 | 2.29 | 110.2 秒 | 6,313 MiB | 25,356 MiB | 22.79 dB | 0.8876 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | BF16（公式） | none | 6.0 秒 | 0.563 秒 | 10.0 | 30.0 秒 | 33,069 MiB | 1,958 MiB | 基準 | 基準 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | BF16（公式） | te-layer | 6.62 秒 | 0.575 秒 | 9.06 | 39.6 秒 | 19,839 MiB | 21,439 MiB | 同一 | 1.0 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | BF16（公式） | full-layer | 6.67 秒 | 0.535 秒 | 9.0 | 53.6 秒 | 7,395 MiB | 37,818 MiB | 同一 | 1.0 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q8_0 | none | 6.25 秒 | 0.591 秒 | 9.6 | 39.2 秒 | 27,795 MiB | 2,014 MiB | 38.72 dB | 0.9833 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q8_0 | te-layer | 6.87 秒 | 0.601 秒 | 8.74 | 41.8 秒 | 13,617 MiB | 21,456 MiB | 38.72 dB | 0.9833 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q8_0 | full-layer | 6.89 秒 | 0.583 秒 | 8.71 | 49.8 秒 | 6,623 MiB | 32,015 MiB | 38.72 dB | 0.9833 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q6_K | none | 6.62 秒 | 0.631 秒 | 9.06 | 34.6 秒 | 25,891 MiB | 1,974 MiB | 33.05 dB | 0.9708 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q6_K | te-layer | 7.12 秒 | 0.629 秒 | 8.43 | 40.1 秒 | 11,953 MiB | 22,825 MiB | 33.05 dB | 0.9708 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q6_K | full-layer | 7.13 秒 | 0.609 秒 | 8.41 | 51.1 秒 | 6,573 MiB | 29,513 MiB | 33.05 dB | 0.9708 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q5_K_M | none | 6.63 秒 | 0.632 秒 | 9.04 | 34.6 秒 | 24,991 MiB | 1,943 MiB | 28.65 dB | 0.9517 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q5_K_M | te-layer | 7.13 秒 | 0.631 秒 | 8.41 | 40.1 秒 | 11,121 MiB | 21,876 MiB | 28.65 dB | 0.9517 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q5_K_M | full-layer | 7.15 秒 | 0.611 秒 | 8.39 | 51.1 秒 | 6,545 MiB | 30,085 MiB | 28.65 dB | 0.9517 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q4_K_M | none | 6.61 秒 | 0.629 秒 | 9.08 | 33.6 秒 | 24,059 MiB | 1,959 MiB | 25.06 dB | 0.914 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q4_K_M | te-layer | 7.11 秒 | 0.629 秒 | 8.44 | 39.1 秒 | 10,289 MiB | 26,663 MiB | 25.06 dB | 0.914 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q4_K_M | full-layer | 7.12 秒 | 0.607 秒 | 8.43 | 49.1 秒 | 6,511 MiB | 30,822 MiB | 25.06 dB | 0.914 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q4_0 | none | 6.35 秒 | 0.601 秒 | 9.44 | 48.3 秒 | 24,059 MiB | 1,988 MiB | 23.23 dB | 0.8868 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q4_0 | te-layer | 6.87 秒 | 0.601 秒 | 8.73 | 39.8 秒 | 10,289 MiB | 21,255 MiB | 23.23 dB | 0.8868 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q4_0 | full-layer | 6.88 秒 | 0.583 秒 | 8.71 | 47.8 秒 | 6,511 MiB | 25,423 MiB | 23.23 dB | 0.8868 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | BF16（公式） | none | 2.7 秒 | 0.247 秒 | 22.25 | 23.8 秒 | 33,995 MiB | 2,173 MiB | 基準 | 基準 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | BF16（公式） | te-layer | 2.97 秒 | 0.25 秒 | 20.2 | 32.1 秒 | 20,815 MiB | 21,541 MiB | 同一 | 1.0 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | BF16（公式） | full-layer | 3.03 秒 | 0.227 秒 | 19.8 | 41.1 秒 | 8,371 MiB | 37,947 MiB | 同一 | 1.0 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q8_0 | none | 2.88 秒 | 0.267 秒 | 20.83 | 30.4 秒 | 28,149 MiB | 2,176 MiB | 35.36 dB | 0.9761 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q8_0 | te-layer | 3.12 秒 | 0.267 秒 | 19.23 | 33.2 秒 | 14,845 MiB | 21,932 MiB | 35.36 dB | 0.9761 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q8_0 | full-layer | 3.16 秒 | 0.256 秒 | 18.98 | 39.2 秒 | 7,851 MiB | 29,747 MiB | 35.36 dB | 0.9761 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q6_K | none | 3.02 秒 | 0.281 秒 | 19.89 | 26.1 秒 | 26,731 MiB | 2,150 MiB | 32.73 dB | 0.9674 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q6_K | te-layer | 3.24 秒 | 0.281 秒 | 18.5 | 32.3 秒 | 13,181 MiB | 23,300 MiB | 32.73 dB | 0.9674 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q6_K | full-layer | 3.26 秒 | 0.265 秒 | 18.43 | 39.3 秒 | 7,801 MiB | 29,762 MiB | 32.73 dB | 0.9674 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q5_K_M | none | 3.02 秒 | 0.282 秒 | 19.85 | 26.1 秒 | 25,805 MiB | 2,157 MiB | 27.93 dB | 0.9354 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q5_K_M | te-layer | 3.25 秒 | 0.281 秒 | 18.48 | 32.3 秒 | 12,349 MiB | 21,962 MiB | 27.93 dB | 0.9354 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q5_K_M | full-layer | 3.26 秒 | 0.266 秒 | 18.41 | 38.3 秒 | 7,773 MiB | 30,614 MiB | 27.93 dB | 0.9354 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q4_K_M | none | 3.01 秒 | 0.28 秒 | 19.95 | 25.1 秒 | 24,873 MiB | 2,165 MiB | 24.71 dB | 0.9068 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q4_K_M | te-layer | 3.23 秒 | 0.279 秒 | 18.56 | 31.3 秒 | 11,387 MiB | 21,538 MiB | 24.71 dB | 0.9068 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q4_K_M | full-layer | 3.23 秒 | 0.263 秒 | 18.56 | 35.3 秒 | 7,739 MiB | 31,170 MiB | 24.71 dB | 0.9068 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q4_0 | none | 2.94 秒 | 0.272 秒 | 20.43 | 25.0 秒 | 24,873 MiB | 2,157 MiB | 23.13 dB | 0.8801 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q4_0 | te-layer | 3.17 秒 | 0.272 秒 | 18.96 | 31.3 秒 | 11,387 MiB | 21,525 MiB | 23.13 dB | 0.8801 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q4_0 | full-layer | 3.17 秒 | 0.256 秒 | 18.94 | 35.3 秒 | 7,739 MiB | 25,671 MiB | 23.13 dB | 0.8801 | 0/8 |

### 参考画像 1 枚（8 ステップ・CFG 1）

PSNR・SSIM は、端末ごとに最も精度の高い組み合わせ（「基準」）と比べた値。完全精度（公式の Qwen/Qwen-Image-2.1-Turbo の BF16）を測れた端末ではそれが基準で、測れなかった端末（Q8_0 で VRAM 不足があった、など）では Q8_0 が基準。端末をまたいでは比べない。

| 端末 | 量子化 | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | BF16（公式） | full-layer | 31.84 秒 | 2.76 秒 | 1.88 | — | 8,489 MiB | 37,942 MiB | 基準 | 基準 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q8_0 | full-layer | 32.61 秒 | 3.03 秒 | 1.84 | — | 8,277 MiB | 29,752 MiB | 49.03 dB | 0.9979 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q6_K | full-layer | 32.55 秒 | 3.03 秒 | 1.84 | — | 8,227 MiB | 29,740 MiB | 45.53 dB | 0.9966 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q5_K_M | te-layer | — | — | — | — | 11,839 MiB | 22,910 MiB | — | — | 4/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q5_K_M | full-layer | 32.63 秒 | 3.03 秒 | 1.84 | — | 8,199 MiB | 31,105 MiB | 40.72 dB | 0.9952 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q4_K_M | te-layer | 32.59 秒 | 3.04 秒 | 1.84 | — | 11,877 MiB | 23,714 MiB | 34.1 dB | 0.9891 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q4_K_M | full-layer | 32.59 秒 | 3.03 秒 | 1.84 | — | 8,165 MiB | 31,345 MiB | 34.1 dB | 0.9891 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q4_0 | te-layer | 32.61 秒 | 3.04 秒 | 1.84 | — | 11,877 MiB | 21,565 MiB | 30.59 dB | 0.9823 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q4_0 | full-layer | 32.62 秒 | 3.03 秒 | 1.84 | — | 8,165 MiB | 25,635 MiB | 30.59 dB | 0.9823 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | BF16（公式） | none | 8.0 秒 | 0.738 秒 | 7.5 | — | 34,361 MiB | 2,201 MiB | 基準 | 基準 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | BF16（公式） | te-layer | 8.36 秒 | 0.742 秒 | 7.17 | — | 21,501 MiB | 21,688 MiB | 53.31 dB | 0.9982 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | BF16（公式） | full-layer | 8.43 秒 | 0.698 秒 | 7.12 | — | 8,687 MiB | 38,062 MiB | 53.31 dB | 0.9982 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q8_0 | none | 8.26 秒 | 0.764 秒 | 7.27 | — | 28,501 MiB | 2,234 MiB | 48.51 dB | 0.9963 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q8_0 | te-layer | 8.61 秒 | 0.769 秒 | 6.96 | — | 15,467 MiB | 21,731 MiB | 48.34 dB | 0.9964 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q8_0 | full-layer | 8.64 秒 | 0.749 秒 | 6.94 | — | 8,475 MiB | 32,209 MiB | 48.34 dB | 0.9964 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q6_K | none | 8.56 秒 | 0.8 秒 | 7.01 | — | 26,985 MiB | 2,210 MiB | 42.98 dB | 0.9937 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q6_K | te-layer | 8.88 秒 | 0.8 秒 | 6.76 | — | 13,803 MiB | 23,021 MiB | 43.18 dB | 0.9939 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q6_K | full-layer | 8.89 秒 | 0.775 秒 | 6.75 | — | 8,425 MiB | 29,754 MiB | 43.18 dB | 0.9939 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q5_K_M | none | 8.58 秒 | 0.8 秒 | 7.0 | — | 26,085 MiB | 2,172 MiB | 40.97 dB | 0.9925 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q5_K_M | te-layer | 8.89 秒 | 0.8 秒 | 6.75 | — | 12,971 MiB | 22,052 MiB | 41.07 dB | 0.9926 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q5_K_M | full-layer | 8.91 秒 | 0.775 秒 | 6.73 | — | 8,397 MiB | 30,280 MiB | 41.07 dB | 0.9926 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q4_K_M | none | 8.54 秒 | 0.797 秒 | 7.02 | — | 25,347 MiB | 2,228 MiB | 37.81 dB | 0.9866 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q4_K_M | te-layer | 8.86 秒 | 0.797 秒 | 6.77 | — | 12,333 MiB | 26,869 MiB | 37.68 dB | 0.9867 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q4_K_M | full-layer | 8.87 秒 | 0.775 秒 | 6.77 | — | 8,363 MiB | 31,028 MiB | 37.68 dB | 0.9867 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q4_0 | none | 8.3 秒 | 0.769 秒 | 7.23 | — | 25,347 MiB | 2,201 MiB | 35.94 dB | 0.9727 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q4_0 | te-layer | 8.62 秒 | 0.769 秒 | 6.96 | — | 12,333 MiB | 21,555 MiB | 35.84 dB | 0.9723 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | Q4_0 | full-layer | 8.62 秒 | 0.746 秒 | 6.96 | — | 8,363 MiB | 25,662 MiB | 35.84 dB | 0.9723 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | BF16（公式） | none | 3.56 秒 | 0.323 秒 | 16.87 | — | 35,737 MiB | 2,492 MiB | 基準 | 基準 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | BF16（公式） | te-layer | 3.77 秒 | 0.328 秒 | 15.93 | — | 22,927 MiB | 21,841 MiB | 53.08 dB | 0.9983 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | BF16（公式） | full-layer | 3.83 秒 | 0.3 秒 | 15.68 | — | 10,113 MiB | 38,239 MiB | 53.08 dB | 0.9983 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q8_0 | none | 3.72 秒 | 0.341 秒 | 16.12 | — | 30,735 MiB | 2,510 MiB | 50.16 dB | 0.9971 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q8_0 | te-layer | 3.92 秒 | 0.345 秒 | 15.3 | — | 17,475 MiB | 22,172 MiB | 48.66 dB | 0.9967 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q8_0 | full-layer | 3.96 秒 | 0.332 秒 | 15.14 | — | 10,483 MiB | 30,084 MiB | 48.66 dB | 0.9967 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q6_K | none | 3.91 秒 | 0.36 秒 | 15.36 | — | 28,669 MiB | 2,455 MiB | 45.5 dB | 0.9946 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q6_K | te-layer | 4.05 秒 | 0.359 秒 | 14.8 | — | 15,811 MiB | 23,539 MiB | 45.96 dB | 0.995 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q6_K | full-layer | 4.07 秒 | 0.342 秒 | 14.75 | — | 10,433 MiB | 30,100 MiB | 45.96 dB | 0.995 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q5_K_M | none | 3.91 秒 | 0.36 秒 | 15.35 | — | 27,873 MiB | 2,453 MiB | 42.53 dB | 0.9933 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q5_K_M | te-layer | 4.05 秒 | 0.359 秒 | 14.82 | — | 14,979 MiB | 22,203 MiB | 42.05 dB | 0.9932 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q5_K_M | full-layer | 4.06 秒 | 0.342 秒 | 14.76 | — | 10,405 MiB | 30,862 MiB | 42.05 dB | 0.9932 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q4_K_M | none | 3.89 秒 | 0.358 秒 | 15.42 | — | 26,941 MiB | 2,519 MiB | 37.1 dB | 0.9613 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q4_K_M | te-layer | 4.04 秒 | 0.358 秒 | 14.83 | — | 13,951 MiB | 21,869 MiB | 37.14 dB | 0.9609 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q4_K_M | full-layer | 4.04 秒 | 0.34 秒 | 14.84 | — | 10,371 MiB | 31,439 MiB | 37.14 dB | 0.9609 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q4_0 | none | 3.83 秒 | 0.35 秒 | 15.69 | — | 26,941 MiB | 2,481 MiB | 36.93 dB | 0.9847 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q4_0 | te-layer | 3.97 秒 | 0.349 秒 | 15.12 | — | 13,951 MiB | 21,886 MiB | 36.48 dB | 0.9843 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | Q4_0 | full-layer | 3.98 秒 | 0.333 秒 | 15.08 | — | 10,371 MiB | 26,017 MiB | 36.48 dB | 0.9843 | 0/4 |

## 過去の記録

`bench/` を作る前に、別の手順で測った記録。条件が違うので、上の表とは直接比べない。

- [量子化×オフロードの比較（参考画像あり・UC 版・50 ステップ、RTX 4090 Laptop、2026-11-05）](../bench/archive/quant-bench-20261105/) — [仕組み](how-it-works.md#参考画像から生成する場合12) に考察
- [UC 版と Turbo 版の比較（Q8_0・te-layer、RTX 4090 Laptop、2026-11-05）](../bench/archive/turbo-compare-20261105/) — [UC 版と Turbo 版の比較](turbo-compare.md) に考察
- [RTX 3060・Q8_0・full-layer の text-to-image（2026-11-09）](../bench/archive/bench-rtx3060-20261109/) — 1 枚 26.2 秒（8 枚）
