# 端末ごとの生成速度

<!-- bench/report.py が bench/results/ から生成する。手で書き換えない -->

`bench/run.sh` で測った結果の一覧。端末ごとに、setup.sh の `--mode`（accuracy・balance）の予算で選ぶ DiT × TE の組み合わせを測っている。
測り方・条件・指標の定義は [bench/README.md](../bench/README.md) を参照。新しい端末で測る手順は
[新しい端末でベンチマークを測る](benchmark-guide.md) にある。測ったら `bench/report.py` でこの文書を作り直す。

## 端末

| 端末 | 日付 | GPU | CPU | RAM | ドライバ | 詳細 |
|---|---|---|---|---|---|---|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 20261114 | RTX 3060 12 GiB（2 枚のうち 1 枚を使用） | 11th Gen Intel(R) Core(TM) i5-11400F @ 2.60GHz | DDR4-3200・48 GiB（4 枚、OS から 46.9 GiB） | 620.70.06 | [summary](../bench/results/i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-20261114/summary.md)・[所見](../bench/results/i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-20261114/notes.md) |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 20261113 | RTX 4090 Laptop GPU 16 GiB | Intel(R) Core(TM) i9-14900HX | DDR5-4800・64 GiB（2 枚、OS から 62.5 GiB） | 580.95.05 | [summary](../bench/results/i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130-20261113/summary.md)・[所見](../bench/results/i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130-20261113/notes.md) |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | 20261114 | RTX A6000 48 GiB | AMD Ryzen 9 7950X 16-Core Processor | DDR5-5200・64 GiB（2 枚、OS から 61.9 GiB） | 575.51.03 | [summary](../bench/results/ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129-20261114/summary.md)・[所見](../bench/results/ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129-20261114/notes.md) |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | 20261114 | RTX PRO 6000 Blackwell Max-Q 96 GiB（2 枚のうち 1 枚を使用） | AMD Ryzen Threadripper PRO 7975WX 32-Cores | DDR5-5200・512 GiB（4 枚、OS から 503.2 GiB） | 575.51.03 | [summary](../bench/results/ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129-20261114/summary.md)・[所見](../bench/results/ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129-20261114/notes.md) |

## 基準の組

①②の固定する側（setup.sh がそのモードで選ぶ組）。予算は計測のジョブのメモリ上限を総容量の代わりにして決める。

| 端末 | モード | 予算 | 基準の組 |
|---|---|---|---|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy | RAM 36.8 GiB（メモリ上限 40.0 GiB の 92%）・VRAM 11.6 GiB（総容量 12.0 GiB の 97%） | DiT Q8_0 × TE BF16（safetensors）・full-layer |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance | RAM 24.0 GiB（メモリ上限 40.0 GiB の 60%）・VRAM 11.6 GiB（総容量 12.0 GiB の 97%） | DiT Q8_0 × TE Q5_K_M・full-layer |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy | RAM 43.2 GiB（メモリ上限 47.0 GiB の 92%）・VRAM 15.5 GiB（総容量 16.0 GiB の 97%） | DiT BF16 × TE BF16（safetensors）・full-layer |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance | RAM 28.2 GiB（メモリ上限 47.0 GiB の 60%）・VRAM 15.5 GiB（総容量 16.0 GiB の 97%） | DiT Q8_0 × TE Q8_0・full-layer |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy | RAM 43.2 GiB（メモリ上限 47.0 GiB の 92%）・VRAM 46.5 GiB（総容量 48.0 GiB の 97%） | DiT BF16 × TE BF16（safetensors）・none |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | balance | RAM 28.2 GiB（メモリ上限 47.0 GiB の 60%）・VRAM 46.5 GiB（総容量 48.0 GiB の 97%） | DiT BF16 × TE BF16（safetensors）・none |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy | RAM 43.2 GiB（メモリ上限 47.0 GiB の 92%）・VRAM 92.7 GiB（総容量 95.6 GiB の 97%） | DiT BF16 × TE BF16（safetensors）・none |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | balance | RAM 28.2 GiB（メモリ上限 47.0 GiB の 60%）・VRAM 92.7 GiB（総容量 95.6 GiB の 97%） | DiT BF16 × TE BF16（safetensors）・none |

## text-to-image（8 ステップ・CFG 1）

集合: ① は TE を基準の組に固定して DiT を替えたもの、② は DiT を固定して TE を替えたもの（モードごと）、③ は DiT と TE が同じ量子化の組。PSNR・SSIM は、端末ごとに推定の画質が最も高い組（「基準」。BF16 × BF16 が測れればそれ）と比べた値で、端末をまたいでは比べない。

| 端末 | 集合 | DiT | TE | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ①・accuracy ② | Q8_0 | BF16（safetensors） | full-layer | 26.48 秒 | 2.41 秒 | 2.27 | 144.5 秒 | 6,425 MiB | 32,456 MiB | 基準 | 基準 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | Q6_K | BF16（safetensors） | full-layer | 26.55 秒 | 2.417 秒 | 2.26 | 125.5 秒 | 6,375 MiB | 31,451 MiB | 34.09 dB | 0.9802 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・③ | Q8_0 | Q8_0 | full-layer | 25.79 秒 | 2.422 秒 | 2.33 | 137.9 秒 | 5,725 MiB | 25,333 MiB | 35.54 dB | 0.9712 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ② | Q8_0 | Q6_K | full-layer | 25.63 秒 | 2.428 秒 | 2.34 | 90.5 秒 | 5,493 MiB | 25,414 MiB | 31.53 dB | 0.9621 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | Q6_K | Q6_K | full-layer | 25.56 秒 | 2.419 秒 | 2.35 | 111.5 秒 | 5,393 MiB | 24,411 MiB | 30.83 dB | 0.9645 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | Q5_K_M | BF16（safetensors） | full-layer | 26.63 秒 | 2.454 秒 | 2.25 | 121.5 秒 | 6,479 MiB | 29,985 MiB | 28.71 dB | 0.9353 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ①・balance ② | Q8_0 | Q5_K_M | full-layer | 25.53 秒 | 2.428 秒 | 2.35 | 88.4 秒 | 5,451 MiB | 23,171 MiB | 29.09 dB | 0.9439 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | Q6_K | Q5_K_M | full-layer | 25.47 秒 | 2.419 秒 | 2.36 | 85.4 秒 | 5,351 MiB | 22,009 MiB | 28.87 dB | 0.946 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | Q4_K_M | BF16（safetensors） | full-layer | 26.6 秒 | 2.448 秒 | 2.26 | 122.5 秒 | 6,469 MiB | 31,997 MiB | 26.2 dB | 0.9291 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ①・③ | Q5_K_M | Q5_K_M | full-layer | 25.55 秒 | 2.458 秒 | 2.35 | 109.4 秒 | 5,437 MiB | 20,635 MiB | 28.18 dB | 0.9345 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ4_XS | BF16（safetensors） | full-layer | 26.46 秒 | 2.409 秒 | 2.27 | 109.4 秒 | 6,307 MiB | 30,777 MiB | 24.94 dB | 0.9167 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | Q4_K_M | Q5_K_M | full-layer | 25.51 秒 | 2.449 秒 | 2.35 | 105.4 秒 | 5,413 MiB | 22,663 MiB | 25.68 dB | 0.927 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ4_XS | full-layer | 25.38 秒 | 2.428 秒 | 2.36 | 85.3 秒 | 5,543 MiB | 21,189 MiB | 25.01 dB | 0.9143 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ3_S | full-layer | 25.29 秒 | 2.428 秒 | 2.37 | 86.2 秒 | 5,503 MiB | 18,144 MiB | 24.92 dB | 0.9221 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | Q4_K_M | full-layer | 25.44 秒 | 2.428 秒 | 2.36 | 97.3 秒 | 5,415 MiB | 18,084 MiB | 24.82 dB | 0.9089 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ4_XS | Q5_K_M | full-layer | 25.42 秒 | 2.416 秒 | 2.36 | 94.3 秒 | 5,111 MiB | 21,431 MiB | 24.44 dB | 0.913 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ3_XXS | full-layer | 25.23 秒 | 2.425 秒 | 2.38 | 84.1 秒 | 5,409 MiB | 19,435 MiB | 23.38 dB | 0.9005 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | Q4_K_M | Q4_K_M | full-layer | 25.43 秒 | 2.449 秒 | 2.36 | 82.3 秒 | 5,377 MiB | 16,024 MiB | 23.33 dB | 0.8988 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ3_S | BF16（safetensors） | full-layer | 27.05 秒 | 2.401 秒 | 2.22 | 112.9 秒 | 6,285 MiB | 28,766 MiB | 22.13 dB | 0.8603 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ4_XS | IQ4_XS | full-layer | 25.28 秒 | 2.417 秒 | 2.37 | 76.2 秒 | 5,315 MiB | 19,227 MiB | 22.47 dB | 0.8857 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ2_XS | full-layer | 25.19 秒 | 2.429 秒 | 2.38 | 73.1 秒 | 5,379 MiB | 18,029 MiB | 22.14 dB | 0.867 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ2_S | full-layer | 25.18 秒 | 2.426 秒 | 2.38 | 80.1 秒 | 5,389 MiB | 15,840 MiB | 21.9 dB | 0.8737 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ3_S | Q5_K_M | full-layer | 25.97 秒 | 2.408 秒 | 2.31 | 94.8 秒 | 5,089 MiB | 19,453 MiB | 21.93 dB | 0.8594 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ3_XXS | BF16（safetensors） | full-layer | 26.5 秒 | 2.411 秒 | 2.26 | 105.4 秒 | 6,275 MiB | 28,317 MiB | 20.91 dB | 0.8399 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ3_S | IQ3_S | full-layer | 25.75 秒 | 2.409 秒 | 2.33 | 75.7 秒 | 5,281 MiB | 14,395 MiB | 21.57 dB | 0.8622 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ3_XXS | Q5_K_M | full-layer | 25.42 秒 | 2.417 秒 | 2.36 | 93.3 秒 | 5,079 MiB | 19,088 MiB | 20.92 dB | 0.841 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ3_XXS | IQ3_XXS | full-layer | 25.16 秒 | 2.419 秒 | 2.38 | 76.1 秒 | 5,117 MiB | 15,339 MiB | 19.88 dB | 0.8291 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ2_S | BF16（safetensors） | full-layer | 26.62 秒 | 2.426 秒 | 2.25 | 108.5 秒 | 6,263 MiB | 28,594 MiB | 18.49 dB | 0.7651 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ2_XS | BF16（safetensors） | full-layer | 26.54 秒 | 2.416 秒 | 2.26 | 105.4 秒 | 6,253 MiB | 26,210 MiB | 18.38 dB | 0.7666 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ2_S | Q5_K_M | full-layer | 25.52 秒 | 2.428 秒 | 2.35 | 93.4 秒 | 5,201 MiB | 28,753 MiB | 18.41 dB | 0.7653 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ2_XS | Q5_K_M | full-layer | 25.46 秒 | 2.416 秒 | 2.36 | 89.3 秒 | 5,057 MiB | 16,924 MiB | 18.31 dB | 0.7651 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ2_XS | IQ2_XS | full-layer | 25.13 秒 | 2.419 秒 | 2.39 | 69.0 秒 | 5,047 MiB | 11,828 MiB | 16.85 dB | 0.7481 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ2_S | IQ2_S | full-layer | 25.19 秒 | 2.428 秒 | 2.38 | 73.1 秒 | 5,073 MiB | 13,022 MiB | 18.19 dB | 0.7598 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ①・accuracy ②・③ | BF16 | BF16（safetensors） | full-layer | 9.71 秒 | 0.781 秒 | 6.18 | 53.7 秒 | 7,245 MiB | 37,630 MiB | 基準 | 基準 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q8_0 | BF16（safetensors） | full-layer | 10.47 秒 | 0.929 秒 | 5.73 | 46.4 秒 | 6,553 MiB | 32,043 MiB | 39.13 dB | 0.9816 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q6_K | BF16（safetensors） | full-layer | 10.44 秒 | 0.925 秒 | 5.75 | 48.9 秒 | 6,503 MiB | 31,004 MiB | 32.08 dB | 0.9593 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | Q8_0 | full-layer | 9.78 秒 | 0.81 秒 | 6.13 | 55.5 秒 | 6,325 MiB | 30,429 MiB | 37.93 dB | 0.9897 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ①・balance ②・③ | Q8_0 | Q8_0 | full-layer | 10.19 秒 | 0.93 秒 | 5.89 | 49.1 秒 | 5,853 MiB | 25,308 MiB | 37.26 dB | 0.9855 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | Q6_K | Q8_0 | full-layer | 10.12 秒 | 0.925 秒 | 5.93 | 48.1 秒 | 5,581 MiB | 24,268 MiB | 32.09 dB | 0.9578 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | Q6_K | full-layer | 9.65 秒 | 0.814 秒 | 6.22 | 50.1 秒 | 6,093 MiB | 29,569 MiB | 33.35 dB | 0.9737 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | Q6_K | full-layer | 10.13 秒 | 0.936 秒 | 5.92 | 46.0 秒 | 5,621 MiB | 24,391 MiB | 32.6 dB | 0.9673 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | Q6_K | Q6_K | full-layer | 10.07 秒 | 0.929 秒 | 5.96 | 46.5 秒 | 5,521 MiB | 24,424 MiB | 30.51 dB | 0.9503 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | Q5_K_M | full-layer | 9.63 秒 | 0.813 秒 | 6.23 | 51.6 秒 | 6,051 MiB | 27,928 MiB | 30.92 dB | 0.9486 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q5_K_M | BF16（safetensors） | full-layer | 10.39 秒 | 0.932 秒 | 5.77 | 46.4 秒 | 6,537 MiB | 29,653 MiB | 31.06 dB | 0.9632 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | Q5_K_M | full-layer | 10.1 秒 | 0.936 秒 | 5.94 | 44.0 秒 | 5,579 MiB | 22,599 MiB | 30.81 dB | 0.9494 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | Q5_K_M | Q8_0 | full-layer | 10.07 秒 | 0.931 秒 | 5.96 | 49.0 秒 | 5,615 MiB | 20,988 MiB | 30.69 dB | 0.9607 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q4_K_M | BF16（safetensors） | full-layer | 10.35 秒 | 0.926 秒 | 5.8 | 51.5 秒 | 6,485 MiB | 31,285 MiB | 25.93 dB | 0.9235 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | Q4_K_M | Q8_0 | full-layer | 10.05 秒 | 0.929 秒 | 5.97 | 47.0 秒 | 5,605 MiB | 24,854 MiB | 25.79 dB | 0.9189 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | Q5_K_M | Q5_K_M | full-layer | 10.03 秒 | 0.937 秒 | 5.98 | 44.9 秒 | 5,497 MiB | 18,569 MiB | 29.46 dB | 0.9422 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ4_XS | BF16（safetensors） | full-layer | 10.36 秒 | 0.915 秒 | 5.79 | 44.3 秒 | 6,435 MiB | 30,215 MiB | 25.58 dB | 0.9215 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ4_XS | full-layer | 9.6 秒 | 0.817 秒 | 6.25 | 49.5 秒 | 5,855 MiB | 26,158 MiB | 24.48 dB | 0.9173 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ4_XS | full-layer | 10.02 秒 | 0.934 秒 | 5.99 | 45.9 秒 | 5,453 MiB | 20,911 MiB | 24.42 dB | 0.9167 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ4_XS | Q8_0 | full-layer | 10.05 秒 | 0.917 秒 | 5.97 | 45.0 秒 | 5,513 MiB | 23,669 MiB | 25.74 dB | 0.9235 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ3_S | full-layer | 9.56 秒 | 0.817 秒 | 6.27 | 52.9 秒 | 5,815 MiB | 25,793 MiB | 25.29 dB | 0.9296 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ3_S | full-layer | 9.94 秒 | 0.929 秒 | 6.04 | 50.4 秒 | 5,413 MiB | 19,508 MiB | 25.06 dB | 0.929 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | Q4_K_M | full-layer | 9.62 秒 | 0.817 秒 | 6.23 | 49.5 秒 | 6,015 MiB | 26,159 MiB | 24.23 dB | 0.9082 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | Q4_K_M | full-layer | 10.06 秒 | 0.936 秒 | 5.96 | 42.0 秒 | 5,543 MiB | 21,038 MiB | 24.24 dB | 0.9101 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ3_XXS | full-layer | 9.55 秒 | 0.818 秒 | 6.28 | 53.4 秒 | 5,721 MiB | 24,471 MiB | 23.74 dB | 0.9234 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ3_XXS | full-layer | 9.93 秒 | 0.931 秒 | 6.04 | 48.9 秒 | 5,319 MiB | 19,202 MiB | 23.45 dB | 0.9208 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | Q4_K_M | Q4_K_M | full-layer | 9.98 秒 | 0.937 秒 | 6.01 | 42.8 秒 | 5,437 MiB | 20,309 MiB | 22.55 dB | 0.8862 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ3_S | BF16（safetensors） | full-layer | 10.46 秒 | 0.898 秒 | 5.73 | 45.4 秒 | 6,413 MiB | 28,360 MiB | 22.32 dB | 0.8679 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ4_XS | IQ4_XS | full-layer | 9.9 秒 | 0.921 秒 | 6.06 | 42.3 秒 | 5,225 MiB | 19,406 MiB | 21.9 dB | 0.8772 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ3_S | Q8_0 | full-layer | 10.18 秒 | 0.901 秒 | 5.89 | 44.1 秒 | 5,491 MiB | 21,746 MiB | 22.39 dB | 0.8683 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ2_XS | full-layer | 9.64 秒 | 0.831 秒 | 6.22 | 44.9 秒 | 5,689 MiB | 22,611 MiB | 21.33 dB | 0.8622 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ2_XS | full-layer | 10.02 秒 | 0.94 秒 | 5.99 | 39.8 秒 | 5,287 MiB | 17,663 MiB | 21.29 dB | 0.8604 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ2_S | full-layer | 9.53 秒 | 0.818 秒 | 6.29 | 48.9 秒 | 5,701 MiB | 22,146 MiB | 21.23 dB | 0.8672 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ2_S | full-layer | 9.96 秒 | 0.936 秒 | 6.03 | 45.8 秒 | 5,299 MiB | 16,876 MiB | 21.36 dB | 0.8687 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ3_XXS | BF16（safetensors） | te-layer | 10.37 秒 | 0.927 秒 | 5.79 | 41.8 秒 | 9,095 MiB | 23,855 MiB | 21.67 dB | 0.8606 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ3_XXS | Q8_0 | te-layer | 10.06 秒 | 0.927 秒 | 5.96 | 40.9 秒 | 8,175 MiB | 15,361 MiB | 21.5 dB | 0.855 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ3_S | IQ3_S | full-layer | 9.99 秒 | 0.903 秒 | 6.01 | 44.4 秒 | 5,409 MiB | 15,598 MiB | 21.68 dB | 0.868 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ3_XXS | IQ3_XXS | te-layer | 9.94 秒 | 0.939 秒 | 6.04 | 42.2 秒 | 7,641 MiB | 11,050 MiB | 20.32 dB | 0.85 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ2_S | BF16（safetensors） | te-layer | 10.36 秒 | 0.925 秒 | 5.79 | 40.7 秒 | 8,583 MiB | 24,133 MiB | 18.78 dB | 0.7741 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ2_XS | BF16（safetensors） | te-layer | 10.37 秒 | 0.926 秒 | 5.79 | 40.7 秒 | 8,333 MiB | 23,794 MiB | 18.1 dB | 0.7563 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ2_S | Q8_0 | te-layer | 10.09 秒 | 0.929 秒 | 5.95 | 39.9 秒 | 7,663 MiB | 17,387 MiB | 18.75 dB | 0.7741 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ2_XS | Q8_0 | te-layer | 10.08 秒 | 0.929 秒 | 5.95 | 41.0 秒 | 7,413 MiB | 15,243 MiB | 18.08 dB | 0.7565 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ2_XS | IQ2_XS | te-layer | 9.87 秒 | 0.934 秒 | 6.08 | 36.2 秒 | 6,807 MiB | 8,832 MiB | 16.56 dB | 0.7193 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ2_S | IQ2_S | te-layer | 9.86 秒 | 0.935 秒 | 6.08 | 42.1 秒 | 7,115 MiB | 8,876 MiB | 17.66 dB | 0.7563 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・accuracy ②・balance ①・balance ②・③ | BF16 | BF16（safetensors） | none | 6.04 秒 | 0.566 秒 | 9.93 | 32.0 秒 | 33,070 MiB | 1,910 MiB | 基準 | 基準 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q8_0 | BF16（safetensors） | none | 6.3 秒 | 0.594 秒 | 9.52 | 36.3 秒 | 27,830 MiB | 1,878 MiB | 41.0 dB | 0.9928 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q6_K | BF16（safetensors） | none | 6.55 秒 | 0.623 秒 | 9.16 | 29.6 秒 | 25,918 MiB | 1,868 MiB | 35.04 dB | 0.9812 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q8_0 | none | 6.1 秒 | 0.568 秒 | 9.83 | 45.2 秒 | 26,518 MiB | 3,516 MiB | 38.65 dB | 0.9852 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q8_0 | Q8_0 | none | 6.34 秒 | 0.594 秒 | 9.47 | 40.4 秒 | 21,278 MiB | 3,521 MiB | 38.92 dB | 0.9898 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q6_K | none | 6.09 秒 | 0.567 秒 | 9.85 | 39.2 秒 | 24,664 MiB | 3,517 MiB | 34.52 dB | 0.9761 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q6_K | Q6_K | none | 6.58 秒 | 0.622 秒 | 9.12 | 36.7 秒 | 17,510 MiB | 3,522 MiB | 33.96 dB | 0.9754 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q5_K_M | none | 6.08 秒 | 0.568 秒 | 9.87 | 40.1 秒 | 23,958 MiB | 2,801 MiB | 33.53 dB | 0.9614 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q5_K_M | BF16（safetensors） | none | 6.59 秒 | 0.627 秒 | 9.1 | 36.6 秒 | 25,308 MiB | 1,919 MiB | 29.45 dB | 0.9555 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q4_K_M | BF16（safetensors） | none | 6.58 秒 | 0.624 秒 | 9.11 | 32.6 秒 | 24,650 MiB | 1,944 MiB | 26.33 dB | 0.9256 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q5_K_M | Q5_K_M | none | 6.62 秒 | 0.628 秒 | 9.06 | 39.7 秒 | 16,196 MiB | 2,937 MiB | 28.5 dB | 0.944 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ4_XS | BF16（safetensors） | none | 6.4 秒 | 0.608 秒 | 9.37 | 29.4 秒 | 23,716 MiB | 1,905 MiB | 27.04 dB | 0.9375 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ4_XS | none | 6.08 秒 | 0.568 秒 | 9.88 | 36.1 秒 | 22,614 MiB | 3,453 MiB | 25.99 dB | 0.9372 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_S | none | 6.08 秒 | 0.568 秒 | 9.87 | 40.1 秒 | 21,984 MiB | 1,916 MiB | 25.9 dB | 0.9338 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q4_K_M | none | 6.08 秒 | 0.568 秒 | 9.88 | 37.1 秒 | 23,258 MiB | 3,580 MiB | 24.36 dB | 0.918 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 6.08 秒 | 0.568 秒 | 9.87 | 41.1 秒 | 21,600 MiB | 1,916 MiB | 22.58 dB | 0.9076 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q4_K_M | Q4_K_M | none | 6.59 秒 | 0.625 秒 | 9.1 | 37.6 秒 | 14,838 MiB | 3,533 MiB | 23.07 dB | 0.8982 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ3_S | BF16（safetensors） | none | 6.59 秒 | 0.629 秒 | 9.1 | 28.6 秒 | 23,080 MiB | 1,883 MiB | 22.55 dB | 0.8752 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ4_XS | IQ4_XS | none | 6.42 秒 | 0.609 秒 | 9.35 | 34.5 秒 | 13,402 MiB | 2,625 MiB | 22.99 dB | 0.893 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_XS | none | 6.09 秒 | 0.568 秒 | 9.85 | 34.1 秒 | 20,892 MiB | 3,494 MiB | 20.85 dB | 0.8614 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_S | none | 6.08 秒 | 0.568 秒 | 9.86 | 40.1 秒 | 20,996 MiB | 1,909 MiB | 21.53 dB | 0.856 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ3_XXS | BF16（safetensors） | none | 6.53 秒 | 0.622 秒 | 9.19 | 30.5 秒 | 22,762 MiB | 2,027 MiB | 20.37 dB | 0.8416 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ3_S | IQ3_S | none | 6.6 秒 | 0.628 秒 | 9.09 | 40.6 秒 | 12,164 MiB | 1,920 MiB | 20.7 dB | 0.854 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ3_XXS | IQ3_XXS | none | 6.54 秒 | 0.621 秒 | 9.17 | 38.6 秒 | 11,434 MiB | 1,967 MiB | 18.97 dB | 0.8202 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ2_S | BF16（safetensors） | none | 6.46 秒 | 0.614 秒 | 9.3 | 26.5 秒 | 22,166 MiB | 1,932 MiB | 18.54 dB | 0.7637 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ2_XS | BF16（safetensors） | none | 6.48 秒 | 0.617 秒 | 9.26 | 26.5 秒 | 21,632 MiB | 1,920 MiB | 17.56 dB | 0.7481 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ2_XS | IQ2_XS | none | 6.5 秒 | 0.616 秒 | 9.23 | 31.5 秒 | 9,646 MiB | 3,494 MiB | 16.09 dB | 0.7191 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ2_S | IQ2_S | none | 6.47 秒 | 0.614 秒 | 9.27 | 37.5 秒 | 10,234 MiB | 1,985 MiB | 17.97 dB | 0.7571 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・accuracy ②・balance ①・balance ②・③ | BF16 | BF16（safetensors） | none | 2.72 秒 | 0.25 秒 | 22.06 | 40.3 秒 | 33,995 MiB | 2,145 MiB | 基準 | 基準 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q8_0 | BF16（safetensors） | none | 2.93 秒 | 0.271 秒 | 20.49 | 26.0 秒 | 28,083 MiB | 2,105 MiB | 37.31 dB | 0.981 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q6_K | BF16（safetensors） | none | 3.04 秒 | 0.283 秒 | 19.71 | 25.1 秒 | 26,757 MiB | 2,090 MiB | 32.71 dB | 0.9642 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q8_0 | none | 2.75 秒 | 0.25 秒 | 21.8 | 54.9 秒 | 27,431 MiB | 2,145 MiB | 37.45 dB | 0.9831 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q8_0 | Q8_0 | none | 2.94 秒 | 0.271 秒 | 20.38 | 30.1 秒 | 21,537 MiB | 3,577 MiB | 34.69 dB | 0.9772 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q6_K | none | 2.79 秒 | 0.253 秒 | 21.49 | 34.0 秒 | 25,587 MiB | 2,143 MiB | 31.88 dB | 0.9715 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q6_K | Q6_K | none | 3.06 秒 | 0.282 秒 | 19.61 | 30.2 秒 | 18,349 MiB | 3,066 MiB | 30.43 dB | 0.9563 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q5_K_M | none | 2.79 秒 | 0.254 秒 | 21.52 | 32.9 秒 | 24,883 MiB | 2,102 MiB | 31.49 dB | 0.9548 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q5_K_M | BF16（safetensors） | none | 3.01 秒 | 0.281 秒 | 19.92 | 32.1 秒 | 26,425 MiB | 2,183 MiB | 29.45 dB | 0.9499 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q4_K_M | BF16（safetensors） | none | 3.01 秒 | 0.279 秒 | 19.95 | 29.1 秒 | 25,537 MiB | 2,129 MiB | 24.66 dB | 0.9016 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q5_K_M | Q5_K_M | none | 3.03 秒 | 0.28 秒 | 19.82 | 34.2 秒 | 16,971 MiB | 2,140 MiB | 27.2 dB | 0.9307 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ4_XS | BF16（safetensors） | none | 2.86 秒 | 0.268 秒 | 21.01 | 24.0 秒 | 24,929 MiB | 2,134 MiB | 25.81 dB | 0.9251 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ4_XS | none | 2.78 秒 | 0.254 秒 | 21.61 | 32.9 秒 | 23,517 MiB | 3,514 MiB | 25.15 dB | 0.9297 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_S | none | 2.78 秒 | 0.254 秒 | 21.6 | 35.9 秒 | 22,953 MiB | 2,145 MiB | 25.01 dB | 0.9196 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q4_K_M | none | 2.79 秒 | 0.254 秒 | 21.51 | 32.9 秒 | 24,173 MiB | 2,209 MiB | 23.93 dB | 0.9055 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 2.78 秒 | 0.253 秒 | 21.6 | 36.9 秒 | 22,503 MiB | 2,138 MiB | 22.39 dB | 0.9041 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q4_K_M | Q4_K_M | none | 3.02 秒 | 0.278 秒 | 19.87 | 33.2 秒 | 15,613 MiB | 2,212 MiB | 21.15 dB | 0.8521 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ3_S | BF16（safetensors） | none | 3.04 秒 | 0.286 秒 | 19.75 | 27.1 秒 | 24,223 MiB | 2,120 MiB | 22.27 dB | 0.876 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ4_XS | IQ4_XS | none | 2.94 秒 | 0.273 秒 | 20.39 | 32.1 秒 | 14,213 MiB | 3,587 MiB | 23.64 dB | 0.9043 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_XS | none | 2.78 秒 | 0.254 秒 | 21.57 | 31.9 秒 | 21,795 MiB | 2,141 MiB | 20.97 dB | 0.8518 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_S | none | 2.78 秒 | 0.254 秒 | 21.57 | 36.9 秒 | 21,899 MiB | 2,129 MiB | 21.4 dB | 0.8766 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ3_XXS | BF16（safetensors） | none | 2.96 秒 | 0.278 秒 | 20.3 | 24.1 秒 | 24,345 MiB | 2,107 MiB | 20.04 dB | 0.8316 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ3_S | IQ3_S | none | 3.03 秒 | 0.284 秒 | 19.81 | 34.2 秒 | 13,651 MiB | 3,003 MiB | 20.86 dB | 0.8621 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ3_XXS | IQ3_XXS | none | 3.0 秒 | 0.279 秒 | 19.97 | 36.1 秒 | 12,477 MiB | 2,152 MiB | 19.2 dB | 0.8292 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ2_S | BF16（safetensors） | none | 2.96 秒 | 0.277 秒 | 20.28 | 24.1 秒 | 23,749 MiB | 2,087 MiB | 18.15 dB | 0.7648 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ2_XS | BF16（safetensors） | none | 2.99 秒 | 0.28 秒 | 20.09 | 23.1 秒 | 22,935 MiB | 2,098 MiB | 18.28 dB | 0.7502 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ2_XS | IQ2_XS | none | 2.98 秒 | 0.276 秒 | 20.13 | 31.1 秒 | 10,741 MiB | 2,142 MiB | 16.72 dB | 0.7361 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ2_S | IQ2_S | none | 2.97 秒 | 0.275 秒 | 20.19 | 35.1 秒 | 11,277 MiB | 2,147 MiB | 17.78 dB | 0.7582 | 0/8 |

## 参考画像 1 枚（8 ステップ・CFG 1）

集合: ① は TE を基準の組に固定して DiT を替えたもの、② は DiT を固定して TE を替えたもの（モードごと）、③ は DiT と TE が同じ量子化の組。PSNR・SSIM は、端末ごとに推定の画質が最も高い組（「基準」。BF16 × BF16 が測れればそれ）と比べた値で、端末をまたいでは比べない。

| 端末 | 集合 | DiT | TE | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ①・accuracy ② | Q8_0 | BF16（safetensors） | full-layer | 33.05 秒 | 3.072 秒 | 1.82 | — | 8,277 MiB | 32,638 MiB | 基準 | 基準 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | Q6_K | BF16（safetensors） | full-layer | 33.08 秒 | 3.08 秒 | 1.81 | — | 8,227 MiB | 31,629 MiB | 45.35 dB | 0.9968 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・③ | Q8_0 | Q8_0 | full-layer | 38.78 秒 | 3.09 秒 | 1.55 | — | 7,207 MiB | 25,512 MiB | 51.09 dB | 0.9984 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ② | Q8_0 | Q6_K | full-layer | 39.92 秒 | 3.09 秒 | 1.5 | — | 6,975 MiB | 25,593 MiB | 48.05 dB | 0.998 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | Q6_K | Q6_K | full-layer | 39.9 秒 | 3.08 秒 | 1.5 | — | 6,875 MiB | 24,590 MiB | 44.93 dB | 0.9968 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | Q5_K_M | BF16（safetensors） | full-layer | 33.17 秒 | 3.12 秒 | 1.81 | — | 8,395 MiB | 30,163 MiB | 41.71 dB | 0.9954 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ①・balance ② | Q8_0 | Q5_K_M | full-layer | 39.69 秒 | 3.09 秒 | 1.51 | — | 6,933 MiB | 23,350 MiB | 44.07 dB | 0.9972 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | Q6_K | Q5_K_M | full-layer | 39.63 秒 | 3.08 秒 | 1.51 | — | 6,833 MiB | 22,187 MiB | 42.26 dB | 0.9963 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | Q4_K_M | BF16（safetensors） | full-layer | 33.14 秒 | 3.11 秒 | 1.81 | — | 8,385 MiB | 32,175 MiB | 37.35 dB | 0.9921 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ①・③ | Q5_K_M | Q5_K_M | full-layer | 39.72 秒 | 3.12 秒 | 1.51 | — | 6,985 MiB | 20,813 MiB | 40.48 dB | 0.9954 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ4_XS | BF16（safetensors） | full-layer | 33.14 秒 | 3.085 秒 | 1.81 | — | 8,159 MiB | 30,956 MiB | 36.47 dB | 0.9895 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | Q4_K_M | Q5_K_M | full-layer | 39.67 秒 | 3.11 秒 | 1.51 | — | 6,961 MiB | 22,845 MiB | 36.92 dB | 0.9922 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ4_XS | full-layer | 33.06 秒 | 3.09 秒 | 1.81 | — | 6,897 MiB | 21,372 MiB | 42.59 dB | 0.9966 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ3_S | full-layer | 33.09 秒 | 3.09 秒 | 1.81 | — | 6,857 MiB | 18,323 MiB | 42.81 dB | 0.9968 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | Q4_K_M | full-layer | 38.27 秒 | 3.09 秒 | 1.57 | — | 6,897 MiB | 18,263 MiB | 38.16 dB | 0.994 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ4_XS | Q5_K_M | full-layer | 39.7 秒 | 3.09 秒 | 1.51 | — | 6,727 MiB | 21,610 MiB | 36.45 dB | 0.9891 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ3_XXS | full-layer | 33.01 秒 | 3.09 秒 | 1.82 | — | 6,633 MiB | 19,613 MiB | 39.2 dB | 0.995 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | Q4_K_M | Q4_K_M | full-layer | 38.35 秒 | 3.118 秒 | 1.56 | — | 6,925 MiB | 16,202 MiB | 35.87 dB | 0.9903 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ3_S | BF16（safetensors） | full-layer | 33.58 秒 | 3.05 秒 | 1.79 | — | 8,331 MiB | 28,945 MiB | 30.56 dB | 0.9668 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ4_XS | IQ4_XS | full-layer | 32.96 秒 | 3.078 秒 | 1.82 | — | 6,669 MiB | 19,405 MiB | 36.53 dB | 0.9896 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ2_XS | full-layer | 33.09 秒 | 3.09 秒 | 1.81 | — | 6,823 MiB | 18,208 MiB | 30.15 dB | 0.9674 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ2_S | full-layer | 33.01 秒 | 3.09 秒 | 1.82 | — | 6,613 MiB | 16,019 MiB | 28.97 dB | 0.9726 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ3_S | Q5_K_M | full-layer | 40.16 秒 | 3.05 秒 | 1.49 | — | 6,899 MiB | 19,632 MiB | 29.97 dB | 0.9654 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ3_XXS | BF16（safetensors） | full-layer | 33.03 秒 | 3.07 秒 | 1.82 | — | 8,127 MiB | 28,495 MiB | 29.71 dB | 0.9742 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ3_S | IQ3_S | full-layer | 33.53 秒 | 3.05 秒 | 1.79 | — | 6,701 MiB | 14,574 MiB | 30.95 dB | 0.9672 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ3_XXS | Q5_K_M | full-layer | 39.59 秒 | 3.075 秒 | 1.52 | — | 6,695 MiB | 19,267 MiB | 29.55 dB | 0.9733 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ3_XXS | IQ3_XXS | full-layer | 33.06 秒 | 3.087 秒 | 1.82 | — | 6,341 MiB | 15,517 MiB | 30.21 dB | 0.974 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ2_S | BF16（safetensors） | full-layer | 33.14 秒 | 3.09 秒 | 1.81 | — | 8,115 MiB | 28,772 MiB | 24.31 dB | 0.9286 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ2_XS | BF16（safetensors） | full-layer | 33.09 秒 | 3.08 秒 | 1.81 | — | 8,105 MiB | 26,389 MiB | 22.99 dB | 0.9066 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ2_S | Q5_K_M | full-layer | 39.81 秒 | 3.1 秒 | 1.51 | — | 6,683 MiB | 19,478 MiB | 24.04 dB | 0.9271 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ2_XS | Q5_K_M | full-layer | 39.63 秒 | 3.08 秒 | 1.51 | — | 6,673 MiB | 17,103 MiB | 22.26 dB | 0.9005 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ2_XS | IQ2_XS | full-layer | 33.04 秒 | 3.08 秒 | 1.82 | — | 6,331 MiB | 12,011 MiB | 22.51 dB | 0.8894 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ2_S | IQ2_S | full-layer | 33.11 秒 | 3.1 秒 | 1.81 | — | 6,297 MiB | 13,201 MiB | 22.62 dB | 0.9101 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ①・accuracy ②・③ | BF16 | BF16（safetensors） | full-layer | 12.47 秒 | 1.048 秒 | 4.81 | — | 8,603 MiB | 37,890 MiB | 基準 | 基準 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q8_0 | BF16（safetensors） | full-layer | 13.64 秒 | 1.25 秒 | 4.4 | — | 8,405 MiB | 32,234 MiB | 51.11 dB | 0.9977 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q6_K | BF16（safetensors） | full-layer | 13.61 秒 | 1.25 秒 | 4.41 | — | 8,355 MiB | 31,176 MiB | 45.35 dB | 0.995 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | Q8_0 | full-layer | 15.03 秒 | 1.105 秒 | 3.99 | — | 7,683 MiB | 30,603 MiB | 49.64 dB | 0.9976 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ①・balance ②・③ | Q8_0 | Q8_0 | full-layer | 15.57 秒 | 1.25 秒 | 3.85 | — | 7,335 MiB | 25,482 MiB | 48.82 dB | 0.9972 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | Q6_K | Q8_0 | full-layer | 15.51 秒 | 1.245 秒 | 3.87 | — | 7,259 MiB | 24,442 MiB | 44.42 dB | 0.9946 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | Q6_K | full-layer | 15.8 秒 | 1.12 秒 | 3.8 | — | 7,451 MiB | 29,744 MiB | 45.28 dB | 0.9955 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | Q6_K | full-layer | 16.23 秒 | 1.245 秒 | 3.7 | — | 7,103 MiB | 24,565 MiB | 47.0 dB | 0.9961 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | Q6_K | Q6_K | full-layer | 16.24 秒 | 1.25 秒 | 3.69 | — | 7,003 MiB | 24,597 MiB | 43.03 dB | 0.9937 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | Q5_K_M | full-layer | 15.62 秒 | 1.12 秒 | 3.84 | — | 7,409 MiB | 28,102 MiB | 45.47 dB | 0.996 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q5_K_M | BF16（safetensors） | full-layer | 13.54 秒 | 1.25 秒 | 4.43 | — | 8,455 MiB | 29,910 MiB | 42.28 dB | 0.9933 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | Q5_K_M | full-layer | 16.08 秒 | 1.25 秒 | 3.73 | — | 7,061 MiB | 22,773 MiB | 45.91 dB | 0.9959 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | Q5_K_M | Q8_0 | full-layer | 15.47 秒 | 1.25 秒 | 3.88 | — | 7,359 MiB | 21,161 MiB | 41.91 dB | 0.9927 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q4_K_M | BF16（safetensors） | full-layer | 13.5 秒 | 1.25 秒 | 4.44 | — | 8,273 MiB | 31,487 MiB | 38.52 dB | 0.9899 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | Q4_K_M | Q8_0 | full-layer | 15.42 秒 | 1.25 秒 | 3.89 | — | 7,351 MiB | 25,038 MiB | 38.09 dB | 0.9898 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | Q5_K_M | Q5_K_M | full-layer | 15.98 秒 | 1.25 秒 | 3.75 | — | 7,045 MiB | 18,746 MiB | 40.97 dB | 0.9922 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ4_XS | BF16（safetensors） | full-layer | 13.52 秒 | 1.24 秒 | 4.44 | — | 8,287 MiB | 30,421 MiB | 37.96 dB | 0.9882 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ4_XS | full-layer | 13.2 秒 | 1.115 秒 | 4.55 | — | 7,343 MiB | 26,344 MiB | 43.73 dB | 0.9952 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ4_XS | full-layer | 13.62 秒 | 1.242 秒 | 4.41 | — | 6,935 MiB | 21,096 MiB | 43.08 dB | 0.9948 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ4_XS | Q8_0 | full-layer | 15.43 秒 | 1.24 秒 | 3.89 | — | 7,191 MiB | 23,854 MiB | 37.84 dB | 0.988 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ3_S | full-layer | 13.26 秒 | 1.12 秒 | 4.52 | — | 7,303 MiB | 24,717 MiB | 40.53 dB | 0.9923 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ3_S | full-layer | 13.68 秒 | 1.25 秒 | 4.39 | — | 6,895 MiB | 19,681 MiB | 40.49 dB | 0.992 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | Q4_K_M | full-layer | 15.16 秒 | 1.12 秒 | 3.96 | — | 7,373 MiB | 26,349 MiB | 40.68 dB | 0.9929 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | Q4_K_M | full-layer | 15.61 秒 | 1.25 秒 | 3.84 | — | 7,025 MiB | 21,223 MiB | 40.39 dB | 0.9926 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ3_XXS | full-layer | 13.18 秒 | 1.118 秒 | 4.55 | — | 7,209 MiB | 24,646 MiB | 40.44 dB | 0.9918 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ3_XXS | full-layer | 13.62 秒 | 1.25 秒 | 4.41 | — | 6,801 MiB | 19,376 MiB | 40.91 dB | 0.9917 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | Q4_K_M | Q4_K_M | full-layer | 15.46 秒 | 1.25 秒 | 3.88 | — | 6,987 MiB | 20,496 MiB | 37.02 dB | 0.9881 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ3_S | BF16（safetensors） | full-layer | 13.64 秒 | 1.21 秒 | 4.4 | — | 8,417 MiB | 28,550 MiB | 32.7 dB | 0.9738 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ4_XS | IQ4_XS | full-layer | 13.54 秒 | 1.23 秒 | 4.43 | — | 6,707 MiB | 19,591 MiB | 37.49 dB | 0.9885 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ3_S | Q8_0 | full-layer | 15.56 秒 | 1.22 秒 | 3.86 | — | 7,321 MiB | 21,920 MiB | 32.71 dB | 0.9736 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ2_XS | full-layer | 13.19 秒 | 1.115 秒 | 4.55 | — | 7,595 MiB | 22,785 MiB | 33.86 dB | 0.9765 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ2_XS | full-layer | 13.58 秒 | 1.242 秒 | 4.42 | — | 6,991 MiB | 17,836 MiB | 33.69 dB | 0.9761 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ2_S | full-layer | 13.19 秒 | 1.118 秒 | 4.55 | — | 7,189 MiB | 22,320 MiB | 33.19 dB | 0.9798 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ2_S | full-layer | 13.61 秒 | 1.25 秒 | 4.41 | — | 6,781 MiB | 17,049 MiB | 33.02 dB | 0.9795 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ3_XXS | BF16（safetensors） | te-layer | 13.43 秒 | 1.24 秒 | 4.47 | — | 10,945 MiB | 24,027 MiB | 31.56 dB | 0.9733 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ3_XXS | Q8_0 | te-layer | 15.32 秒 | 1.235 秒 | 3.92 | — | 9,851 MiB | 15,498 MiB | 31.45 dB | 0.9732 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ3_S | IQ3_S | full-layer | 13.66 秒 | 1.212 秒 | 4.39 | — | 6,841 MiB | 15,772 MiB | 31.89 dB | 0.9724 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ3_XXS | IQ3_XXS | te-layer | 13.38 秒 | 1.235 秒 | 4.49 | — | 9,193 MiB | 11,224 MiB | 31.67 dB | 0.9723 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ2_S | BF16（safetensors） | te-layer | 13.42 秒 | 1.24 秒 | 4.47 | — | 10,433 MiB | 24,305 MiB | 24.98 dB | 0.9213 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ2_XS | BF16（safetensors） | te-layer | 13.4 秒 | 1.235 秒 | 4.48 | — | 10,059 MiB | 23,984 MiB | 22.12 dB | 0.8899 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ2_S | Q8_0 | te-layer | 15.34 秒 | 1.24 秒 | 3.91 | — | 9,339 MiB | 17,562 MiB | 24.97 dB | 0.9209 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ2_XS | Q8_0 | te-layer | 15.28 秒 | 1.225 秒 | 3.93 | — | 8,965 MiB | 15,418 MiB | 22.07 dB | 0.8893 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ2_XS | IQ2_XS | te-layer | 13.37 秒 | 1.225 秒 | 4.49 | — | 8,375 MiB | 9,007 MiB | 22.19 dB | 0.8865 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ2_S | IQ2_S | te-layer | 13.34 秒 | 1.228 秒 | 4.5 | — | 8,661 MiB | 9,051 MiB | 22.67 dB | 0.9098 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・accuracy ②・balance ①・balance ②・③ | BF16 | BF16（safetensors） | none | 7.97 秒 | 0.731 秒 | 7.53 | — | 34,362 MiB | 2,133 MiB | 基準 | 基準 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q8_0 | BF16（safetensors） | none | 8.21 秒 | 0.76 秒 | 7.31 | — | 28,536 MiB | 2,148 MiB | 50.57 dB | 0.9975 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q6_K | BF16（safetensors） | none | 8.45 秒 | 0.787 秒 | 7.1 | — | 27,012 MiB | 2,146 MiB | 43.66 dB | 0.9944 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q8_0 | none | 9.98 秒 | 0.735 秒 | 6.01 | — | 27,680 MiB | 3,683 MiB | 49.09 dB | 0.9976 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q8_0 | Q8_0 | none | 10.21 秒 | 0.758 秒 | 5.88 | — | 21,984 MiB | 3,687 MiB | 47.63 dB | 0.9969 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q6_K | none | 8.72 秒 | 0.734 秒 | 6.88 | — | 25,956 MiB | 3,684 MiB | 45.5 dB | 0.996 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q6_K | Q6_K | none | 9.21 秒 | 0.787 秒 | 6.52 | — | 18,604 MiB | 3,687 MiB | 42.35 dB | 0.9929 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q5_K_M | none | 8.47 秒 | 0.734 秒 | 7.08 | — | 25,250 MiB | 2,982 MiB | 45.52 dB | 0.9966 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q5_K_M | BF16（safetensors） | none | 8.49 秒 | 0.794 秒 | 7.07 | — | 26,402 MiB | 2,176 MiB | 40.16 dB | 0.9913 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q4_K_M | BF16（safetensors） | none | 8.48 秒 | 0.787 秒 | 7.08 | — | 25,938 MiB | 2,220 MiB | 38.02 dB | 0.988 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q5_K_M | Q5_K_M | none | 9.01 秒 | 0.794 秒 | 6.66 | — | 17,290 MiB | 3,123 MiB | 39.88 dB | 0.9909 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ4_XS | BF16（safetensors） | none | 8.31 秒 | 0.775 秒 | 7.22 | — | 25,014 MiB | 2,186 MiB | 36.29 dB | 0.985 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ4_XS | none | 8.07 秒 | 0.734 秒 | 7.43 | — | 23,906 MiB | 3,640 MiB | 42.95 dB | 0.9944 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_S | none | 8.09 秒 | 0.735 秒 | 7.41 | — | 23,276 MiB | 2,184 MiB | 39.4 dB | 0.992 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q4_K_M | none | 8.41 秒 | 0.734 秒 | 7.14 | — | 24,550 MiB | 3,768 MiB | 39.23 dB | 0.9916 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 8.07 秒 | 0.735 秒 | 7.44 | — | 22,892 MiB | 2,187 MiB | 40.46 dB | 0.9927 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q4_K_M | Q4_K_M | none | 8.93 秒 | 0.789 秒 | 6.72 | — | 16,126 MiB | 3,717 MiB | 34.84 dB | 0.9826 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ3_S | BF16（safetensors） | none | 8.5 秒 | 0.794 秒 | 7.06 | — | 24,758 MiB | 2,146 MiB | 32.2 dB | 0.9716 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ4_XS | IQ4_XS | none | 8.43 秒 | 0.775 秒 | 7.12 | — | 14,762 MiB | 2,805 MiB | 36.36 dB | 0.9854 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_XS | none | 8.07 秒 | 0.735 秒 | 7.44 | — | 22,184 MiB | 3,691 MiB | 32.16 dB | 0.9635 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_S | none | 8.06 秒 | 0.734 秒 | 7.44 | — | 22,288 MiB | 2,176 MiB | 32.37 dB | 0.9707 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ3_XXS | BF16（safetensors） | none | 8.44 秒 | 0.787 秒 | 7.11 | — | 24,440 MiB | 2,275 MiB | 31.84 dB | 0.9739 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ3_S | IQ3_S | none | 8.62 秒 | 0.794 秒 | 6.96 | — | 13,710 MiB | 2,191 MiB | 31.11 dB | 0.9697 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ3_XXS | IQ3_XXS | none | 8.54 秒 | 0.787 秒 | 7.03 | — | 12,980 MiB | 2,193 MiB | 31.6 dB | 0.9723 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ2_S | BF16（safetensors） | none | 8.36 秒 | 0.78 秒 | 7.18 | — | 23,844 MiB | 2,163 MiB | 25.36 dB | 0.9232 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ2_XS | BF16（safetensors） | none | 8.38 秒 | 0.781 秒 | 7.16 | — | 23,310 MiB | 2,165 MiB | 23.27 dB | 0.891 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ2_XS | IQ2_XS | none | 8.49 秒 | 0.781 秒 | 7.07 | — | 11,324 MiB | 3,686 MiB | 23.05 dB | 0.8879 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ2_S | IQ2_S | none | 8.45 秒 | 0.78 秒 | 7.1 | — | 11,780 MiB | 2,233 MiB | 24.27 dB | 0.9132 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・accuracy ②・balance ①・balance ②・③ | BF16 | BF16（safetensors） | none | 3.55 秒 | 0.322 秒 | 16.91 | — | 35,737 MiB | 2,417 MiB | 基準 | 基準 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q8_0 | BF16（safetensors） | none | 3.81 秒 | 0.349 秒 | 15.75 | — | 30,671 MiB | 2,404 MiB | 48.72 dB | 0.9971 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q6_K | BF16（safetensors） | none | 3.91 秒 | 0.36 秒 | 15.36 | — | 28,695 MiB | 2,397 MiB | 45.36 dB | 0.995 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q8_0 | none | 3.96 秒 | 0.329 秒 | 15.13 | — | 29,173 MiB | 2,438 MiB | 51.04 dB | 0.9976 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q8_0 | Q8_0 | none | 4.16 秒 | 0.349 秒 | 14.42 | — | 24,125 MiB | 3,819 MiB | 50.26 dB | 0.9971 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q6_K | none | 4.06 秒 | 0.332 秒 | 14.79 | — | 27,329 MiB | 2,474 MiB | 46.82 dB | 0.9969 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q6_K | Q6_K | none | 4.33 秒 | 0.36 秒 | 13.87 | — | 20,287 MiB | 3,309 MiB | 42.41 dB | 0.9942 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q5_K_M | none | 3.91 秒 | 0.332 秒 | 15.36 | — | 26,625 MiB | 2,433 MiB | 45.97 dB | 0.9966 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q5_K_M | BF16（safetensors） | none | 3.9 秒 | 0.36 秒 | 15.36 | — | 28,295 MiB | 2,494 MiB | 42.83 dB | 0.9936 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q4_K_M | BF16（safetensors） | none | 3.88 秒 | 0.357 秒 | 15.44 | — | 27,667 MiB | 2,473 MiB | 38.23 dB | 0.9606 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q5_K_M | Q5_K_M | none | 4.16 秒 | 0.36 秒 | 14.42 | — | 18,971 MiB | 2,482 MiB | 41.16 dB | 0.9931 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ4_XS | BF16（safetensors） | none | 3.72 秒 | 0.343 秒 | 16.12 | — | 27,027 MiB | 2,444 MiB | 37.65 dB | 0.9871 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ4_XS | none | 3.7 秒 | 0.332 秒 | 16.22 | — | 25,323 MiB | 3,749 MiB | 44.7 dB | 0.9955 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_S | none | 3.72 秒 | 0.332 秒 | 16.14 | — | 24,631 MiB | 2,438 MiB | 39.15 dB | 0.9919 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q4_K_M | none | 3.91 秒 | 0.332 秒 | 15.36 | — | 25,915 MiB | 2,492 MiB | 39.11 dB | 0.9919 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 3.7 秒 | 0.332 秒 | 16.22 | — | 24,181 MiB | 2,469 MiB | 39.66 dB | 0.9919 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q4_K_M | Q4_K_M | none | 4.13 秒 | 0.358 秒 | 14.51 | — | 17,807 MiB | 2,552 MiB | 34.72 dB | 0.9591 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ3_S | BF16（safetensors） | none | 3.92 秒 | 0.364 秒 | 15.33 | — | 26,387 MiB | 2,433 MiB | 31.85 dB | 0.9724 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ4_XS | IQ4_XS | none | 3.88 秒 | 0.351 秒 | 15.48 | — | 16,279 MiB | 3,847 MiB | 37.44 dB | 0.9882 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_XS | none | 3.7 秒 | 0.332 秒 | 16.22 | — | 23,601 MiB | 2,472 MiB | 33.81 dB | 0.956 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_S | none | 3.69 秒 | 0.332 秒 | 16.26 | — | 23,705 MiB | 2,460 MiB | 31.78 dB | 0.9717 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ3_XXS | BF16（safetensors） | none | 3.84 秒 | 0.356 秒 | 15.61 | — | 26,155 MiB | 2,409 MiB | 31.91 dB | 0.971 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ3_S | IQ3_S | none | 3.97 秒 | 0.363 秒 | 15.12 | — | 15,529 MiB | 3,246 MiB | 32.12 dB | 0.9733 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ3_XXS | IQ3_XXS | none | 3.93 秒 | 0.358 秒 | 15.26 | — | 14,865 MiB | 2,460 MiB | 32.27 dB | 0.9711 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ2_S | BF16（safetensors） | none | 3.84 秒 | 0.356 秒 | 15.61 | — | 25,559 MiB | 2,425 MiB | 25.3 dB | 0.925 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ2_XS | BF16（safetensors） | none | 3.87 秒 | 0.358 秒 | 15.52 | — | 24,967 MiB | 2,404 MiB | 23.74 dB | 0.8938 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ2_XS | IQ2_XS | none | 3.91 秒 | 0.354 秒 | 15.35 | — | 12,871 MiB | 2,488 MiB | 23.0 dB | 0.8865 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ2_S | IQ2_S | none | 3.9 秒 | 0.353 秒 | 15.39 | — | 13,665 MiB | 2,470 MiB | 23.82 dB | 0.9145 | 0/4 |

## 過去の記録

`bench/` を作る前に、別の手順で測った記録。条件が違うので、上の表とは直接比べない。

- [量子化×オフロードの比較（参考画像あり・UC 版・50 ステップ、RTX 4090 Laptop、2026-11-05）](../bench/archive/quant-bench-20261105/) — [仕組み](how-it-works.md#参考画像から生成する場合12) に考察
- [UC 版と Turbo 版の比較（Q8_0・te-layer、RTX 4090 Laptop、2026-11-05）](../bench/archive/turbo-compare-20261105/) — [UC 版と Turbo 版の比較](turbo-compare.md) に考察
- [RTX 3060・Q8_0・full-layer の text-to-image（2026-11-09）](../bench/archive/bench-rtx3060-20261109/) — 1 枚 26.2 秒（8 枚）
