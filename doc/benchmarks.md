# 端末ごとの生成速度

<!-- bench/report.py が bench/results/ から生成する。手で書き換えない -->

`bench/run.sh` で測った結果の一覧。端末ごとに、setup.sh の `--mode`（accuracy・balance）の予算で選ぶ DiT × TE の組み合わせを測っている。
測り方・条件・指標の定義は [bench/README.md](../bench/README.md) を参照。新しい端末で測る手順は
[新しい端末でベンチマークを測る](benchmark-guide.md) にある。測ったら `bench/report.py` でこの文書を作り直す。

## 端末

| 端末 | 日付 | GPU | CPU | RAM | ドライバ | 詳細 |
|---|---|---|---|---|---|---|
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | 20261115 | GB10（メモリ共有） | Cortex-X925 + Cortex-A725 | LPDDR5-8533・128 GiB（1 枚、OS から 121.7 GiB） | 580.178.04 | [summary](../bench/results/cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130-20261115/summary.md)・[所見](../bench/results/cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130-20261115/notes.md) |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 20261114 | RTX 3060 12 GiB（2 枚のうち 1 枚を使用） | 11th Gen Intel(R) Core(TM) i5-11400F @ 2.60GHz | DDR4-3200・48 GiB（4 枚、OS から 46.9 GiB） | 620.70.06 | [summary](../bench/results/i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-20261114/summary.md)・[所見](../bench/results/i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-20261114/notes.md) |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | 20261116 | RTX 3060 12 GiB（2 枚のうち 1 枚を使用） | 11th Gen Intel(R) Core(TM) i5-11400F @ 2.60GHz | DDR4-3200・48 GiB（4 枚、OS から 46.9 GiB） | 620.70.06 | [summary](../bench/results/i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock-20261116/summary.md)・[所見](../bench/results/i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock-20261116/notes.md) |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 20261115 | RTX 3050 8 GiB | Intel(R) Core(TM) i7-8700 CPU @ 3.20GHz | DDR4-2666・20 GiB（2 枚、OS から 19.4 GiB） | 620.70.06 | [summary](../bench/results/i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-20261115/summary.md)・[所見](../bench/results/i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-20261115/notes.md) |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | 20261116 | RTX 3050 8 GiB | Intel(R) Core(TM) i7-8700 CPU @ 3.20GHz | DDR4-2666・20 GiB（2 枚、OS から 19.4 GiB） | 620.70.06 | [summary](../bench/results/i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock-20261116/summary.md)・[所見](../bench/results/i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock-20261116/notes.md) |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 20261113 | RTX 4090 Laptop GPU 16 GiB | Intel(R) Core(TM) i9-14900HX | DDR5-4800・64 GiB（2 枚、OS から 62.5 GiB） | 580.95.05 | [summary](../bench/results/i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130-20261113/summary.md)・[所見](../bench/results/i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130-20261113/notes.md) |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | 20261114 | RTX A6000 48 GiB | AMD Ryzen 9 7950X 16-Core Processor | DDR5-5200・64 GiB（2 枚、OS から 61.9 GiB） | 575.51.03 | [summary](../bench/results/ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129-20261114/summary.md)・[所見](../bench/results/ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129-20261114/notes.md) |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | 20261114 | RTX PRO 6000 Blackwell Max-Q 96 GiB（2 枚のうち 1 枚を使用） | AMD Ryzen Threadripper PRO 7975WX 32-Cores | DDR5-5200・512 GiB（4 枚、OS から 503.2 GiB） | 575.51.03 | [summary](../bench/results/ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129-20261114/summary.md)・[所見](../bench/results/ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129-20261114/notes.md) |

## 起動しなかった組

ロード中の RAM は計測のジョブの中の値（上限は各端末の summary にある）。見積もりは `scripts/autoconfig.py` の RAM の見積もり。

| 端末 | DiT | TE | オフロード | 結果 | ロード中の RAM ピーク | 見積もりの RAM |
|---|---|---|---|---|---:|---:|
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | IQ4_XS | IQ4_XS | full-layer | ロードが終わらない（900.5 秒） | 16,701 MiB | 19.0 GiB |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | IQ4_XS | IQ2_XS | full-layer | 起動中に終了（657.5 秒） | 16,384 MiB | 16.9 GiB |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | IQ4_XS | IQ4_XS | full-layer | ロードが終わらない（900.7 秒） | 16,740 MiB | 19.0 GiB |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | IQ4_XS | IQ2_XS | full-layer | ロードが終わらない（900.3 秒） | 16,738 MiB | 16.9 GiB |

## 基準の組

①②の固定する側（setup.sh がそのモードで選ぶ組）。予算は計測のジョブのメモリ上限を総容量の代わりにして決める。

| 端末 | モード | 予算 | 基準の組 |
|---|---|---|---|
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy | メモリ（RAM と VRAM で共有）43.2 GiB（メモリ上限 47.0 GiB の 92%） | DiT Q8_0 × TE BF16・none |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance | メモリ（RAM と VRAM で共有）28.2 GiB（メモリ上限 47.0 GiB の 60%） | DiT Q5_K_M × TE IQ3_S・none |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy | RAM 36.8 GiB（メモリ上限 40.0 GiB の 92%）・VRAM 11.6 GiB（総容量 12.0 GiB の 97%） | DiT Q8_0 × TE BF16・full-layer |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance | RAM 24.0 GiB（メモリ上限 40.0 GiB の 60%）・VRAM 11.6 GiB（総容量 12.0 GiB の 97%） | DiT Q8_0 × TE Q5_K_M・full-layer |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy | RAM 36.8 GiB（メモリ上限 40.0 GiB の 92%）・VRAM 11.6 GiB（総容量 12.0 GiB の 97%） | DiT Q8_0 × TE BF16・full-layer |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance | RAM 24.0 GiB（メモリ上限 40.0 GiB の 60%）・VRAM 11.6 GiB（総容量 12.0 GiB の 97%） | DiT Q8_0 × TE Q5_K_M・full-layer |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | accuracy | RAM 14.7 GiB（メモリ上限 16.0 GiB の 92%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | 測らない（エラー: --mode accuracy の予算（RAM 14.7 GiB（メモリ上限 16.0 GiB の 92%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%））に収まる組み合わせがありません。いちばん小さいもの（DiT Q5_K_M × TE IQ3_S・full-layer）でも RAM 17.4 GiB・VRAM 7.1 GiB 要ります。QWEN_QUANT・QWEN_TE_QUANT で小さい量子化を指定してください。見積もりは python3 scripts/autoconfig.py --mode accuracy で確認できます） |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | balance | RAM 9.6 GiB（メモリ上限 16.0 GiB の 60%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | 測らない（エラー: --mode balance の予算（RAM 9.6 GiB（メモリ上限 16.0 GiB の 60%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%））に収まる組み合わせがありません。いちばん小さいもの（DiT Q5_K_M × TE IQ3_S・full-layer）でも RAM 17.4 GiB・VRAM 7.1 GiB 要ります。--mode accuracy を試すか、QWEN_QUANT・QWEN_TE_QUANT で小さい量子化を指定してください。見積もりは python3 scripts/autoconfig.py --mode balance で確認できます） |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | accuracy | RAM 14.7 GiB（メモリ上限 16.0 GiB の 92%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | DiT IQ2_XS × TE IQ3_S・full-layer |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | balance | RAM 9.6 GiB（メモリ上限 16.0 GiB の 60%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | 測らない（エラー: --mode balance の予算（RAM 9.6 GiB（メモリ上限 16.0 GiB の 60%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%））に収まる組み合わせがありません。いちばん小さいもの（DiT IQ2_XS × TE IQ3_S・full-layer）でも RAM 14.6 GiB・VRAM 7.0 GiB 要ります。--mode accuracy を試すか、QWEN_QUANT・QWEN_TE_QUANT で小さい量子化を指定してください。見積もりは python3 scripts/autoconfig.py --mode balance で確認できます） |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy | RAM 43.2 GiB（メモリ上限 47.0 GiB の 92%）・VRAM 15.5 GiB（総容量 16.0 GiB の 97%） | DiT BF16 × TE BF16・full-layer |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance | RAM 28.2 GiB（メモリ上限 47.0 GiB の 60%）・VRAM 15.5 GiB（総容量 16.0 GiB の 97%） | DiT Q8_0 × TE Q8_0・full-layer |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy | RAM 43.2 GiB（メモリ上限 47.0 GiB の 92%）・VRAM 46.5 GiB（総容量 48.0 GiB の 97%） | DiT BF16 × TE BF16・none |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | balance | RAM 28.2 GiB（メモリ上限 47.0 GiB の 60%）・VRAM 46.5 GiB（総容量 48.0 GiB の 97%） | DiT BF16 × TE BF16・none |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy | RAM 43.2 GiB（メモリ上限 47.0 GiB の 92%）・VRAM 92.7 GiB（総容量 95.6 GiB の 97%） | DiT BF16 × TE BF16・none |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | balance | RAM 28.2 GiB（メモリ上限 47.0 GiB の 60%）・VRAM 92.7 GiB（総容量 95.6 GiB の 97%） | DiT BF16 × TE BF16・none |

## text-to-image（8 ステップ・CFG 1）

集合: ① は TE を基準の組に固定して DiT を替えたもの、② は DiT を固定して TE を替えたもの（モードごと）、③ は DiT と TE が同じ量子化の組、試しは予算によらず指定した組（予算外の試し測り）。PSNR・SSIM は、端末ごとに推定の画質が最も高い組（「基準」。BF16 × BF16 が測れればそれ）と比べた値で、端末をまたいでは比べない。

| 端末 | 集合 | DiT | TE | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ①・accuracy ② | Q8_0 | BF16 | none | 11.05 秒 | 1.026 秒 | 5.43 | 72.6 秒 | 31,681 MiB | 2,320 MiB | 基準 | 基準 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | Q6_K | BF16 | none | 11.01 秒 | 1.024 秒 | 5.45 | 61.1 秒 | 30,355 MiB | 2,350 MiB | 32.67 dB | 0.9732 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ②・③ | Q8_0 | Q8_0 | none | 11.09 秒 | 1.018 秒 | 5.41 | 57.4 秒 | 25,017 MiB | 3,680 MiB | 36.07 dB | 0.9816 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | Q6_K | none | 11.05 秒 | 1.018 秒 | 5.43 | 49.4 秒 | 23,161 MiB | 3,654 MiB | 34.69 dB | 0.9775 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | ③ | Q6_K | Q6_K | none | 11.02 秒 | 1.014 秒 | 5.45 | 46.3 秒 | 21,835 MiB | 3,684 MiB | 31.81 dB | 0.9672 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | Q5_K_M | BF16 | none | 10.98 秒 | 1.021 秒 | 5.46 | 56.2 秒 | 29,707 MiB | 2,308 MiB | 29.4 dB | 0.9504 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | Q5_K_M | none | 11.05 秒 | 1.019 秒 | 5.43 | 43.3 秒 | 22,457 MiB | 3,676 MiB | 31.44 dB | 0.9592 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | Q4_K_M | BF16 | none | 11.03 秒 | 1.024 秒 | 5.44 | 52.2 秒 | 29,049 MiB | 2,371 MiB | 26.17 dB | 0.9124 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | ③ | Q5_K_M | Q5_K_M | none | 11.01 秒 | 1.014 秒 | 5.45 | 47.3 秒 | 20,459 MiB | 3,691 MiB | 28.7 dB | 0.9443 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | IQ4_XS | BF16 | none | 10.95 秒 | 1.014 秒 | 5.48 | 49.1 秒 | 28,161 MiB | 2,274 MiB | 25.34 dB | 0.9133 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | IQ4_XS | none | 11.05 秒 | 1.019 秒 | 5.43 | 43.4 秒 | 21,249 MiB | 3,684 MiB | 26.49 dB | 0.9329 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | IQ3_S | none | 11.25 秒 | 1.041 秒 | 5.33 | 44.4 秒 | 20,649 MiB | 2,321 MiB | 24.97 dB | 0.9172 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | Q4_K_M | none | 11.01 秒 | 1.019 秒 | 5.45 | 42.2 秒 | 21,757 MiB | 3,745 MiB | 25.0 dB | 0.9196 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ①・balance ② | Q5_K_M | IQ3_S | none | 11.05 秒 | 1.02 秒 | 5.43 | 44.2 秒 | 18,651 MiB | 2,361 MiB | 25.15 dB | 0.9116 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | IQ3_XXS | none | 11.08 秒 | 1.022 秒 | 5.41 | 44.3 秒 | 20,237 MiB | 2,331 MiB | 23.08 dB | 0.9065 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ① | Q4_K_M | IQ3_S | none | 11.03 秒 | 1.016 秒 | 5.44 | 45.2 秒 | 17,993 MiB | 2,358 MiB | 23.05 dB | 0.8857 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | ③ | Q4_K_M | Q4_K_M | none | 11.01 秒 | 1.014 秒 | 5.45 | 45.2 秒 | 19,101 MiB | 3,754 MiB | 23.17 dB | 0.8924 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | IQ3_S | BF16 | none | 10.4 秒 | 0.956 秒 | 5.77 | 44.5 秒 | 27,909 MiB | 2,326 MiB | 22.16 dB | 0.8702 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | ③ | IQ4_XS | IQ4_XS | none | 10.97 秒 | 1.009 秒 | 5.47 | 46.2 秒 | 17,697 MiB | 3,683 MiB | 23.65 dB | 0.8951 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ② | Q5_K_M | IQ3_XXS | none | 11.07 秒 | 1.02 秒 | 5.42 | 44.4 秒 | 18,239 MiB | 2,352 MiB | 22.95 dB | 0.9047 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | IQ2_XS | none | 11.08 秒 | 1.02 秒 | 5.42 | 39.3 秒 | 19,527 MiB | 3,673 MiB | 20.79 dB | 0.8589 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ① | IQ4_XS | IQ3_S | none | 10.95 秒 | 1.008 秒 | 5.48 | 40.2 秒 | 17,097 MiB | 2,323 MiB | 23.27 dB | 0.8938 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | IQ2_S | none | 11.23 秒 | 1.038 秒 | 5.34 | 43.5 秒 | 19,633 MiB | 2,331 MiB | 21.12 dB | 0.8634 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ② | Q5_K_M | IQ2_XS | none | 11.08 秒 | 1.02 秒 | 5.42 | 41.3 秒 | 17,529 MiB | 3,667 MiB | 20.67 dB | 0.8526 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ② | Q5_K_M | IQ2_S | none | 11.04 秒 | 1.018 秒 | 5.43 | 44.3 秒 | 17,635 MiB | 2,292 MiB | 20.47 dB | 0.8556 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | IQ3_XXS | BF16 | none | 10.86 秒 | 1.004 秒 | 5.52 | 41.1 秒 | 27,377 MiB | 2,347 MiB | 20.92 dB | 0.8576 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ①・③ | IQ3_S | IQ3_S | none | 10.47 秒 | 0.958 秒 | 5.73 | 42.7 秒 | 17,109 MiB | 2,313 MiB | 20.9 dB | 0.8715 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ① | IQ3_XXS | IQ3_S | none | 10.91 秒 | 1.004 秒 | 5.5 | 41.2 秒 | 16,345 MiB | 2,319 MiB | 20.42 dB | 0.8561 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | ③ | IQ3_XXS | IQ3_XXS | none | 10.95 秒 | 1.006 秒 | 5.48 | 42.2 秒 | 15,933 MiB | 2,317 MiB | 19.64 dB | 0.845 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | IQ2_S | BF16 | none | 10.82 秒 | 1.0 秒 | 5.54 | 46.0 秒 | 26,781 MiB | 2,333 MiB | 18.28 dB | 0.7716 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | IQ2_XS | BF16 | none | 10.79 秒 | 0.998 秒 | 5.56 | 44.0 秒 | 26,371 MiB | 2,320 MiB | 18.11 dB | 0.7633 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ① | IQ2_S | IQ3_S | none | 10.88 秒 | 1.0 秒 | 5.52 | 43.1 秒 | 15,749 MiB | 2,307 MiB | 17.93 dB | 0.7676 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ① | IQ2_XS | IQ3_S | none | 10.88 秒 | 1.0 秒 | 5.51 | 42.1 秒 | 15,339 MiB | 2,317 MiB | 17.8 dB | 0.7532 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | ③ | IQ2_XS | IQ2_XS | none | 10.95 秒 | 1.005 秒 | 5.48 | 39.2 秒 | 14,223 MiB | 3,655 MiB | 16.54 dB | 0.74 | 0/8 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | ③ | IQ2_S | IQ2_S | none | 10.9 秒 | 1.004 秒 | 5.5 | 42.1 秒 | 14,733 MiB | 2,312 MiB | 17.6 dB | 0.7638 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ①・accuracy ② | Q8_0 | BF16 | full-layer | 26.47 秒 | 2.405 秒 | 2.27 | 145.3 秒 | 6,425 MiB | 33,351 MiB | 基準 | 基準 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | Q6_K | BF16 | full-layer | 26.48 秒 | 2.41 秒 | 2.27 | 150.6 秒 | 6,375 MiB | 32,135 MiB | 34.09 dB | 0.9802 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・③ | Q8_0 | Q8_0 | full-layer | 25.79 秒 | 2.422 秒 | 2.33 | 137.9 秒 | 5,725 MiB | 25,333 MiB | 35.54 dB | 0.9712 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ② | Q8_0 | Q6_K | full-layer | 25.63 秒 | 2.428 秒 | 2.34 | 90.5 秒 | 5,493 MiB | 25,414 MiB | 31.53 dB | 0.9621 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | Q6_K | Q6_K | full-layer | 25.56 秒 | 2.419 秒 | 2.35 | 111.5 秒 | 5,393 MiB | 24,411 MiB | 30.83 dB | 0.9645 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | Q5_K_M | BF16 | full-layer | 26.58 秒 | 2.445 秒 | 2.26 | 144.5 秒 | 6,479 MiB | 30,202 MiB | 28.71 dB | 0.9353 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ①・balance ② | Q8_0 | Q5_K_M | full-layer | 25.53 秒 | 2.428 秒 | 2.35 | 88.4 秒 | 5,451 MiB | 23,171 MiB | 29.09 dB | 0.9439 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | Q6_K | Q5_K_M | full-layer | 25.47 秒 | 2.419 秒 | 2.36 | 85.4 秒 | 5,351 MiB | 22,009 MiB | 28.87 dB | 0.946 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | Q4_K_M | BF16 | full-layer | 26.52 秒 | 2.439 秒 | 2.26 | 138.5 秒 | 6,469 MiB | 32,294 MiB | 26.2 dB | 0.9291 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ①・③ | Q5_K_M | Q5_K_M | full-layer | 25.55 秒 | 2.458 秒 | 2.35 | 109.4 秒 | 5,437 MiB | 20,635 MiB | 28.18 dB | 0.9345 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ4_XS | BF16 | full-layer | 26.45 秒 | 2.406 秒 | 2.27 | 130.4 秒 | 6,307 MiB | 30,489 MiB | 24.94 dB | 0.9167 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | Q4_K_M | Q5_K_M | full-layer | 25.51 秒 | 2.449 秒 | 2.35 | 105.4 秒 | 5,413 MiB | 22,663 MiB | 25.68 dB | 0.927 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ4_XS | full-layer | 25.38 秒 | 2.428 秒 | 2.36 | 85.3 秒 | 5,543 MiB | 21,189 MiB | 25.01 dB | 0.9143 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ3_S | full-layer | 25.29 秒 | 2.428 秒 | 2.37 | 86.2 秒 | 5,503 MiB | 18,144 MiB | 24.92 dB | 0.9221 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | Q4_K_M | full-layer | 25.44 秒 | 2.428 秒 | 2.36 | 97.3 秒 | 5,415 MiB | 18,084 MiB | 24.82 dB | 0.9089 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ4_XS | Q5_K_M | full-layer | 25.42 秒 | 2.416 秒 | 2.36 | 94.3 秒 | 5,111 MiB | 21,431 MiB | 24.44 dB | 0.913 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ3_XXS | full-layer | 25.23 秒 | 2.425 秒 | 2.38 | 84.1 秒 | 5,409 MiB | 19,435 MiB | 23.38 dB | 0.9005 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | Q4_K_M | Q4_K_M | full-layer | 25.43 秒 | 2.449 秒 | 2.36 | 82.3 秒 | 5,377 MiB | 16,024 MiB | 23.33 dB | 0.8988 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ3_S | BF16 | full-layer | 26.98 秒 | 2.396 秒 | 2.22 | 125.9 秒 | 6,285 MiB | 28,987 MiB | 22.13 dB | 0.8603 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ4_XS | IQ4_XS | full-layer | 25.28 秒 | 2.417 秒 | 2.37 | 76.2 秒 | 5,315 MiB | 19,227 MiB | 22.47 dB | 0.8857 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ2_XS | full-layer | 25.19 秒 | 2.429 秒 | 2.38 | 73.1 秒 | 5,379 MiB | 18,029 MiB | 22.14 dB | 0.867 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ2_S | full-layer | 25.18 秒 | 2.426 秒 | 2.38 | 80.1 秒 | 5,389 MiB | 15,840 MiB | 21.9 dB | 0.8737 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ3_S | Q5_K_M | full-layer | 25.97 秒 | 2.408 秒 | 2.31 | 94.8 秒 | 5,089 MiB | 19,453 MiB | 21.93 dB | 0.8594 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ3_XXS | BF16 | full-layer | 26.46 秒 | 2.408 秒 | 2.27 | 116.4 秒 | 6,275 MiB | 29,217 MiB | 20.91 dB | 0.8399 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ3_S | IQ3_S | full-layer | 25.75 秒 | 2.409 秒 | 2.33 | 75.7 秒 | 5,281 MiB | 14,395 MiB | 21.57 dB | 0.8622 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ3_XXS | Q5_K_M | full-layer | 25.42 秒 | 2.417 秒 | 2.36 | 93.3 秒 | 5,079 MiB | 19,088 MiB | 20.92 dB | 0.841 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ3_XXS | IQ3_XXS | full-layer | 25.16 秒 | 2.419 秒 | 2.38 | 76.1 秒 | 5,117 MiB | 15,339 MiB | 19.88 dB | 0.8291 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ2_S | BF16 | full-layer | 26.55 秒 | 2.417 秒 | 2.26 | 117.5 秒 | 6,263 MiB | 28,626 MiB | 18.49 dB | 0.7651 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ2_XS | BF16 | full-layer | 26.5 秒 | 2.41 秒 | 2.26 | 125.4 秒 | 6,253 MiB | 25,573 MiB | 18.38 dB | 0.7666 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ2_S | Q5_K_M | full-layer | 25.52 秒 | 2.428 秒 | 2.35 | 93.4 秒 | 5,201 MiB | 28,753 MiB | 18.41 dB | 0.7653 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ2_XS | Q5_K_M | full-layer | 25.46 秒 | 2.416 秒 | 2.36 | 89.3 秒 | 5,057 MiB | 16,924 MiB | 18.31 dB | 0.7651 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ2_XS | IQ2_XS | full-layer | 25.13 秒 | 2.419 秒 | 2.39 | 69.0 秒 | 5,047 MiB | 11,828 MiB | 16.85 dB | 0.7481 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ2_S | IQ2_S | full-layer | 25.19 秒 | 2.428 秒 | 2.38 | 73.1 秒 | 5,073 MiB | 13,022 MiB | 18.19 dB | 0.7598 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ①・accuracy ② | Q8_0 | BF16 | full-layer | 16.83 秒 | 1.44 秒 | 3.56 | 105.7 秒 | 6,425 MiB | 31,785 MiB | 基準 | 基準 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | Q6_K | BF16 | full-layer | 17.0 秒 | 1.456 秒 | 3.53 | 130.9 秒 | 6,375 MiB | 31,572 MiB | 34.09 dB | 0.9802 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・③ | Q8_0 | Q8_0 | full-layer | 16.19 秒 | 1.454 秒 | 3.71 | 90.1 秒 | 5,725 MiB | 22,384 MiB | 35.54 dB | 0.9712 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ② | Q8_0 | Q6_K | full-layer | 16.04 秒 | 1.46 秒 | 3.74 | 90.9 秒 | 5,493 MiB | 25,751 MiB | 31.53 dB | 0.9621 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | ③ | Q6_K | Q6_K | full-layer | 16.06 秒 | 1.462 秒 | 3.74 | 80.9 秒 | 5,393 MiB | 24,743 MiB | 30.83 dB | 0.9645 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | Q5_K_M | BF16 | full-layer | 17.03 秒 | 1.475 秒 | 3.52 | 151.9 秒 | 6,477 MiB | 31,104 MiB | 28.71 dB | 0.9353 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・balance ①・balance ② | Q8_0 | Q5_K_M | full-layer | 15.98 秒 | 1.464 秒 | 3.75 | 78.8 秒 | 5,451 MiB | 23,362 MiB | 29.09 dB | 0.9439 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ① | Q6_K | Q5_K_M | full-layer | 15.99 秒 | 1.465 秒 | 3.75 | 71.8 秒 | 5,351 MiB | 22,459 MiB | 28.87 dB | 0.946 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | Q4_K_M | BF16 | full-layer | 16.97 秒 | 1.469 秒 | 3.54 | 160.9 秒 | 6,467 MiB | 32,294 MiB | 26.2 dB | 0.9291 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ①・③ | Q5_K_M | Q5_K_M | full-layer | 16.0 秒 | 1.482 秒 | 3.75 | 76.8 秒 | 5,437 MiB | 21,208 MiB | 28.18 dB | 0.9345 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | IQ4_XS | BF16 | full-layer | 16.95 秒 | 1.451 秒 | 3.54 | 125.9 秒 | 6,307 MiB | 30,326 MiB | 24.94 dB | 0.9167 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ① | Q4_K_M | Q5_K_M | full-layer | 15.95 秒 | 1.476 秒 | 3.76 | 75.8 秒 | 5,413 MiB | 22,911 MiB | 25.68 dB | 0.927 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・balance ② | Q8_0 | IQ4_XS | full-layer | 15.83 秒 | 1.464 秒 | 3.79 | 74.7 秒 | 5,543 MiB | 21,500 MiB | 25.01 dB | 0.9143 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・balance ② | Q8_0 | IQ3_S | full-layer | 15.76 秒 | 1.465 秒 | 3.81 | 75.6 秒 | 5,503 MiB | 19,602 MiB | 24.92 dB | 0.9221 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・balance ② | Q8_0 | Q4_K_M | full-layer | 15.9 秒 | 1.465 秒 | 3.77 | 69.8 秒 | 5,415 MiB | 21,588 MiB | 24.82 dB | 0.9089 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ① | IQ4_XS | Q5_K_M | full-layer | 15.91 秒 | 1.456 秒 | 3.77 | 74.8 秒 | 5,111 MiB | 21,713 MiB | 24.44 dB | 0.913 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・balance ② | Q8_0 | IQ3_XXS | full-layer | 15.73 秒 | 1.466 秒 | 3.81 | 72.6 秒 | 5,409 MiB | 19,594 MiB | 23.38 dB | 0.9005 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | ③ | Q4_K_M | Q4_K_M | full-layer | 15.88 秒 | 1.48 秒 | 3.78 | 68.7 秒 | 5,377 MiB | 21,070 MiB | 23.33 dB | 0.8988 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | IQ3_S | BF16 | full-layer | 17.53 秒 | 1.471 秒 | 3.42 | 127.4 秒 | 6,285 MiB | 28,109 MiB | 22.13 dB | 0.8603 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | ③ | IQ4_XS | IQ4_XS | full-layer | 15.77 秒 | 1.456 秒 | 3.8 | 61.6 秒 | 5,315 MiB | 19,883 MiB | 22.47 dB | 0.8857 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・balance ② | Q8_0 | IQ2_XS | full-layer | 15.7 秒 | 1.472 秒 | 3.82 | 64.6 秒 | 5,377 MiB | 18,564 MiB | 22.14 dB | 0.867 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・balance ② | Q8_0 | IQ2_S | full-layer | 15.7 秒 | 1.469 秒 | 3.82 | 71.5 秒 | 5,389 MiB | 17,163 MiB | 21.9 dB | 0.8737 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ① | IQ3_S | Q5_K_M | full-layer | 16.48 秒 | 1.475 秒 | 3.64 | 78.3 秒 | 5,089 MiB | 19,641 MiB | 21.93 dB | 0.8594 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | IQ3_XXS | BF16 | full-layer | 16.88 秒 | 1.445 秒 | 3.55 | 136.8 秒 | 6,275 MiB | 28,654 MiB | 20.91 dB | 0.8399 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | ③ | IQ3_S | IQ3_S | full-layer | 16.25 秒 | 1.478 秒 | 3.69 | 67.1 秒 | 5,281 MiB | 15,889 MiB | 21.57 dB | 0.8622 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ① | IQ3_XXS | Q5_K_M | full-layer | 15.85 秒 | 1.45 秒 | 3.79 | 77.7 秒 | 5,079 MiB | 19,306 MiB | 20.92 dB | 0.841 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | ③ | IQ3_XXS | IQ3_XXS | full-layer | 15.6 秒 | 1.454 秒 | 3.85 | 66.5 秒 | 5,117 MiB | 12,991 MiB | 19.88 dB | 0.8291 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | IQ2_S | BF16 | full-layer | 16.97 秒 | 1.454 秒 | 3.54 | 129.9 秒 | 6,263 MiB | 29,182 MiB | 18.49 dB | 0.7651 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | IQ2_XS | BF16 | full-layer | 16.94 秒 | 1.45 秒 | 3.54 | 104.8 秒 | 6,253 MiB | 26,480 MiB | 18.38 dB | 0.7666 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ① | IQ2_S | Q5_K_M | full-layer | 15.93 秒 | 1.456 秒 | 3.77 | 74.8 秒 | 5,201 MiB | 19,482 MiB | 18.41 dB | 0.7653 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ① | IQ2_XS | Q5_K_M | full-layer | 15.89 秒 | 1.455 秒 | 3.78 | 76.7 秒 | 5,057 MiB | 17,042 MiB | 18.31 dB | 0.7651 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | ③ | IQ2_XS | IQ2_XS | full-layer | 15.57 秒 | 1.458 秒 | 3.85 | 56.4 秒 | 5,045 MiB | 12,294 MiB | 16.85 dB | 0.7481 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | ③ | IQ2_S | IQ2_S | full-layer | 15.62 秒 | 1.461 秒 | 3.84 | 60.5 秒 | 5,073 MiB | 11,818 MiB | 18.19 dB | 0.7598 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ3_S | IQ3_S | full-layer | 36.44 秒 | 3.401 秒 | 1.65 | 127.8 秒 | 5,255 MiB | 15,893 MiB | 基準 | 基準 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ3_S | IQ2_XS | full-layer | 36.43 秒 | 3.411 秒 | 1.65 | 108.5 秒 | 5,129 MiB | 14,741 MiB | 22.89 dB | 0.8844 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ3_XXS | IQ3_XXS | full-layer | 36.0 秒 | 3.44 秒 | 1.67 | 124.9 秒 | 5,091 MiB | 13,042 MiB | 20.28 dB | 0.8366 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ3_XXS | IQ2_XS | full-layer | 35.75 秒 | 3.44 秒 | 1.68 | 115.8 秒 | 5,059 MiB | 14,358 MiB | 18.96 dB | 0.8045 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ2_XS | IQ4_XS | full-layer | 36.06 秒 | 3.44 秒 | 1.66 | 121.1 秒 | 5,123 MiB | 14,899 MiB | 19.72 dB | 0.8122 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ2_XS | IQ3_S | full-layer | 35.98 秒 | 3.44 秒 | 1.67 | 121.2 秒 | 5,083 MiB | 13,340 MiB | 19.96 dB | 0.8165 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ2_XS | IQ3_XXS | full-layer | 35.87 秒 | 3.44 秒 | 1.67 | 112.9 秒 | 4,989 MiB | 13,044 MiB | 19.35 dB | 0.8029 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ2_S | IQ2_XS | full-layer | 35.85 秒 | 3.45 秒 | 1.67 | 100.9 秒 | 5,035 MiB | 14,503 MiB | 20.26 dB | 0.8226 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | ③・試し | IQ2_XS | IQ2_XS | full-layer | 35.74 秒 | 3.44 秒 | 1.68 | 98.8 秒 | 5,019 MiB | 12,253 MiB | 18.52 dB | 0.791 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ2_S | IQ2_S | full-layer | 35.87 秒 | 3.45 秒 | 1.67 | 115.9 秒 | 5,047 MiB | 13,331 MiB | 20.09 dB | 0.8214 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ2_XS | IQ2_S | full-layer | 35.81 秒 | 3.44 秒 | 1.68 | 106.9 秒 | 4,969 MiB | 10,804 MiB | 19.2 dB | 0.7976 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | 試し | IQ3_S | IQ3_S | full-layer | 23.43 秒 | 2.12 秒 | 2.56 | 117.5 秒 | 5,255 MiB | 16,120 MiB | 基準 | 基準 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | 試し | IQ3_S | IQ2_XS | full-layer | 23.29 秒 | 2.119 秒 | 2.58 | 95.3 秒 | 5,129 MiB | 14,769 MiB | 22.89 dB | 0.8844 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | 試し | IQ3_XXS | IQ3_XXS | full-layer | 22.65 秒 | 2.1 秒 | 2.65 | 109.8 秒 | 5,091 MiB | 13,050 MiB | 20.28 dB | 0.8366 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | 試し | IQ3_XXS | IQ2_XS | full-layer | 22.59 秒 | 2.105 秒 | 2.66 | 93.6 秒 | 5,059 MiB | 14,415 MiB | 18.96 dB | 0.8045 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | 試し | IQ2_XS | IQ4_XS | full-layer | 22.85 秒 | 2.105 秒 | 2.63 | 102.9 秒 | 5,123 MiB | 15,272 MiB | 19.72 dB | 0.8122 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | accuracy ①・accuracy ②・試し | IQ2_XS | IQ3_S | full-layer | 22.8 秒 | 2.111 秒 | 2.63 | 102.8 秒 | 5,083 MiB | 13,366 MiB | 19.96 dB | 0.8165 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | accuracy ②・試し | IQ2_XS | IQ3_XXS | full-layer | 22.68 秒 | 2.103 秒 | 2.65 | 97.7 秒 | 4,989 MiB | 13,288 MiB | 19.35 dB | 0.8029 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | 試し | IQ2_S | IQ2_XS | full-layer | 22.68 秒 | 2.115 秒 | 2.65 | 89.7 秒 | 5,035 MiB | 14,489 MiB | 20.26 dB | 0.8226 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | accuracy ②・③・試し | IQ2_XS | IQ2_XS | full-layer | 22.55 秒 | 2.099 秒 | 2.66 | 81.6 秒 | 5,019 MiB | 12,296 MiB | 18.52 dB | 0.791 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | 試し | IQ2_S | IQ2_S | full-layer | 22.64 秒 | 2.109 秒 | 2.65 | 101.7 秒 | 5,047 MiB | 13,598 MiB | 20.09 dB | 0.8214 | 0/8 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | accuracy ②・試し | IQ2_XS | IQ2_S | full-layer | 22.63 秒 | 2.107 秒 | 2.65 | 94.6 秒 | 4,969 MiB | 10,403 MiB | 19.2 dB | 0.7976 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ①・accuracy ②・③ | BF16 | BF16 | full-layer | 9.7 秒 | 0.782 秒 | 6.18 | 78.8 秒 | 7,245 MiB | 38,342 MiB | 基準 | 基準 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q8_0 | BF16 | full-layer | 10.34 秒 | 0.916 秒 | 5.81 | 61.2 秒 | 6,553 MiB | 33,375 MiB | 39.13 dB | 0.9816 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q6_K | BF16 | full-layer | 10.38 秒 | 0.919 秒 | 5.78 | 55.4 秒 | 6,503 MiB | 32,369 MiB | 32.08 dB | 0.9593 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | Q8_0 | full-layer | 9.78 秒 | 0.81 秒 | 6.13 | 55.5 秒 | 6,325 MiB | 30,429 MiB | 37.93 dB | 0.9897 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ①・balance ②・③ | Q8_0 | Q8_0 | full-layer | 10.19 秒 | 0.93 秒 | 5.89 | 49.1 秒 | 5,853 MiB | 25,308 MiB | 37.26 dB | 0.9855 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | Q6_K | Q8_0 | full-layer | 10.12 秒 | 0.925 秒 | 5.93 | 48.1 秒 | 5,581 MiB | 24,268 MiB | 32.09 dB | 0.9578 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | Q6_K | full-layer | 9.65 秒 | 0.814 秒 | 6.22 | 50.1 秒 | 6,093 MiB | 29,569 MiB | 33.35 dB | 0.9737 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | Q6_K | full-layer | 10.13 秒 | 0.936 秒 | 5.92 | 46.0 秒 | 5,621 MiB | 24,391 MiB | 32.6 dB | 0.9673 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | Q6_K | Q6_K | full-layer | 10.07 秒 | 0.929 秒 | 5.96 | 46.5 秒 | 5,521 MiB | 24,424 MiB | 30.51 dB | 0.9503 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | Q5_K_M | full-layer | 9.63 秒 | 0.813 秒 | 6.23 | 51.6 秒 | 6,051 MiB | 27,928 MiB | 30.92 dB | 0.9486 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q5_K_M | BF16 | full-layer | 10.32 秒 | 0.924 秒 | 5.81 | 57.3 秒 | 6,537 MiB | 31,017 MiB | 31.06 dB | 0.9632 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | Q5_K_M | full-layer | 10.1 秒 | 0.936 秒 | 5.94 | 44.0 秒 | 5,579 MiB | 22,599 MiB | 30.81 dB | 0.9494 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | Q5_K_M | Q8_0 | full-layer | 10.07 秒 | 0.931 秒 | 5.96 | 49.0 秒 | 5,615 MiB | 20,988 MiB | 30.69 dB | 0.9607 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q4_K_M | BF16 | full-layer | 10.35 秒 | 0.925 秒 | 5.8 | 52.3 秒 | 6,527 MiB | 28,122 MiB | 25.93 dB | 0.9235 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | Q4_K_M | Q8_0 | full-layer | 10.05 秒 | 0.929 秒 | 5.97 | 47.0 秒 | 5,605 MiB | 24,854 MiB | 25.79 dB | 0.9189 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | Q5_K_M | Q5_K_M | full-layer | 10.03 秒 | 0.937 秒 | 5.98 | 44.9 秒 | 5,497 MiB | 18,569 MiB | 29.46 dB | 0.9422 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ4_XS | BF16 | full-layer | 10.37 秒 | 0.916 秒 | 5.79 | 52.3 秒 | 6,435 MiB | 31,695 MiB | 25.58 dB | 0.9215 | 0/8 |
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
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ3_S | BF16 | full-layer | 10.57 秒 | 0.91 秒 | 5.67 | 49.9 秒 | 6,413 MiB | 29,647 MiB | 22.32 dB | 0.8679 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ4_XS | IQ4_XS | full-layer | 9.9 秒 | 0.921 秒 | 6.06 | 42.3 秒 | 5,225 MiB | 19,406 MiB | 21.9 dB | 0.8772 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ3_S | Q8_0 | full-layer | 10.18 秒 | 0.901 秒 | 5.89 | 44.1 秒 | 5,491 MiB | 21,746 MiB | 22.39 dB | 0.8683 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ2_XS | full-layer | 9.64 秒 | 0.831 秒 | 6.22 | 44.9 秒 | 5,689 MiB | 22,611 MiB | 21.33 dB | 0.8622 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ2_XS | full-layer | 10.02 秒 | 0.94 秒 | 5.99 | 39.8 秒 | 5,287 MiB | 17,663 MiB | 21.29 dB | 0.8604 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ2_S | full-layer | 9.53 秒 | 0.818 秒 | 6.29 | 48.9 秒 | 5,701 MiB | 22,146 MiB | 21.23 dB | 0.8672 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ2_S | full-layer | 9.96 秒 | 0.936 秒 | 6.03 | 45.8 秒 | 5,299 MiB | 16,876 MiB | 21.36 dB | 0.8687 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ3_XXS | BF16 | te-layer | 10.41 秒 | 0.93 秒 | 5.76 | 47.3 秒 | 9,095 MiB | 25,184 MiB | 21.67 dB | 0.8606 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ3_XXS | Q8_0 | te-layer | 10.06 秒 | 0.927 秒 | 5.96 | 40.9 秒 | 8,175 MiB | 15,361 MiB | 21.5 dB | 0.855 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ3_S | IQ3_S | full-layer | 9.99 秒 | 0.903 秒 | 6.01 | 44.4 秒 | 5,409 MiB | 15,598 MiB | 21.68 dB | 0.868 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ3_XXS | IQ3_XXS | te-layer | 9.94 秒 | 0.939 秒 | 6.04 | 42.2 秒 | 7,641 MiB | 11,050 MiB | 20.32 dB | 0.85 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ2_S | BF16 | te-layer | 10.39 秒 | 0.927 秒 | 5.77 | 46.7 秒 | 8,583 MiB | 25,105 MiB | 18.78 dB | 0.7741 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ2_XS | BF16 | te-layer | 10.39 秒 | 0.926 秒 | 5.78 | 45.7 秒 | 8,333 MiB | 24,798 MiB | 18.1 dB | 0.7563 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ2_S | Q8_0 | te-layer | 10.09 秒 | 0.929 秒 | 5.95 | 39.9 秒 | 7,663 MiB | 17,387 MiB | 18.75 dB | 0.7741 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ2_XS | Q8_0 | te-layer | 10.08 秒 | 0.929 秒 | 5.95 | 41.0 秒 | 7,413 MiB | 15,243 MiB | 18.08 dB | 0.7565 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ2_XS | IQ2_XS | te-layer | 9.87 秒 | 0.934 秒 | 6.08 | 36.2 秒 | 6,807 MiB | 8,832 MiB | 16.56 dB | 0.7193 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ2_S | IQ2_S | te-layer | 9.86 秒 | 0.935 秒 | 6.08 | 42.1 秒 | 7,115 MiB | 8,876 MiB | 17.66 dB | 0.7563 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・accuracy ②・balance ①・balance ②・③ | BF16 | BF16 | none | 5.92 秒 | 0.556 秒 | 10.13 | 68.0 秒 | 33,182 MiB | 2,667 MiB | 基準 | 基準 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q8_0 | BF16 | none | 6.27 秒 | 0.592 秒 | 9.58 | 52.3 秒 | 27,942 MiB | 2,113 MiB | 41.0 dB | 0.9928 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q6_K | BF16 | none | 6.53 秒 | 0.62 秒 | 9.2 | 45.5 秒 | 26,030 MiB | 1,895 MiB | 35.04 dB | 0.9812 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q8_0 | none | 6.1 秒 | 0.568 秒 | 9.83 | 45.2 秒 | 26,518 MiB | 3,516 MiB | 38.65 dB | 0.9852 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q8_0 | Q8_0 | none | 6.34 秒 | 0.594 秒 | 9.47 | 40.4 秒 | 21,278 MiB | 3,521 MiB | 38.92 dB | 0.9898 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q6_K | none | 6.09 秒 | 0.567 秒 | 9.85 | 39.2 秒 | 24,664 MiB | 3,517 MiB | 34.52 dB | 0.9761 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q6_K | Q6_K | none | 6.58 秒 | 0.622 秒 | 9.12 | 36.7 秒 | 17,510 MiB | 3,522 MiB | 33.96 dB | 0.9754 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q5_K_M | none | 6.08 秒 | 0.568 秒 | 9.87 | 40.1 秒 | 23,958 MiB | 2,801 MiB | 33.53 dB | 0.9614 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q5_K_M | BF16 | none | 6.58 秒 | 0.627 秒 | 9.11 | 44.6 秒 | 25,420 MiB | 1,924 MiB | 29.45 dB | 0.9555 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q4_K_M | BF16 | none | 6.55 秒 | 0.623 秒 | 9.16 | 43.5 秒 | 24,762 MiB | 1,920 MiB | 26.33 dB | 0.9256 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q5_K_M | Q5_K_M | none | 6.62 秒 | 0.628 秒 | 9.06 | 39.7 秒 | 16,196 MiB | 2,937 MiB | 28.5 dB | 0.944 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ4_XS | BF16 | none | 6.38 秒 | 0.607 秒 | 9.4 | 37.4 秒 | 23,828 MiB | 2,102 MiB | 27.04 dB | 0.9375 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ4_XS | none | 6.08 秒 | 0.568 秒 | 9.88 | 36.1 秒 | 22,614 MiB | 3,453 MiB | 25.99 dB | 0.9372 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_S | none | 6.08 秒 | 0.568 秒 | 9.87 | 40.1 秒 | 21,984 MiB | 1,916 MiB | 25.9 dB | 0.9338 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q4_K_M | none | 6.08 秒 | 0.568 秒 | 9.88 | 37.1 秒 | 23,258 MiB | 3,580 MiB | 24.36 dB | 0.918 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 6.08 秒 | 0.568 秒 | 9.87 | 41.1 秒 | 21,600 MiB | 1,916 MiB | 22.58 dB | 0.9076 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q4_K_M | Q4_K_M | none | 6.59 秒 | 0.625 秒 | 9.1 | 37.6 秒 | 14,838 MiB | 3,533 MiB | 23.07 dB | 0.8982 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ3_S | BF16 | none | 6.57 秒 | 0.628 秒 | 9.13 | 38.6 秒 | 23,192 MiB | 2,110 MiB | 22.55 dB | 0.8752 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ4_XS | IQ4_XS | none | 6.42 秒 | 0.609 秒 | 9.35 | 34.5 秒 | 13,402 MiB | 2,625 MiB | 22.99 dB | 0.893 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_XS | none | 6.09 秒 | 0.568 秒 | 9.85 | 34.1 秒 | 20,892 MiB | 3,494 MiB | 20.85 dB | 0.8614 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_S | none | 6.08 秒 | 0.568 秒 | 9.86 | 40.1 秒 | 20,996 MiB | 1,909 MiB | 21.53 dB | 0.856 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ3_XXS | BF16 | none | 6.51 秒 | 0.621 秒 | 9.22 | 37.5 秒 | 22,874 MiB | 2,110 MiB | 20.37 dB | 0.8416 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ3_S | IQ3_S | none | 6.6 秒 | 0.628 秒 | 9.09 | 40.6 秒 | 12,164 MiB | 1,920 MiB | 20.7 dB | 0.854 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ3_XXS | IQ3_XXS | none | 6.54 秒 | 0.621 秒 | 9.17 | 38.6 秒 | 11,434 MiB | 1,967 MiB | 18.97 dB | 0.8202 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ2_S | BF16 | none | 6.44 秒 | 0.612 秒 | 9.32 | 36.4 秒 | 22,278 MiB | 2,127 MiB | 18.54 dB | 0.7637 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ2_XS | BF16 | none | 6.46 秒 | 0.614 秒 | 9.29 | 38.5 秒 | 21,736 MiB | 1,863 MiB | 17.56 dB | 0.7481 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ2_XS | IQ2_XS | none | 6.5 秒 | 0.616 秒 | 9.23 | 31.5 秒 | 9,646 MiB | 3,494 MiB | 16.09 dB | 0.7191 | 0/8 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ2_S | IQ2_S | none | 6.47 秒 | 0.614 秒 | 9.27 | 37.5 秒 | 10,234 MiB | 1,985 MiB | 17.97 dB | 0.7571 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・accuracy ②・balance ①・balance ②・③ | BF16 | BF16 | none | 2.71 秒 | 0.248 秒 | 22.18 | 36.8 秒 | 34,097 MiB | 2,730 MiB | 基準 | 基準 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q8_0 | BF16 | none | 2.89 秒 | 0.268 秒 | 20.75 | 34.0 秒 | 28,195 MiB | 2,731 MiB | 37.31 dB | 0.981 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q6_K | BF16 | none | 3.01 秒 | 0.28 秒 | 19.96 | 34.1 秒 | 26,869 MiB | 2,730 MiB | 32.71 dB | 0.9642 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q8_0 | none | 2.75 秒 | 0.25 秒 | 21.8 | 54.9 秒 | 27,431 MiB | 2,145 MiB | 37.45 dB | 0.9831 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q8_0 | Q8_0 | none | 2.94 秒 | 0.271 秒 | 20.38 | 30.1 秒 | 21,537 MiB | 3,577 MiB | 34.69 dB | 0.9772 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q6_K | none | 2.79 秒 | 0.253 秒 | 21.49 | 34.0 秒 | 25,587 MiB | 2,143 MiB | 31.88 dB | 0.9715 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q6_K | Q6_K | none | 3.06 秒 | 0.282 秒 | 19.61 | 30.2 秒 | 18,349 MiB | 3,066 MiB | 30.43 dB | 0.9563 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q5_K_M | none | 2.79 秒 | 0.254 秒 | 21.52 | 32.9 秒 | 24,883 MiB | 2,102 MiB | 31.49 dB | 0.9548 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q5_K_M | BF16 | none | 3.01 秒 | 0.28 秒 | 19.93 | 37.1 秒 | 26,195 MiB | 2,153 MiB | 29.45 dB | 0.9499 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q4_K_M | BF16 | none | 2.99 秒 | 0.278 秒 | 20.08 | 35.1 秒 | 25,537 MiB | 2,738 MiB | 24.66 dB | 0.9016 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q5_K_M | Q5_K_M | none | 3.03 秒 | 0.28 秒 | 19.82 | 34.2 秒 | 16,971 MiB | 2,140 MiB | 27.2 dB | 0.9307 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ4_XS | BF16 | none | 2.95 秒 | 0.276 秒 | 20.36 | 33.1 秒 | 25,073 MiB | 2,731 MiB | 25.81 dB | 0.9251 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ4_XS | none | 2.78 秒 | 0.254 秒 | 21.61 | 32.9 秒 | 23,517 MiB | 3,514 MiB | 25.15 dB | 0.9297 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_S | none | 2.78 秒 | 0.254 秒 | 21.6 | 35.9 秒 | 22,953 MiB | 2,145 MiB | 25.01 dB | 0.9196 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q4_K_M | none | 2.79 秒 | 0.254 秒 | 21.51 | 32.9 秒 | 24,173 MiB | 2,209 MiB | 23.93 dB | 0.9055 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 2.78 秒 | 0.253 秒 | 21.6 | 36.9 秒 | 22,503 MiB | 2,138 MiB | 22.39 dB | 0.9041 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q4_K_M | Q4_K_M | none | 3.02 秒 | 0.278 秒 | 19.87 | 33.2 秒 | 15,613 MiB | 2,212 MiB | 21.15 dB | 0.8521 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ3_S | BF16 | none | 3.02 秒 | 0.285 秒 | 19.85 | 33.1 秒 | 24,557 MiB | 2,733 MiB | 22.27 dB | 0.876 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ4_XS | IQ4_XS | none | 2.94 秒 | 0.273 秒 | 20.39 | 32.1 秒 | 14,213 MiB | 3,587 MiB | 23.64 dB | 0.9043 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_XS | none | 2.78 秒 | 0.254 秒 | 21.57 | 31.9 秒 | 21,795 MiB | 2,141 MiB | 20.97 dB | 0.8518 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_S | none | 2.78 秒 | 0.254 秒 | 21.57 | 36.9 秒 | 21,899 MiB | 2,129 MiB | 21.4 dB | 0.8766 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ3_XXS | BF16 | none | 3.0 秒 | 0.282 秒 | 20.03 | 33.1 秒 | 24,457 MiB | 2,722 MiB | 20.04 dB | 0.8316 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ3_S | IQ3_S | none | 3.03 秒 | 0.284 秒 | 19.81 | 34.2 秒 | 13,651 MiB | 3,003 MiB | 20.86 dB | 0.8621 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ3_XXS | IQ3_XXS | none | 3.0 秒 | 0.279 秒 | 19.97 | 36.1 秒 | 12,477 MiB | 2,152 MiB | 19.2 dB | 0.8292 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ2_S | BF16 | none | 2.96 秒 | 0.278 秒 | 20.24 | 33.1 秒 | 23,861 MiB | 2,730 MiB | 18.15 dB | 0.7648 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ2_XS | BF16 | none | 2.98 秒 | 0.28 秒 | 20.13 | 32.1 秒 | 23,039 MiB | 2,732 MiB | 18.28 dB | 0.7502 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ2_XS | IQ2_XS | none | 2.98 秒 | 0.276 秒 | 20.13 | 31.1 秒 | 10,741 MiB | 2,142 MiB | 16.72 dB | 0.7361 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ2_S | IQ2_S | none | 2.97 秒 | 0.275 秒 | 20.19 | 35.1 秒 | 11,277 MiB | 2,147 MiB | 17.78 dB | 0.7582 | 0/8 |

## 参考画像 1 枚（8 ステップ・CFG 1）

集合: ① は TE を基準の組に固定して DiT を替えたもの、② は DiT を固定して TE を替えたもの（モードごと）、③ は DiT と TE が同じ量子化の組、試しは予算によらず指定した組（予算外の試し測り）。PSNR・SSIM は、端末ごとに推定の画質が最も高い組（「基準」。BF16 × BF16 が測れればそれ）と比べた値で、端末をまたいでは比べない。

| 端末 | 集合 | DiT | TE | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ①・accuracy ② | Q8_0 | BF16 | none | 13.88 秒 | 1.262 秒 | 4.32 | — | 34,011 MiB | 2,638 MiB | 基準 | 基準 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | Q6_K | BF16 | none | 13.94 秒 | 1.27 秒 | 4.3 | — | 32,295 MiB | 2,657 MiB | 46.23 dB | 0.9958 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ②・③ | Q8_0 | Q8_0 | none | 23.57 秒 | 1.252 秒 | 2.55 | — | 27,607 MiB | 3,970 MiB | 51.44 dB | 0.998 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | Q6_K | none | 21.0 秒 | 1.26 秒 | 2.86 | — | 25,751 MiB | 3,970 MiB | 48.34 dB | 0.9973 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | ③ | Q6_K | Q6_K | none | 20.95 秒 | 1.252 秒 | 2.86 | — | 23,775 MiB | 3,973 MiB | 44.77 dB | 0.9951 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | Q5_K_M | BF16 | none | 13.9 秒 | 1.262 秒 | 4.31 | — | 31,707 MiB | 2,886 MiB | 40.93 dB | 0.9929 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | Q5_K_M | none | 19.53 秒 | 1.26 秒 | 3.07 | — | 25,047 MiB | 3,949 MiB | 47.34 dB | 0.9968 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | Q4_K_M | BF16 | none | 13.84 秒 | 1.252 秒 | 4.34 | — | 31,049 MiB | 2,728 MiB | 38.11 dB | 0.9868 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | ③ | Q5_K_M | Q5_K_M | none | 19.53 秒 | 1.252 秒 | 3.07 | — | 22,459 MiB | 4,005 MiB | 41.48 dB | 0.9928 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | IQ4_XS | BF16 | none | 13.78 秒 | 1.252 秒 | 4.35 | — | 30,231 MiB | 2,584 MiB | 38.05 dB | 0.9877 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | IQ4_XS | none | 14.86 秒 | 1.258 秒 | 4.04 | — | 23,839 MiB | 3,975 MiB | 44.01 dB | 0.9953 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | IQ3_S | none | 14.81 秒 | 1.262 秒 | 4.05 | — | 23,237 MiB | 2,620 MiB | 39.33 dB | 0.9911 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | Q4_K_M | none | 17.9 秒 | 1.26 秒 | 3.35 | — | 24,347 MiB | 4,027 MiB | 40.91 dB | 0.9935 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ①・balance ② | Q5_K_M | IQ3_S | none | 14.76 秒 | 1.255 秒 | 4.07 | — | 20,649 MiB | 2,691 MiB | 37.19 dB | 0.9886 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | IQ3_XXS | none | 14.74 秒 | 1.262 秒 | 4.07 | — | 22,825 MiB | 2,638 MiB | 41.48 dB | 0.9935 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ① | Q4_K_M | IQ3_S | none | 14.73 秒 | 1.252 秒 | 4.07 | — | 20,185 MiB | 2,685 MiB | 37.2 dB | 0.9865 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | ③ | Q4_K_M | Q4_K_M | none | 17.87 秒 | 1.252 秒 | 3.36 | — | 21,295 MiB | 4,064 MiB | 37.93 dB | 0.9892 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | IQ3_S | BF16 | none | 13.3 秒 | 1.198 秒 | 4.51 | — | 30,009 MiB | 2,652 MiB | 32.47 dB | 0.9743 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | ③ | IQ4_XS | IQ4_XS | none | 14.76 秒 | 1.242 秒 | 4.07 | — | 19,767 MiB | 3,964 MiB | 37.38 dB | 0.9868 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ② | Q5_K_M | IQ3_XXS | none | 14.66 秒 | 1.252 秒 | 4.09 | — | 20,237 MiB | 2,674 MiB | 39.02 dB | 0.991 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | IQ2_XS | none | 14.75 秒 | 1.262 秒 | 4.07 | — | 22,117 MiB | 3,950 MiB | 32.11 dB | 0.9599 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ① | IQ4_XS | IQ3_S | none | 14.67 秒 | 1.242 秒 | 4.09 | — | 19,489 MiB | 2,620 MiB | 35.32 dB | 0.9851 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ② | Q8_0 | IQ2_S | none | 14.73 秒 | 1.262 秒 | 4.07 | — | 22,221 MiB | 2,637 MiB | 33.3 dB | 0.9796 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ② | Q5_K_M | IQ2_XS | none | 14.74 秒 | 1.255 秒 | 4.07 | — | 19,529 MiB | 3,981 MiB | 33.79 dB | 0.9746 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ② | Q5_K_M | IQ2_S | none | 14.68 秒 | 1.255 秒 | 4.09 | — | 19,633 MiB | 2,622 MiB | 34.6 dB | 0.9822 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | IQ3_XXS | BF16 | none | 13.89 秒 | 1.262 秒 | 4.32 | — | 29,577 MiB | 2,655 MiB | 31.8 dB | 0.9706 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ①・③ | IQ3_S | IQ3_S | none | 14.09 秒 | 1.182 秒 | 4.26 | — | 18,933 MiB | 2,616 MiB | 32.21 dB | 0.9733 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ① | IQ3_XXS | IQ3_S | none | 14.66 秒 | 1.242 秒 | 4.09 | — | 18,737 MiB | 2,608 MiB | 32.06 dB | 0.974 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | ③ | IQ3_XXS | IQ3_XXS | none | 14.54 秒 | 1.242 秒 | 4.13 | — | 18,325 MiB | 2,630 MiB | 32.33 dB | 0.9714 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | IQ2_S | BF16 | none | 13.79 秒 | 1.252 秒 | 4.35 | — | 28,981 MiB | 2,652 MiB | 25.27 dB | 0.9219 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | accuracy ① | IQ2_XS | BF16 | none | 13.69 秒 | 1.242 秒 | 4.38 | — | 28,569 MiB | 2,653 MiB | 24.17 dB | 0.8927 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ① | IQ2_S | IQ3_S | none | 14.62 秒 | 1.242 秒 | 4.1 | — | 18,141 MiB | 2,607 MiB | 24.87 dB | 0.9208 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | balance ① | IQ2_XS | IQ3_S | none | 14.63 秒 | 1.242 秒 | 4.1 | — | 17,601 MiB | 2,642 MiB | 24.55 dB | 0.8939 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | ③ | IQ2_XS | IQ2_XS | none | 14.58 秒 | 1.242 秒 | 4.11 | — | 16,551 MiB | 3,945 MiB | 23.97 dB | 0.8873 | 0/4 |
| cortex-x925-cortex-a725_lpddr5-8533-128GiB_gb10-unified_CU130 | ③ | IQ2_S | IQ2_S | none | 14.53 秒 | 1.24 秒 | 4.13 | — | 17,125 MiB | 2,629 MiB | 24.19 dB | 0.9132 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ①・accuracy ② | Q8_0 | BF16 | full-layer | 33.06 秒 | 3.075 秒 | 1.81 | — | 8,277 MiB | 33,533 MiB | 基準 | 基準 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | Q6_K | BF16 | full-layer | 33.08 秒 | 3.08 秒 | 1.81 | — | 8,227 MiB | 32,314 MiB | 45.52 dB | 0.9969 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・③ | Q8_0 | Q8_0 | full-layer | 38.78 秒 | 3.09 秒 | 1.55 | — | 7,207 MiB | 25,512 MiB | 51.11 dB | 0.9983 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ② | Q8_0 | Q6_K | full-layer | 39.92 秒 | 3.09 秒 | 1.5 | — | 6,975 MiB | 25,593 MiB | 48.51 dB | 0.9982 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | Q6_K | Q6_K | full-layer | 39.9 秒 | 3.08 秒 | 1.5 | — | 6,875 MiB | 24,590 MiB | 45.27 dB | 0.9968 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | Q5_K_M | BF16 | full-layer | 33.16 秒 | 3.12 秒 | 1.81 | — | 8,395 MiB | 30,380 MiB | 41.83 dB | 0.9954 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ①・balance ② | Q8_0 | Q5_K_M | full-layer | 39.69 秒 | 3.09 秒 | 1.51 | — | 6,933 MiB | 23,350 MiB | 44.35 dB | 0.9971 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | Q6_K | Q5_K_M | full-layer | 39.63 秒 | 3.08 秒 | 1.51 | — | 6,833 MiB | 22,187 MiB | 42.47 dB | 0.9963 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | Q4_K_M | BF16 | full-layer | 33.13 秒 | 3.11 秒 | 1.81 | — | 8,385 MiB | 32,473 MiB | 37.39 dB | 0.992 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ①・③ | Q5_K_M | Q5_K_M | full-layer | 39.72 秒 | 3.12 秒 | 1.51 | — | 6,985 MiB | 20,813 MiB | 40.81 dB | 0.9954 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ4_XS | BF16 | full-layer | 33.03 秒 | 3.07 秒 | 1.82 | — | 8,159 MiB | 30,668 MiB | 36.45 dB | 0.9897 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | Q4_K_M | Q5_K_M | full-layer | 39.67 秒 | 3.11 秒 | 1.51 | — | 6,961 MiB | 22,845 MiB | 36.97 dB | 0.9921 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ4_XS | full-layer | 33.06 秒 | 3.09 秒 | 1.81 | — | 6,897 MiB | 21,372 MiB | 42.48 dB | 0.9965 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ3_S | full-layer | 33.09 秒 | 3.09 秒 | 1.81 | — | 6,857 MiB | 18,323 MiB | 42.72 dB | 0.9968 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | Q4_K_M | full-layer | 38.27 秒 | 3.09 秒 | 1.57 | — | 6,897 MiB | 18,263 MiB | 38.19 dB | 0.9939 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ4_XS | Q5_K_M | full-layer | 39.7 秒 | 3.09 秒 | 1.51 | — | 6,727 MiB | 21,610 MiB | 36.36 dB | 0.9891 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ3_XXS | full-layer | 33.01 秒 | 3.09 秒 | 1.82 | — | 6,633 MiB | 19,613 MiB | 39.02 dB | 0.9949 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | Q4_K_M | Q4_K_M | full-layer | 38.35 秒 | 3.118 秒 | 1.56 | — | 6,925 MiB | 16,202 MiB | 35.89 dB | 0.9902 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ3_S | BF16 | full-layer | 33.58 秒 | 3.05 秒 | 1.79 | — | 8,331 MiB | 29,167 MiB | 30.41 dB | 0.9668 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ4_XS | IQ4_XS | full-layer | 32.96 秒 | 3.078 秒 | 1.82 | — | 6,669 MiB | 19,405 MiB | 36.47 dB | 0.9896 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ2_XS | full-layer | 33.09 秒 | 3.09 秒 | 1.81 | — | 6,823 MiB | 18,208 MiB | 30.13 dB | 0.9673 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ②・balance ② | Q8_0 | IQ2_S | full-layer | 33.01 秒 | 3.09 秒 | 1.82 | — | 6,613 MiB | 16,019 MiB | 29.0 dB | 0.9725 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ3_S | Q5_K_M | full-layer | 40.16 秒 | 3.05 秒 | 1.49 | — | 6,899 MiB | 19,632 MiB | 29.95 dB | 0.9656 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ3_XXS | BF16 | full-layer | 33.02 秒 | 3.07 秒 | 1.82 | — | 8,127 MiB | 29,396 MiB | 29.72 dB | 0.9742 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ3_S | IQ3_S | full-layer | 33.53 秒 | 3.05 秒 | 1.79 | — | 6,701 MiB | 14,574 MiB | 30.95 dB | 0.9674 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ3_XXS | Q5_K_M | full-layer | 39.59 秒 | 3.075 秒 | 1.52 | — | 6,695 MiB | 19,267 MiB | 29.6 dB | 0.9734 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ3_XXS | IQ3_XXS | full-layer | 33.06 秒 | 3.087 秒 | 1.82 | — | 6,341 MiB | 15,517 MiB | 30.25 dB | 0.9741 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ2_S | BF16 | full-layer | 33.03 秒 | 3.07 秒 | 1.82 | — | 8,115 MiB | 28,805 MiB | 24.23 dB | 0.9283 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | accuracy ① | IQ2_XS | BF16 | full-layer | 33.08 秒 | 3.08 秒 | 1.81 | — | 8,105 MiB | 25,752 MiB | 22.84 dB | 0.9055 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ2_S | Q5_K_M | full-layer | 39.81 秒 | 3.1 秒 | 1.51 | — | 6,683 MiB | 19,478 MiB | 24.06 dB | 0.9273 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | balance ① | IQ2_XS | Q5_K_M | full-layer | 39.63 秒 | 3.08 秒 | 1.51 | — | 6,673 MiB | 17,103 MiB | 22.28 dB | 0.9006 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ2_XS | IQ2_XS | full-layer | 33.04 秒 | 3.08 秒 | 1.82 | — | 6,331 MiB | 12,011 MiB | 22.53 dB | 0.8894 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | ③ | IQ2_S | IQ2_S | full-layer | 33.11 秒 | 3.1 秒 | 1.81 | — | 6,297 MiB | 13,201 MiB | 22.64 dB | 0.9102 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ①・accuracy ② | Q8_0 | BF16 | full-layer | 20.94 秒 | 1.845 秒 | 2.87 | — | 8,277 MiB | 31,963 MiB | 基準 | 基準 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | Q6_K | BF16 | full-layer | 21.11 秒 | 1.86 秒 | 2.84 | — | 8,227 MiB | 31,749 MiB | 45.52 dB | 0.9969 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・③ | Q8_0 | Q8_0 | full-layer | 26.75 秒 | 1.86 秒 | 2.24 | — | 7,207 MiB | 22,562 MiB | 52.11 dB | 0.9986 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ② | Q8_0 | Q6_K | full-layer | 28.02 秒 | 1.868 秒 | 2.14 | — | 6,975 MiB | 25,933 MiB | 49.35 dB | 0.9983 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | ③ | Q6_K | Q6_K | full-layer | 28.17 秒 | 1.873 秒 | 2.13 | — | 6,875 MiB | 24,921 MiB | 45.35 dB | 0.9968 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | Q5_K_M | BF16 | full-layer | 21.14 秒 | 1.88 秒 | 2.84 | — | 8,395 MiB | 31,281 MiB | 41.83 dB | 0.9954 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・balance ①・balance ② | Q8_0 | Q5_K_M | full-layer | 27.85 秒 | 1.87 秒 | 2.15 | — | 6,933 MiB | 23,540 MiB | 46.51 dB | 0.9976 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ① | Q6_K | Q5_K_M | full-layer | 28.25 秒 | 1.88 秒 | 2.12 | — | 6,833 MiB | 22,638 MiB | 43.52 dB | 0.9966 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | Q4_K_M | BF16 | full-layer | 21.09 秒 | 1.875 秒 | 2.85 | — | 8,385 MiB | 32,472 MiB | 37.39 dB | 0.992 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ①・③ | Q5_K_M | Q5_K_M | full-layer | 28.17 秒 | 1.897 秒 | 2.13 | — | 6,985 MiB | 21,386 MiB | 41.26 dB | 0.9954 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | IQ4_XS | BF16 | full-layer | 21.07 秒 | 1.86 秒 | 2.85 | — | 8,159 MiB | 30,503 MiB | 36.45 dB | 0.9897 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ① | Q4_K_M | Q5_K_M | full-layer | 28.04 秒 | 1.89 秒 | 2.14 | — | 6,961 MiB | 23,089 MiB | 37.36 dB | 0.992 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・balance ② | Q8_0 | IQ4_XS | full-layer | 20.86 秒 | 1.87 秒 | 2.88 | — | 6,897 MiB | 21,679 MiB | 42.75 dB | 0.9966 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・balance ② | Q8_0 | IQ3_S | full-layer | 20.91 秒 | 1.87 秒 | 2.87 | — | 6,857 MiB | 19,784 MiB | 42.77 dB | 0.9969 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・balance ② | Q8_0 | Q4_K_M | full-layer | 26.36 秒 | 1.87 秒 | 2.28 | — | 6,897 MiB | 21,767 MiB | 38.4 dB | 0.9942 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ① | IQ4_XS | Q5_K_M | full-layer | 28.02 秒 | 1.865 秒 | 2.14 | — | 6,727 MiB | 21,892 MiB | 36.52 dB | 0.9894 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・balance ② | Q8_0 | IQ3_XXS | full-layer | 20.84 秒 | 1.87 秒 | 2.88 | — | 6,633 MiB | 19,773 MiB | 39.15 dB | 0.995 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | ③ | Q4_K_M | Q4_K_M | full-layer | 26.77 秒 | 1.905 秒 | 2.24 | — | 6,925 MiB | 21,194 MiB | 35.54 dB | 0.9902 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | IQ3_S | BF16 | full-layer | 21.62 秒 | 1.87 秒 | 2.77 | — | 8,331 MiB | 28,291 MiB | 30.41 dB | 0.9668 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | ③ | IQ4_XS | IQ4_XS | full-layer | 20.76 秒 | 1.86 秒 | 2.89 | — | 6,669 MiB | 20,062 MiB | 36.28 dB | 0.9896 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・balance ② | Q8_0 | IQ2_XS | full-layer | 21.08 秒 | 1.88 秒 | 2.85 | — | 6,823 MiB | 18,743 MiB | 30.13 dB | 0.967 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ②・balance ② | Q8_0 | IQ2_S | full-layer | 20.88 秒 | 1.87 秒 | 2.87 | — | 6,613 MiB | 17,354 MiB | 28.71 dB | 0.9713 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ① | IQ3_S | Q5_K_M | full-layer | 28.32 秒 | 1.87 秒 | 2.12 | — | 6,899 MiB | 19,820 MiB | 30.0 dB | 0.9657 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | IQ3_XXS | BF16 | full-layer | 20.98 秒 | 1.85 秒 | 2.86 | — | 8,127 MiB | 28,831 MiB | 29.72 dB | 0.9742 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | ③ | IQ3_S | IQ3_S | full-layer | 21.39 秒 | 1.87 秒 | 2.8 | — | 6,701 MiB | 16,068 MiB | 30.87 dB | 0.9671 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ① | IQ3_XXS | Q5_K_M | full-layer | 27.72 秒 | 1.858 秒 | 2.16 | — | 6,695 MiB | 19,484 MiB | 29.67 dB | 0.9736 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | ③ | IQ3_XXS | IQ3_XXS | full-layer | 20.7 秒 | 1.86 秒 | 2.9 | — | 6,341 MiB | 13,243 MiB | 30.32 dB | 0.9741 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | IQ2_S | BF16 | full-layer | 21.05 秒 | 1.855 秒 | 2.85 | — | 8,115 MiB | 29,359 MiB | 24.23 dB | 0.9283 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | accuracy ① | IQ2_XS | BF16 | full-layer | 21.02 秒 | 1.85 秒 | 2.85 | — | 8,105 MiB | 26,661 MiB | 22.84 dB | 0.9055 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ① | IQ2_S | Q5_K_M | full-layer | 27.78 秒 | 1.865 秒 | 2.16 | — | 6,683 MiB | 19,660 MiB | 24.08 dB | 0.9276 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | balance ① | IQ2_XS | Q5_K_M | full-layer | 27.71 秒 | 1.86 秒 | 2.16 | — | 6,673 MiB | 17,221 MiB | 22.41 dB | 0.9018 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | ③ | IQ2_XS | IQ2_XS | full-layer | 20.78 秒 | 1.86 秒 | 2.89 | — | 6,331 MiB | 12,472 MiB | 22.46 dB | 0.8889 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-unlock | ③ | IQ2_S | IQ2_S | full-layer | 20.77 秒 | 1.865 秒 | 2.89 | — | 6,297 MiB | 11,997 MiB | 22.59 dB | 0.91 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ3_S | IQ3_S | full-layer | 47.6 秒 | 4.32 秒 | 1.26 | — | 6,673 MiB | 16,070 MiB | 基準 | 基準 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ3_S | IQ2_XS | full-layer | 47.57 秒 | 4.312 秒 | 1.26 | — | 6,637 MiB | 14,925 MiB | 32.94 dB | 0.9745 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ3_XXS | IQ3_XXS | full-layer | 47.65 秒 | 4.36 秒 | 1.26 | — | 6,313 MiB | 13,285 MiB | 29.8 dB | 0.9653 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ3_XXS | IQ2_XS | full-layer | 46.98 秒 | 4.36 秒 | 1.28 | — | 6,361 MiB | 14,542 MiB | 29.34 dB | 0.9603 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ2_XS | IQ4_XS | full-layer | 46.95 秒 | 4.37 秒 | 1.28 | — | 6,575 MiB | 15,080 MiB | 23.82 dB | 0.9151 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ2_XS | IQ3_S | full-layer | 46.98 秒 | 4.37 秒 | 1.28 | — | 6,515 MiB | 13,523 MiB | 24.12 dB | 0.9155 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ2_XS | IQ3_XXS | full-layer | 46.88 秒 | 4.37 秒 | 1.28 | — | 6,283 MiB | 13,231 MiB | 23.59 dB | 0.9119 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ2_S | IQ2_XS | full-layer | 47.08 秒 | 4.38 秒 | 1.27 | — | 6,325 MiB | 14,686 MiB | 25.88 dB | 0.936 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | ③・試し | IQ2_XS | IQ2_XS | full-layer | 46.95 秒 | 4.36 秒 | 1.28 | — | 6,303 MiB | 12,440 MiB | 23.94 dB | 0.9067 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ2_S | IQ2_S | full-layer | 46.95 秒 | 4.375 秒 | 1.28 | — | 6,269 MiB | 13,513 MiB | 24.99 dB | 0.936 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 試し | IQ2_XS | IQ2_S | full-layer | 46.89 秒 | 4.37 秒 | 1.28 | — | 6,255 MiB | 10,987 MiB | 20.63 dB | 0.897 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | 試し | IQ3_S | IQ3_S | full-layer | 30.84 秒 | 2.685 秒 | 1.95 | — | 6,649 MiB | 16,084 MiB | 基準 | 基準 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | 試し | IQ3_S | IQ2_XS | full-layer | 30.63 秒 | 2.652 秒 | 1.96 | — | 6,637 MiB | 14,949 MiB | 32.94 dB | 0.9745 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | 試し | IQ3_XXS | IQ3_XXS | full-layer | 29.68 秒 | 2.645 秒 | 2.02 | — | 6,313 MiB | 13,291 MiB | 29.8 dB | 0.9653 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | 試し | IQ3_XXS | IQ2_XS | full-layer | 29.8 秒 | 2.645 秒 | 2.01 | — | 6,361 MiB | 14,594 MiB | 29.34 dB | 0.9603 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | 試し | IQ2_XS | IQ4_XS | full-layer | 29.77 秒 | 2.64 秒 | 2.02 | — | 6,575 MiB | 15,454 MiB | 23.82 dB | 0.9151 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | accuracy ①・accuracy ②・試し | IQ2_XS | IQ3_S | full-layer | 29.8 秒 | 2.643 秒 | 2.01 | — | 6,515 MiB | 13,545 MiB | 24.12 dB | 0.9155 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | accuracy ②・試し | IQ2_XS | IQ3_XXS | full-layer | 29.66 秒 | 2.638 秒 | 2.02 | — | 6,283 MiB | 13,466 MiB | 23.59 dB | 0.9119 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | 試し | IQ2_S | IQ2_XS | full-layer | 29.87 秒 | 2.645 秒 | 2.01 | — | 6,325 MiB | 14,622 MiB | 25.88 dB | 0.936 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | accuracy ②・③・試し | IQ2_XS | IQ2_XS | full-layer | 29.76 秒 | 2.638 秒 | 2.02 | — | 6,303 MiB | 12,475 MiB | 23.94 dB | 0.9067 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | 試し | IQ2_S | IQ2_S | full-layer | 29.75 秒 | 2.645 秒 | 2.02 | — | 6,269 MiB | 13,776 MiB | 24.99 dB | 0.936 | 0/4 |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock | accuracy ②・試し | IQ2_XS | IQ2_S | full-layer | 29.67 秒 | 2.638 秒 | 2.02 | — | 6,255 MiB | 10,583 MiB | 20.63 dB | 0.897 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ①・accuracy ②・③ | BF16 | BF16 | full-layer | 12.42 秒 | 1.045 秒 | 4.83 | — | 8,603 MiB | 38,517 MiB | 基準 | 基準 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q8_0 | BF16 | full-layer | 13.42 秒 | 1.225 秒 | 4.47 | — | 8,405 MiB | 33,552 MiB | 50.14 dB | 0.9976 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q6_K | BF16 | full-layer | 13.55 秒 | 1.24 秒 | 4.43 | — | 8,355 MiB | 32,542 MiB | 45.52 dB | 0.9953 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | Q8_0 | full-layer | 15.03 秒 | 1.105 秒 | 3.99 | — | 7,683 MiB | 30,603 MiB | 49.3 dB | 0.9976 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ①・balance ②・③ | Q8_0 | Q8_0 | full-layer | 15.57 秒 | 1.25 秒 | 3.85 | — | 7,335 MiB | 25,482 MiB | 49.82 dB | 0.9974 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | Q6_K | Q8_0 | full-layer | 15.51 秒 | 1.245 秒 | 3.87 | — | 7,259 MiB | 24,442 MiB | 44.58 dB | 0.9947 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | Q6_K | full-layer | 15.8 秒 | 1.12 秒 | 3.8 | — | 7,451 MiB | 29,744 MiB | 45.43 dB | 0.9955 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | Q6_K | full-layer | 16.23 秒 | 1.245 秒 | 3.7 | — | 7,103 MiB | 24,565 MiB | 47.44 dB | 0.9962 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | Q6_K | Q6_K | full-layer | 16.24 秒 | 1.25 秒 | 3.69 | — | 7,003 MiB | 24,597 MiB | 43.18 dB | 0.9939 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | Q5_K_M | full-layer | 15.62 秒 | 1.12 秒 | 3.84 | — | 7,409 MiB | 28,102 MiB | 45.64 dB | 0.9961 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q5_K_M | BF16 | full-layer | 13.48 秒 | 1.25 秒 | 4.45 | — | 8,455 MiB | 31,190 MiB | 42.24 dB | 0.9932 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | Q5_K_M | full-layer | 16.08 秒 | 1.25 秒 | 3.73 | — | 7,061 MiB | 22,773 MiB | 45.89 dB | 0.9959 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | Q5_K_M | Q8_0 | full-layer | 15.47 秒 | 1.25 秒 | 3.88 | — | 7,359 MiB | 21,161 MiB | 41.94 dB | 0.9928 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | Q4_K_M | BF16 | full-layer | 13.46 秒 | 1.24 秒 | 4.46 | — | 8,447 MiB | 28,306 MiB | 38.71 dB | 0.9901 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | Q4_K_M | Q8_0 | full-layer | 15.42 秒 | 1.25 秒 | 3.89 | — | 7,351 MiB | 25,038 MiB | 38.19 dB | 0.9899 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | Q5_K_M | Q5_K_M | full-layer | 15.98 秒 | 1.25 秒 | 3.75 | — | 7,045 MiB | 18,746 MiB | 40.96 dB | 0.9923 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ4_XS | BF16 | full-layer | 13.45 秒 | 1.225 秒 | 4.46 | — | 8,287 MiB | 31,880 MiB | 38.09 dB | 0.9883 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ4_XS | full-layer | 13.2 秒 | 1.115 秒 | 4.55 | — | 7,343 MiB | 26,344 MiB | 43.79 dB | 0.9951 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ4_XS | full-layer | 13.62 秒 | 1.242 秒 | 4.41 | — | 6,935 MiB | 21,096 MiB | 42.81 dB | 0.9946 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ4_XS | Q8_0 | full-layer | 15.43 秒 | 1.24 秒 | 3.89 | — | 7,191 MiB | 23,854 MiB | 38.0 dB | 0.9881 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ3_S | full-layer | 13.26 秒 | 1.12 秒 | 4.52 | — | 7,303 MiB | 24,717 MiB | 40.64 dB | 0.9923 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ3_S | full-layer | 13.68 秒 | 1.25 秒 | 4.39 | — | 6,895 MiB | 19,681 MiB | 40.61 dB | 0.9921 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | Q4_K_M | full-layer | 15.16 秒 | 1.12 秒 | 3.96 | — | 7,373 MiB | 26,349 MiB | 40.8 dB | 0.9929 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | Q4_K_M | full-layer | 15.61 秒 | 1.25 秒 | 3.84 | — | 7,025 MiB | 21,223 MiB | 40.49 dB | 0.9926 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ3_XXS | full-layer | 13.18 秒 | 1.118 秒 | 4.55 | — | 7,209 MiB | 24,646 MiB | 40.34 dB | 0.9918 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ3_XXS | full-layer | 13.62 秒 | 1.25 秒 | 4.41 | — | 6,801 MiB | 19,376 MiB | 40.83 dB | 0.9917 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | Q4_K_M | Q4_K_M | full-layer | 15.46 秒 | 1.25 秒 | 3.88 | — | 6,987 MiB | 20,496 MiB | 37.06 dB | 0.9881 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ3_S | BF16 | full-layer | 13.56 秒 | 1.205 秒 | 4.42 | — | 8,417 MiB | 29,824 MiB | 32.7 dB | 0.9737 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ4_XS | IQ4_XS | full-layer | 13.54 秒 | 1.23 秒 | 4.43 | — | 6,707 MiB | 19,591 MiB | 37.55 dB | 0.9885 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ3_S | Q8_0 | full-layer | 15.56 秒 | 1.22 秒 | 3.86 | — | 7,321 MiB | 21,920 MiB | 32.73 dB | 0.9737 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ2_XS | full-layer | 13.19 秒 | 1.115 秒 | 4.55 | — | 7,595 MiB | 22,785 MiB | 33.84 dB | 0.9765 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ2_XS | full-layer | 13.58 秒 | 1.242 秒 | 4.42 | — | 6,991 MiB | 17,836 MiB | 33.66 dB | 0.976 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ② | BF16 | IQ2_S | full-layer | 13.19 秒 | 1.118 秒 | 4.55 | — | 7,189 MiB | 22,320 MiB | 33.2 dB | 0.9798 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ② | Q8_0 | IQ2_S | full-layer | 13.61 秒 | 1.25 秒 | 4.41 | — | 6,781 MiB | 17,049 MiB | 32.99 dB | 0.9794 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ3_XXS | BF16 | te-layer | 13.39 秒 | 1.235 秒 | 4.48 | — | 10,945 MiB | 25,359 MiB | 31.53 dB | 0.9732 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ3_XXS | Q8_0 | te-layer | 15.32 秒 | 1.235 秒 | 3.92 | — | 9,851 MiB | 15,498 MiB | 31.47 dB | 0.9732 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ3_S | IQ3_S | full-layer | 13.66 秒 | 1.212 秒 | 4.39 | — | 6,841 MiB | 15,772 MiB | 31.93 dB | 0.9725 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ3_XXS | IQ3_XXS | te-layer | 13.38 秒 | 1.235 秒 | 4.49 | — | 9,193 MiB | 11,224 MiB | 31.7 dB | 0.9723 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ2_S | BF16 | te-layer | 13.37 秒 | 1.23 秒 | 4.49 | — | 10,433 MiB | 25,279 MiB | 25.06 dB | 0.9215 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | accuracy ① | IQ2_XS | BF16 | te-layer | 13.33 秒 | 1.228 秒 | 4.5 | — | 10,059 MiB | 24,976 MiB | 22.12 dB | 0.8902 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ2_S | Q8_0 | te-layer | 15.34 秒 | 1.24 秒 | 3.91 | — | 9,339 MiB | 17,562 MiB | 24.98 dB | 0.921 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | balance ① | IQ2_XS | Q8_0 | te-layer | 15.28 秒 | 1.225 秒 | 3.93 | — | 8,965 MiB | 15,418 MiB | 22.08 dB | 0.8893 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ2_XS | IQ2_XS | te-layer | 13.37 秒 | 1.225 秒 | 4.49 | — | 8,375 MiB | 9,007 MiB | 22.19 dB | 0.8866 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | ③ | IQ2_S | IQ2_S | te-layer | 13.34 秒 | 1.228 秒 | 4.5 | — | 8,661 MiB | 9,051 MiB | 22.68 dB | 0.9098 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・accuracy ②・balance ①・balance ②・③ | BF16 | BF16 | none | 7.89 秒 | 0.726 秒 | 7.61 | — | 34,344 MiB | 2,835 MiB | 基準 | 基準 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q8_0 | BF16 | none | 8.18 秒 | 0.758 秒 | 7.33 | — | 28,648 MiB | 2,342 MiB | 50.21 dB | 0.9974 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q6_K | BF16 | none | 8.44 秒 | 0.786 秒 | 7.11 | — | 27,124 MiB | 2,153 MiB | 43.61 dB | 0.9943 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q8_0 | none | 9.98 秒 | 0.735 秒 | 6.01 | — | 27,680 MiB | 3,683 MiB | 49.49 dB | 0.9978 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q8_0 | Q8_0 | none | 10.21 秒 | 0.758 秒 | 5.88 | — | 21,984 MiB | 3,687 MiB | 47.05 dB | 0.9969 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q6_K | none | 8.72 秒 | 0.734 秒 | 6.88 | — | 25,956 MiB | 3,684 MiB | 45.49 dB | 0.9963 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q6_K | Q6_K | none | 9.21 秒 | 0.787 秒 | 6.52 | — | 18,604 MiB | 3,687 MiB | 42.44 dB | 0.9931 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q5_K_M | none | 8.47 秒 | 0.734 秒 | 7.08 | — | 25,250 MiB | 2,982 MiB | 45.84 dB | 0.9965 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q5_K_M | BF16 | none | 8.5 秒 | 0.794 秒 | 7.06 | — | 26,514 MiB | 2,168 MiB | 40.14 dB | 0.9913 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | Q4_K_M | BF16 | none | 8.46 秒 | 0.787 秒 | 7.09 | — | 26,050 MiB | 2,176 MiB | 38.07 dB | 0.9881 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q5_K_M | Q5_K_M | none | 9.01 秒 | 0.794 秒 | 6.66 | — | 17,290 MiB | 3,123 MiB | 40.05 dB | 0.991 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ4_XS | BF16 | none | 8.3 秒 | 0.774 秒 | 7.23 | — | 25,126 MiB | 2,333 MiB | 36.24 dB | 0.9847 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ4_XS | none | 8.07 秒 | 0.734 秒 | 7.43 | — | 23,906 MiB | 3,640 MiB | 43.44 dB | 0.9945 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_S | none | 8.09 秒 | 0.735 秒 | 7.41 | — | 23,276 MiB | 2,184 MiB | 39.25 dB | 0.9922 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | Q4_K_M | none | 8.41 秒 | 0.734 秒 | 7.14 | — | 24,550 MiB | 3,768 MiB | 39.45 dB | 0.9916 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 8.07 秒 | 0.735 秒 | 7.44 | — | 22,892 MiB | 2,187 MiB | 40.64 dB | 0.9928 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | Q4_K_M | Q4_K_M | none | 8.93 秒 | 0.789 秒 | 6.72 | — | 16,126 MiB | 3,717 MiB | 35.03 dB | 0.9826 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ3_S | BF16 | none | 8.48 秒 | 0.794 秒 | 7.07 | — | 24,870 MiB | 2,333 MiB | 32.16 dB | 0.9712 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ4_XS | IQ4_XS | none | 8.43 秒 | 0.775 秒 | 7.12 | — | 14,762 MiB | 2,805 MiB | 36.43 dB | 0.9855 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_XS | none | 8.07 秒 | 0.735 秒 | 7.44 | — | 22,184 MiB | 3,691 MiB | 32.23 dB | 0.9635 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_S | none | 8.06 秒 | 0.734 秒 | 7.44 | — | 22,288 MiB | 2,176 MiB | 32.42 dB | 0.9705 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ3_XXS | BF16 | none | 8.42 秒 | 0.787 秒 | 7.12 | — | 24,552 MiB | 2,341 MiB | 31.78 dB | 0.9738 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ3_S | IQ3_S | none | 8.62 秒 | 0.794 秒 | 6.96 | — | 13,710 MiB | 2,191 MiB | 31.07 dB | 0.9697 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ3_XXS | IQ3_XXS | none | 8.54 秒 | 0.787 秒 | 7.03 | — | 12,980 MiB | 2,193 MiB | 31.56 dB | 0.9723 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ2_S | BF16 | none | 8.34 秒 | 0.778 秒 | 7.19 | — | 23,956 MiB | 2,357 MiB | 25.32 dB | 0.923 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | accuracy ①・balance ① | IQ2_XS | BF16 | none | 8.36 秒 | 0.781 秒 | 7.17 | — | 23,414 MiB | 2,135 MiB | 23.22 dB | 0.8908 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ2_XS | IQ2_XS | none | 8.49 秒 | 0.781 秒 | 7.07 | — | 11,324 MiB | 3,686 MiB | 23.04 dB | 0.888 | 0/4 |
| ryzen-9-7950x_ddr5-5200-64GiB_rtx-a6000-48GiB_CU129 | ③ | IQ2_S | IQ2_S | none | 8.45 秒 | 0.78 秒 | 7.1 | — | 11,780 MiB | 2,233 MiB | 24.27 dB | 0.9131 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・accuracy ②・balance ①・balance ②・③ | BF16 | BF16 | none | 3.57 秒 | 0.325 秒 | 16.82 | — | 35,839 MiB | 2,963 MiB | 基準 | 基準 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q8_0 | BF16 | none | 3.77 秒 | 0.346 秒 | 15.9 | — | 30,783 MiB | 2,980 MiB | 51.14 dB | 0.9977 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q6_K | BF16 | none | 3.9 秒 | 0.359 秒 | 15.4 | — | 28,807 MiB | 2,974 MiB | 45.87 dB | 0.9951 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q8_0 | none | 3.96 秒 | 0.329 秒 | 15.13 | — | 29,173 MiB | 2,438 MiB | 50.48 dB | 0.9975 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q8_0 | Q8_0 | none | 4.16 秒 | 0.349 秒 | 14.42 | — | 24,125 MiB | 3,819 MiB | 50.96 dB | 0.9974 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q6_K | none | 4.06 秒 | 0.332 秒 | 14.79 | — | 27,329 MiB | 2,474 MiB | 46.27 dB | 0.9967 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q6_K | Q6_K | none | 4.33 秒 | 0.36 秒 | 13.87 | — | 20,287 MiB | 3,309 MiB | 42.19 dB | 0.9939 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q5_K_M | none | 3.91 秒 | 0.332 秒 | 15.36 | — | 26,625 MiB | 2,433 MiB | 45.47 dB | 0.9964 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q5_K_M | BF16 | none | 3.9 秒 | 0.36 秒 | 15.37 | — | 28,195 MiB | 2,456 MiB | 43.25 dB | 0.9935 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | Q4_K_M | BF16 | none | 3.87 秒 | 0.357 秒 | 15.49 | — | 27,731 MiB | 2,981 MiB | 38.2 dB | 0.9606 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q5_K_M | Q5_K_M | none | 4.16 秒 | 0.36 秒 | 14.42 | — | 18,971 MiB | 2,482 MiB | 41.05 dB | 0.9928 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ4_XS | BF16 | none | 3.83 秒 | 0.355 秒 | 15.67 | — | 27,171 MiB | 2,974 MiB | 37.53 dB | 0.9867 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ4_XS | none | 3.7 秒 | 0.332 秒 | 16.22 | — | 25,323 MiB | 3,749 MiB | 45.26 dB | 0.9958 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_S | none | 3.72 秒 | 0.332 秒 | 16.14 | — | 24,631 MiB | 2,438 MiB | 39.06 dB | 0.9918 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | Q4_K_M | none | 3.91 秒 | 0.332 秒 | 15.36 | — | 25,915 MiB | 2,492 MiB | 39.12 dB | 0.9919 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 3.7 秒 | 0.332 秒 | 16.22 | — | 24,181 MiB | 2,469 MiB | 39.62 dB | 0.9919 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | Q4_K_M | Q4_K_M | none | 4.13 秒 | 0.358 秒 | 14.51 | — | 17,807 MiB | 2,552 MiB | 34.69 dB | 0.9592 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ3_S | BF16 | none | 3.9 秒 | 0.363 秒 | 15.38 | — | 26,589 MiB | 2,975 MiB | 31.86 dB | 0.9726 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ4_XS | IQ4_XS | none | 3.88 秒 | 0.351 秒 | 15.48 | — | 16,279 MiB | 3,847 MiB | 37.36 dB | 0.9879 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_XS | none | 3.7 秒 | 0.332 秒 | 16.22 | — | 23,601 MiB | 2,472 MiB | 33.8 dB | 0.9561 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ②・balance ② | BF16 | IQ2_S | none | 3.69 秒 | 0.332 秒 | 16.26 | — | 23,705 MiB | 2,460 MiB | 31.8 dB | 0.9719 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ3_XXS | BF16 | none | 3.88 秒 | 0.36 秒 | 15.47 | — | 26,267 MiB | 2,966 MiB | 31.84 dB | 0.9709 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ3_S | IQ3_S | none | 3.97 秒 | 0.363 秒 | 15.12 | — | 15,529 MiB | 3,246 MiB | 32.12 dB | 0.9735 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ3_XXS | IQ3_XXS | none | 3.93 秒 | 0.358 秒 | 15.26 | — | 14,865 MiB | 2,460 MiB | 32.28 dB | 0.9711 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ2_S | BF16 | none | 3.85 秒 | 0.357 秒 | 15.6 | — | 25,671 MiB | 2,972 MiB | 25.33 dB | 0.9247 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | accuracy ①・balance ① | IQ2_XS | BF16 | none | 3.87 秒 | 0.358 秒 | 15.52 | — | 25,071 MiB | 2,976 MiB | 23.51 dB | 0.893 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ2_XS | IQ2_XS | none | 3.91 秒 | 0.354 秒 | 15.35 | — | 12,871 MiB | 2,488 MiB | 23.01 dB | 0.8866 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129 | ③ | IQ2_S | IQ2_S | none | 3.9 秒 | 0.353 秒 | 15.39 | — | 13,665 MiB | 2,470 MiB | 23.82 dB | 0.9145 | 0/4 |

## MiniMax-H3-Image

`bench/run.sh --model-type minimax` で測った結果。PSNR・SSIM は端末の中の基準の組と比べた値で、上流の BF16 と比べた値は各端末の所見にある。

### TE の残層なし

TE の残層（`text_encoder_tail/`）を読み込まずに測った結果（#95）。説明文・翻訳は使えない状態。

#### 端末

| 端末 | 日付 | GPU | CPU | RAM | ドライバ | 詳細 |
|---|---|---|---|---|---|---|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 20261117 | RTX 3060 12 GiB | 11th Gen Intel(R) Core(TM) i5-11400F @ 2.60GHz | DDR4-3200・48 GiB（4 枚、OS から 46.9 GiB） | 620.70.06 | [summary](../bench/results/i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-20261117/summary.md)・[所見](../bench/results/i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-20261117/notes.md) |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | 20261118 | RTX 3050 8 GiB | Intel(R) Core(TM) i7-8700 CPU @ 3.20GHz | DDR4-2666・20 GiB（2 枚、OS から 19.4 GiB） | 620.70.06 | [summary](../bench/results/i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-20261118/summary.md)・[所見](../bench/results/i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-20261118/notes.md) |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 20261118 | RTX 4090 Laptop GPU 16 GiB | Intel(R) Core(TM) i9-14900HX | DDR5-4800・64 GiB（2 枚、OS から 62.5 GiB） | 580.95.05 | [summary](../bench/results/i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130-20261118/summary.md)・[所見](../bench/results/i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130-20261118/notes.md) |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | 20261118 | RTX PRO 6000 Blackwell Max-Q 96 GiB（2 枚のうち 1 枚を使用） | AMD Ryzen Threadripper PRO 7975WX 32-Cores | DDR5-5200・512 GiB（4 枚、OS から 503.2 GiB） | 620.70.06 | [summary](../bench/results/ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-20261118/summary.md)・[所見](../bench/results/ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-20261118/notes.md) |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 20261118 | RTX PRO 6000 Blackwell Max-Q 96 GiB（2 枚のうち 1 枚を使用） | AMD Ryzen Threadripper PRO 7975WX 32-Cores | DDR5-5200・512 GiB（4 枚、OS から 503.2 GiB） | 620.70.06 | [summary](../bench/results/ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer-20261118/summary.md)・[所見](../bench/results/ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer-20261118/notes.md) |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-te-layer-80G | 20261118 | RTX PRO 6000 Blackwell Max-Q 96 GiB（2 枚のうち 1 枚を使用） | AMD Ryzen Threadripper PRO 7975WX 32-Cores | DDR5-5200・512 GiB（4 枚、OS から 503.2 GiB） | 620.70.06 | [summary](../bench/results/ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-te-layer-80G-20261118/summary.md)・[所見](../bench/results/ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-te-layer-80G-20261118/notes.md) |

#### 起動しなかった組

ロード中の RAM は計測のジョブの中の値（上限は各端末の summary にある）。見積もりは `scripts/autoconfig.py` の RAM の見積もり。

| 端末 | DiT | TE | オフロード | 結果 | ロード中の RAM ピーク | 見積もりの RAM |
|---|---|---|---|---|---:|---:|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | Q6_K | Q4_K_M | full-layer | 起動中に終了（658.3 秒） | 41,779 MiB | 45.9 GiB |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | IQ3_S | IQ3_S | te-layer | 起動中に終了（122.1 秒） | 32,237 MiB | 20.7 GiB |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | IQ3_S | Q4_K_M | te-layer | 起動中に終了（132.1 秒） | 33,306 MiB | 24.5 GiB |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130 | IQ3_S | IQ3_S | full-layer | ロードが終わらない（902.2 秒） | 13,271 MiB | 34.9 GiB |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | BF16 | Q8_0 | te-layer | 起動中に終了（60.2 秒） | 48,967 MiB | 35.0 GiB |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | Q8_0 | Q8_0 | te-layer | 起動中に終了（64.1 秒） | 48,926 MiB | 35.0 GiB |

#### 基準の組

①②の固定する側（setup.sh がそのモードで選ぶ組）。予算は計測のジョブのメモリ上限を総容量の代わりにして決める。

| 端末 | モード | 予算 | 基準の組 |
|---|---|---|---|
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy | RAM 43.2 GiB（メモリ上限 47.0 GiB の 92%）・VRAM 92.7 GiB（総容量 95.6 GiB の 97%） | DiT BF16 × TE Q8_0・none |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | balance | RAM 28.2 GiB（メモリ上限 47.0 GiB の 60%）・VRAM 92.7 GiB（総容量 95.6 GiB の 97%） | DiT BF16 × TE Q8_0・none |

#### text-to-image（6 ステップ・CFG なし）

集合: ① は TE を基準の組に固定して DiT を替えたもの、② は DiT を固定して TE を替えたもの（モードごと）、③ は DiT と TE が同じ量子化の組、試しは予算によらず指定した組（予算外の試し測り）。PSNR・SSIM は、端末ごとに推定の画質が最も高い組（「基準」。BF16 × BF16 が測れればそれ）と比べた値で、端末をまたいでは比べない。

| 端末 | 集合 | DiT | TE | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | Q6_K | IQ3_S | full-layer | 48.5 秒 | 7.46 秒 | 1.24 | 226.4 秒 | 6,657 MiB | 38,644 MiB | 基準 | 基準 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | Q4_K_M | IQ3_S | full-layer | 48.46 秒 | 7.45 秒 | 1.24 | 223.4 秒 | 6,359 MiB | 35,212 MiB | 20.43 dB | 0.7939 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | Q4_K_M | Q4_K_M | full-layer | 48.8 秒 | 7.423 秒 | 1.23 | 231.7 秒 | 6,773 MiB | 39,487 MiB | 19.07 dB | 0.7662 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | IQ3_S | IQ3_S | full-layer | 49.83 秒 | 7.68 秒 | 1.2 | 190.6 秒 | 6,523 MiB | 33,970 MiB | 16.91 dB | 0.6684 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | Q6_K | IQ3_S | full-layer | 19.34 秒 | 2.971 秒 | 3.1 | 94.1 秒 | 7,071 MiB | 40,044 MiB | 基準 | 基準 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | Q4_K_M | IQ3_S | full-layer | 19.98 秒 | 3.076 秒 | 3.0 | 93.6 秒 | 6,785 MiB | 35,837 MiB | 20.11 dB | 0.7841 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | Q4_K_M | Q4_K_M | full-layer | 20.12 秒 | 3.059 秒 | 2.98 | 94.8 秒 | 7,201 MiB | 39,480 MiB | 18.88 dB | 0.7649 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | IQ3_S | IQ3_S | full-layer | 20.32 秒 | 3.129 秒 | 2.95 | 94.0 秒 | 6,691 MiB | 34,092 MiB | 16.89 dB | 0.6687 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・accuracy ②・balance ①・balance ② | BF16 | Q8_0 | none | 4.83 秒 | 0.619 秒 | 12.42 | 72.0 秒 | 70,383 MiB | 4,375 MiB | 基準 | 基準 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | Q6_K | none | 4.97 秒 | 0.637 秒 | 12.07 | 64.0 秒 | 64,639 MiB | 4,379 MiB | 25.12 dB | 0.8912 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ①・③ | Q8_0 | Q8_0 | none | 5.39 秒 | 0.706 秒 | 11.14 | 63.5 秒 | 55,687 MiB | 2,489 MiB | 25.08 dB | 0.8803 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | Q5_K_M | none | 4.99 秒 | 0.639 秒 | 12.02 | 60.1 秒 | 62,001 MiB | 4,251 MiB | 23.89 dB | 0.876 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ4_XS | none | 4.98 秒 | 0.639 秒 | 12.05 | 64.1 秒 | 59,483 MiB | 4,314 MiB | 22.97 dB | 0.8529 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | Q6_K | Q8_0 | none | 5.43 秒 | 0.713 秒 | 11.06 | 58.5 秒 | 49,727 MiB | 4,360 MiB | 23.15 dB | 0.8672 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | Q6_K | Q6_K | none | 5.42 秒 | 0.713 秒 | 11.06 | 56.5 秒 | 44,989 MiB | 2,512 MiB | 23.74 dB | 0.8774 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ3_S | none | 5.01 秒 | 0.639 秒 | 11.98 | 61.1 秒 | 56,539 MiB | 4,371 MiB | 22.63 dB | 0.8589 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | Q4_K_M | none | 4.97 秒 | 0.638 秒 | 12.06 | 61.1 秒 | 59,599 MiB | 3,635 MiB | 21.83 dB | 0.8396 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 4.98 秒 | 0.639 秒 | 12.04 | 63.1 秒 | 54,939 MiB | 2,490 MiB | 20.39 dB | 0.8062 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | Q5_K_M | Q8_0 | none | 5.42 秒 | 0.711 秒 | 11.08 | 52.5 秒 | 47,857 MiB | 4,358 MiB | 21.94 dB | 0.845 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | Q5_K_M | Q5_K_M | none | 5.43 秒 | 0.713 秒 | 11.05 | 50.5 秒 | 38,593 MiB | 4,251 MiB | 21.07 dB | 0.8363 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | Q4_K_M | Q8_0 | none | 5.41 秒 | 0.711 秒 | 11.08 | 53.5 秒 | 45,623 MiB | 2,486 MiB | 19.52 dB | 0.7861 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ4_XS | Q8_0 | none | 5.43 秒 | 0.713 秒 | 11.05 | 50.5 秒 | 43,735 MiB | 4,359 MiB | 19.18 dB | 0.7604 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | Q4_K_M | Q4_K_M | none | 5.43 秒 | 0.713 秒 | 11.05 | 50.5 秒 | 34,151 MiB | 3,834 MiB | 19.06 dB | 0.7732 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ4_XS | IQ4_XS | none | 5.43 秒 | 0.713 秒 | 11.05 | 48.5 秒 | 31,423 MiB | 4,316 MiB | 18.91 dB | 0.7667 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ2_S | none | 4.98 秒 | 0.639 秒 | 12.05 | 63.1 秒 | 53,151 MiB | 2,520 MiB | 19.66 dB | 0.7969 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ2_XS | none | 4.99 秒 | 0.639 秒 | 12.03 | 56.0 秒 | 52,719 MiB | 2,513 MiB | 18.9 dB | 0.7665 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ3_S | Q8_0 | none | 5.56 秒 | 0.72 秒 | 10.79 | 49.6 秒 | 41,843 MiB | 4,360 MiB | 16.33 dB | 0.6651 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ3_XXS | Q8_0 | none | 5.42 秒 | 0.712 秒 | 11.07 | 48.5 秒 | 41,095 MiB | 2,488 MiB | 14.73 dB | 0.5542 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ3_S | IQ3_S | none | 5.58 秒 | 0.719 秒 | 10.75 | 52.6 秒 | 26,915 MiB | 2,488 MiB | 16.83 dB | 0.6648 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ3_XXS | IQ3_XXS | none | 5.42 秒 | 0.711 秒 | 11.08 | 48.5 秒 | 25,149 MiB | 2,502 MiB | 14.61 dB | 0.5522 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ2_S | Q8_0 | none | 5.41 秒 | 0.71 秒 | 11.1 | 48.5 秒 | 39,275 MiB | 4,360 MiB | 14.22 dB | 0.4962 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ2_XS | Q8_0 | none | 5.41 秒 | 0.71 秒 | 11.1 | 48.5 秒 | 38,651 MiB | 2,488 MiB | 13.15 dB | 0.4277 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ2_S | IQ2_S | none | 5.41 秒 | 0.71 秒 | 11.09 | 50.4 秒 | 22,215 MiB | 2,490 MiB | 14.23 dB | 0.5041 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ2_XS | IQ2_XS | none | 5.42 秒 | 0.711 秒 | 11.07 | 41.5 秒 | 21,227 MiB | 4,361 MiB | 13.21 dB | 0.4323 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | Q8_0 | Q8_0 | none | 5.24 秒 | 0.688 秒 | 11.45 | 59.3 秒 | 55,687 MiB | 4,360 MiB | 基準 | 基準 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | Q6_K | Q6_K | te-layer | 5.7 秒 | 0.824 秒 | 10.52 | 76.7 秒 | 23,133 MiB | 32,064 MiB | 23.44 dB | 0.8638 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | Q4_K_M | Q4_K_M | te-layer | 5.63 秒 | 0.829 秒 | 10.65 | 66.7 秒 | 19,107 MiB | 27,700 MiB | 18.62 dB | 0.7553 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | IQ3_S | IQ3_S | none | 5.58 秒 | 0.719 秒 | 10.75 | 53.6 秒 | 26,915 MiB | 2,579 MiB | 16.45 dB | 0.6643 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | IQ3_S | IQ3_S | te-layer | 5.7 秒 | 0.854 秒 | 10.53 | 65.8 秒 | 15,117 MiB | 26,127 MiB | 16.45 dB | 0.6643 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | IQ2_XS | IQ2_XS | te-layer | 5.49 秒 | 0.829 秒 | 10.93 | 54.6 秒 | 12,335 MiB | 21,046 MiB | 13.17 dB | 0.4337 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-te-layer-80G | 試し | BF16 | Q8_0 | te-layer | 5.39 秒 | 0.754 秒 | 11.13 | 87.5 秒 | 45,401 MiB | 30,949 MiB | 基準 | 基準 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-te-layer-80G | 試し | Q8_0 | Q8_0 | te-layer | 5.82 秒 | 0.824 秒 | 10.31 | 89.9 秒 | 27,949 MiB | 30,841 MiB | 25.08 dB | 0.8803 | 0/8 |

#### text-to-image（要求サイズのまま。min_generation_area=1024）（6 ステップ・CFG なし）

集合: ① は TE を基準の組に固定して DiT を替えたもの、② は DiT を固定して TE を替えたもの（モードごと）、③ は DiT と TE が同じ量子化の組、試しは予算によらず指定した組（予算外の試し測り）。PSNR・SSIM は、端末ごとに推定の画質が最も高い組（「基準」。BF16 × BF16 が測れればそれ）と比べた値で、端末をまたいでは比べない。

| 端末 | 集合 | DiT | TE | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | Q6_K | IQ3_S | full-layer | 14.6 秒 | 2.09 秒 | 4.11 | — | 6,335 MiB | 38,644 MiB | 基準 | 基準 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | Q4_K_M | IQ3_S | full-layer | 14.45 秒 | 2.06 秒 | 4.15 | — | 6,037 MiB | 34,577 MiB | 21.35 dB | 0.7847 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | Q4_K_M | Q4_K_M | full-layer | 14.98 秒 | 2.06 秒 | 4.01 | — | 6,451 MiB | 38,825 MiB | 21.99 dB | 0.7982 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | IQ3_S | IQ3_S | full-layer | 15.79 秒 | 2.289 秒 | 3.8 | — | 5,889 MiB | 34,031 MiB | 17.24 dB | 0.6657 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | Q6_K | IQ3_S | full-layer | 6.33 秒 | 0.912 秒 | 9.47 | — | 6,391 MiB | 40,045 MiB | 基準 | 基準 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | Q4_K_M | IQ3_S | full-layer | 6.34 秒 | 0.912 秒 | 9.46 | — | 6,105 MiB | 35,837 MiB | 21.0 dB | 0.7799 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | Q4_K_M | Q4_K_M | full-layer | 6.54 秒 | 0.909 秒 | 9.18 | — | 6,521 MiB | 39,480 MiB | 21.73 dB | 0.7981 | 0/8 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | IQ3_S | IQ3_S | full-layer | 6.66 秒 | 0.962 秒 | 9.02 | — | 6,055 MiB | 34,092 MiB | 17.24 dB | 0.6693 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・accuracy ②・balance ①・balance ② | BF16 | Q8_0 | none | 1.41 秒 | 0.173 秒 | 42.59 | — | 70,383 MiB | 4,383 MiB | 基準 | 基準 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | Q6_K | none | 1.44 秒 | 0.177 秒 | 41.67 | — | 64,639 MiB | 4,386 MiB | 27.17 dB | 0.9125 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ①・③ | Q8_0 | Q8_0 | none | 1.83 秒 | 0.238 秒 | 32.81 | — | 55,687 MiB | 2,496 MiB | 27.65 dB | 0.9199 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | Q5_K_M | none | 1.45 秒 | 0.178 秒 | 41.42 | — | 62,001 MiB | 4,258 MiB | 26.23 dB | 0.892 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ4_XS | none | 1.44 秒 | 0.177 秒 | 41.52 | — | 59,483 MiB | 4,322 MiB | 24.58 dB | 0.8565 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | Q6_K | Q8_0 | none | 1.85 秒 | 0.242 秒 | 32.35 | — | 49,727 MiB | 4,368 MiB | 24.42 dB | 0.8717 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | Q6_K | Q6_K | none | 1.86 秒 | 0.242 秒 | 32.26 | — | 44,989 MiB | 2,519 MiB | 23.87 dB | 0.8637 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ3_S | none | 1.48 秒 | 0.178 秒 | 40.68 | — | 56,539 MiB | 4,379 MiB | 25.98 dB | 0.8884 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | Q4_K_M | none | 1.44 秒 | 0.177 秒 | 41.56 | — | 59,599 MiB | 3,642 MiB | 25.67 dB | 0.8753 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 1.45 秒 | 0.178 秒 | 41.45 | — | 54,939 MiB | 2,497 MiB | 23.46 dB | 0.8399 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | Q5_K_M | Q8_0 | none | 1.85 秒 | 0.241 秒 | 32.41 | — | 47,857 MiB | 4,366 MiB | 23.84 dB | 0.8438 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | Q5_K_M | Q5_K_M | none | 1.86 秒 | 0.241 秒 | 32.3 | — | 38,593 MiB | 4,258 MiB | 22.82 dB | 0.8344 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | Q4_K_M | Q8_0 | none | 1.85 秒 | 0.24 秒 | 32.48 | — | 45,623 MiB | 2,491 MiB | 22.41 dB | 0.8005 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ4_XS | Q8_0 | none | 1.85 秒 | 0.241 秒 | 32.43 | — | 43,735 MiB | 4,367 MiB | 19.9 dB | 0.7455 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | Q4_K_M | Q4_K_M | none | 1.85 秒 | 0.241 秒 | 32.45 | — | 34,151 MiB | 3,841 MiB | 22.2 dB | 0.8013 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ4_XS | IQ4_XS | none | 1.85 秒 | 0.24 秒 | 32.43 | — | 31,423 MiB | 4,323 MiB | 18.97 dB | 0.7126 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ2_S | none | 1.45 秒 | 0.177 秒 | 41.45 | — | 53,151 MiB | 2,524 MiB | 20.13 dB | 0.7795 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ2_XS | none | 1.44 秒 | 0.177 秒 | 41.56 | — | 52,719 MiB | 2,520 MiB | 20.21 dB | 0.7742 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ3_S | Q8_0 | none | 2.01 秒 | 0.257 秒 | 29.89 | — | 41,843 MiB | 4,367 MiB | 17.85 dB | 0.6808 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ3_XXS | Q8_0 | none | 1.85 秒 | 0.24 秒 | 32.52 | — | 41,095 MiB | 2,495 MiB | 17.31 dB | 0.6215 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ3_S | IQ3_S | none | 2.04 秒 | 0.257 秒 | 29.48 | — | 26,915 MiB | 2,495 MiB | 17.23 dB | 0.6751 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ3_XXS | IQ3_XXS | none | 1.84 秒 | 0.239 秒 | 32.54 | — | 25,149 MiB | 2,510 MiB | 16.81 dB | 0.6089 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ2_S | Q8_0 | none | 1.84 秒 | 0.239 秒 | 32.68 | — | 39,275 MiB | 4,367 MiB | 15.05 dB | 0.5464 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ2_XS | Q8_0 | none | 1.84 秒 | 0.239 秒 | 32.68 | — | 38,651 MiB | 2,495 MiB | 13.99 dB | 0.4839 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ2_S | IQ2_S | none | 1.84 秒 | 0.239 秒 | 32.61 | — | 22,215 MiB | 2,497 MiB | 14.82 dB | 0.5442 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ2_XS | IQ2_XS | none | 1.84 秒 | 0.239 秒 | 32.65 | — | 21,227 MiB | 4,365 MiB | 13.94 dB | 0.4818 | 0/8 |

#### 参考画像 1 枚（6 ステップ・CFG なし）

集合: ① は TE を基準の組に固定して DiT を替えたもの、② は DiT を固定して TE を替えたもの（モードごと）、③ は DiT と TE が同じ量子化の組、試しは予算によらず指定した組（予算外の試し測り）。PSNR・SSIM は、端末ごとに推定の画質が最も高い組（「基準」。BF16 × BF16 が測れればそれ）と比べた値で、端末をまたいでは比べない。

| 端末 | 集合 | DiT | TE | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | Q6_K | IQ3_S | full-layer | 78.08 秒 | 11.71 秒 | 0.77 | — | 7,105 MiB | 38,693 MiB | 基準 | 基準 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | Q4_K_M | IQ3_S | full-layer | 77.99 秒 | 11.69 秒 | 0.77 | — | 7,013 MiB | 35,263 MiB | 30.59 dB | 0.9712 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | Q4_K_M | Q4_K_M | full-layer | 77.72 秒 | 11.695 秒 | 0.77 | — | 7,217 MiB | 39,535 MiB | 31.99 dB | 0.9683 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | IQ3_S | IQ3_S | full-layer | 79.38 秒 | 11.93 秒 | 0.76 | — | 6,701 MiB | 33,996 MiB | 29.98 dB | 0.9499 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | Q6_K | IQ3_S | full-layer | 31.74 秒 | 4.768 秒 | 1.89 | — | 7,237 MiB | 40,115 MiB | 基準 | 基準 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | Q4_K_M | IQ3_S | full-layer | 31.77 秒 | 4.768 秒 | 1.89 | — | 7,159 MiB | 35,884 MiB | 30.66 dB | 0.9731 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | Q4_K_M | Q4_K_M | full-layer | 31.67 秒 | 4.76 秒 | 1.89 | — | 7,365 MiB | 39,527 MiB | 31.92 dB | 0.9686 | 0/4 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | IQ3_S | IQ3_S | full-layer | 32.07 秒 | 4.82 秒 | 1.87 | — | 6,869 MiB | 34,163 MiB | 28.02 dB | 0.9439 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・accuracy ②・balance ①・balance ② | BF16 | Q8_0 | none | 8.24 秒 | 1.018 秒 | 7.28 | — | 71,083 MiB | 4,451 MiB | 基準 | 基準 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | Q6_K | none | 8.39 秒 | 1.035 秒 | 7.15 | — | 65,339 MiB | 4,450 MiB | 42.02 dB | 0.9946 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ①・③ | Q8_0 | Q8_0 | none | 8.82 秒 | 1.132 秒 | 6.8 | — | 56,027 MiB | 2,563 MiB | 41.47 dB | 0.9941 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | Q5_K_M | none | 8.41 秒 | 1.04 秒 | 7.13 | — | 62,701 MiB | 4,323 MiB | 39.79 dB | 0.994 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ4_XS | none | 8.4 秒 | 1.038 秒 | 7.14 | — | 60,183 MiB | 4,387 MiB | 36.14 dB | 0.99 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | Q6_K | Q8_0 | none | 8.86 秒 | 1.14 秒 | 6.77 | — | 50,067 MiB | 4,429 MiB | 37.46 dB | 0.9909 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | Q6_K | Q6_K | none | 8.87 秒 | 1.14 秒 | 6.77 | — | 45,329 MiB | 2,583 MiB | 38.39 dB | 0.9913 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ3_S | none | 8.44 秒 | 1.038 秒 | 7.11 | — | 57,239 MiB | 4,442 MiB | 36.44 dB | 0.9847 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | Q4_K_M | none | 8.4 秒 | 1.038 秒 | 7.14 | — | 60,299 MiB | 3,707 MiB | 39.73 dB | 0.9923 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 8.41 秒 | 1.04 秒 | 7.13 | — | 55,639 MiB | 2,564 MiB | 37.01 dB | 0.9913 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | Q5_K_M | Q8_0 | none | 8.85 秒 | 1.137 秒 | 6.78 | — | 48,197 MiB | 4,431 MiB | 36.96 dB | 0.9894 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | Q5_K_M | Q5_K_M | none | 8.87 秒 | 1.14 秒 | 6.76 | — | 38,933 MiB | 4,319 MiB | 36.07 dB | 0.9888 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | Q4_K_M | Q8_0 | none | 8.86 秒 | 1.137 秒 | 6.78 | — | 45,963 MiB | 2,551 MiB | 32.8 dB | 0.976 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ4_XS | Q8_0 | none | 8.87 秒 | 1.14 秒 | 6.77 | — | 44,075 MiB | 4,432 MiB | 28.35 dB | 0.9618 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | Q4_K_M | Q4_K_M | none | 8.86 秒 | 1.14 秒 | 6.77 | — | 34,491 MiB | 3,906 MiB | 33.11 dB | 0.9768 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ4_XS | IQ4_XS | none | 8.87 秒 | 1.14 秒 | 6.77 | — | 31,763 MiB | 4,388 MiB | 28.88 dB | 0.9632 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ2_S | none | 8.42 秒 | 1.04 秒 | 7.12 | — | 53,851 MiB | 2,608 MiB | 36.08 dB | 0.9896 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ2_XS | none | 8.41 秒 | 1.04 秒 | 7.14 | — | 53,419 MiB | 2,584 MiB | 36.0 dB | 0.9899 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ3_S | Q8_0 | none | 8.99 秒 | 1.123 秒 | 6.67 | — | 42,183 MiB | 4,428 MiB | 27.73 dB | 0.9444 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ3_XXS | Q8_0 | none | 8.85 秒 | 1.14 秒 | 6.78 | — | 41,435 MiB | 2,562 MiB | 24.14 dB | 0.888 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ3_S | IQ3_S | none | 9.02 秒 | 1.123 秒 | 6.65 | — | 27,255 MiB | 2,559 MiB | 29.23 dB | 0.9457 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ3_XXS | IQ3_XXS | none | 8.85 秒 | 1.137 秒 | 6.78 | — | 25,489 MiB | 2,583 MiB | 23.96 dB | 0.8903 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ2_S | Q8_0 | none | 8.84 秒 | 1.135 秒 | 6.79 | — | 39,615 MiB | 4,428 MiB | 21.22 dB | 0.798 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ2_XS | Q8_0 | none | 8.85 秒 | 1.137 秒 | 6.78 | — | 38,991 MiB | 2,558 MiB | 16.8 dB | 0.6221 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ2_S | IQ2_S | none | 8.85 秒 | 1.135 秒 | 6.78 | — | 22,555 MiB | 2,561 MiB | 21.95 dB | 0.8364 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ2_XS | IQ2_XS | none | 8.85 秒 | 1.137 秒 | 6.78 | — | 21,567 MiB | 4,430 MiB | 17.25 dB | 0.6395 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | Q8_0 | Q8_0 | none | 8.75 秒 | 1.125 秒 | 6.85 | — | 56,027 MiB | 4,479 MiB | 基準 | 基準 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | Q6_K | Q6_K | te-layer | 8.96 秒 | 1.312 秒 | 6.7 | — | 23,369 MiB | 32,175 MiB | 38.87 dB | 0.9913 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | Q4_K_M | Q4_K_M | te-layer | 8.92 秒 | 1.312 秒 | 6.73 | — | 19,343 MiB | 27,789 MiB | 33.55 dB | 0.9772 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | IQ3_S | IQ3_S | none | 9.01 秒 | 1.12 秒 | 6.66 | — | 27,255 MiB | 2,702 MiB | 29.65 dB | 0.9469 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | IQ3_S | IQ3_S | te-layer | 9.08 秒 | 1.34 秒 | 6.61 | — | 15,351 MiB | 26,238 MiB | 29.61 dB | 0.9471 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | IQ2_XS | IQ2_XS | te-layer | 8.88 秒 | 1.31 秒 | 6.75 | — | 10,219 MiB | 21,166 MiB | 17.18 dB | 0.6353 | 0/4 |

#### 参考画像 2 枚（6 ステップ・CFG なし）

集合: ① は TE を基準の組に固定して DiT を替えたもの、② は DiT を固定して TE を替えたもの（モードごと）、③ は DiT と TE が同じ量子化の組、試しは予算によらず指定した組（予算外の試し測り）。PSNR・SSIM は、端末ごとに推定の画質が最も高い組（「基準」。BF16 × BF16 が測れればそれ）と比べた値で、端末をまたいでは比べない。

| 端末 | 集合 | DiT | TE | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | Q6_K | IQ3_S | full-layer | 111.0 秒 | 16.43 秒 | 0.54 | — | 7,439 MiB | 38,751 MiB | 基準 | 基準 | 0/2 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | Q4_K_M | IQ3_S | full-layer | 110.91 秒 | 16.42 秒 | 0.54 | — | 7,349 MiB | 35,317 MiB | 30.48 dB | 0.9639 | 0/2 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | Q4_K_M | Q4_K_M | full-layer | 110.62 秒 | 16.42 秒 | 0.54 | — | 7,553 MiB | 39,595 MiB | 30.38 dB | 0.9625 | 0/2 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130 | 試し | IQ3_S | IQ3_S | full-layer | 112.31 秒 | 16.655 秒 | 0.53 | — | 7,079 MiB | 34,059 MiB | 26.05 dB | 0.9046 | 0/2 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | Q6_K | IQ3_S | full-layer | 44.5 秒 | 6.575 秒 | 1.35 | — | 7,625 MiB | 40,142 MiB | 基準 | 基準 | 0/2 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | Q4_K_M | IQ3_S | full-layer | 44.55 秒 | 6.58 秒 | 1.35 | — | 7,547 MiB | 35,942 MiB | 30.5 dB | 0.9637 | 0/2 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | Q4_K_M | Q4_K_M | full-layer | 44.39 秒 | 6.57 秒 | 1.35 | — | 7,753 MiB | 39,606 MiB | 30.35 dB | 0.9621 | 0/2 |
| i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130 | 試し | IQ3_S | IQ3_S | full-layer | 44.84 秒 | 6.63 秒 | 1.34 | — | 7,245 MiB | 34,185 MiB | 26.06 dB | 0.9046 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・accuracy ②・balance ①・balance ② | BF16 | Q8_0 | none | 12.04 秒 | 1.465 秒 | 4.98 | — | 71,515 MiB | 4,557 MiB | 基準 | 基準 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | Q6_K | none | 12.2 秒 | 1.48 秒 | 4.92 | — | 65,771 MiB | 4,556 MiB | 41.58 dB | 0.9957 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ①・③ | Q8_0 | Q8_0 | none | 12.57 秒 | 1.59 秒 | 4.77 | — | 56,479 MiB | 2,668 MiB | 44.61 dB | 0.9972 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | Q5_K_M | none | 12.18 秒 | 1.48 秒 | 4.93 | — | 63,133 MiB | 4,419 MiB | 42.24 dB | 0.9959 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ4_XS | none | 12.19 秒 | 1.48 秒 | 4.92 | — | 60,615 MiB | 4,483 MiB | 41.36 dB | 0.9957 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | Q6_K | Q8_0 | none | 12.62 秒 | 1.595 秒 | 4.75 | — | 50,067 MiB | 4,529 MiB | 40.23 dB | 0.9943 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | Q6_K | Q6_K | none | 12.61 秒 | 1.59 秒 | 4.76 | — | 45,329 MiB | 2,687 MiB | 39.18 dB | 0.9932 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ3_S | none | 12.21 秒 | 1.48 秒 | 4.91 | — | 57,671 MiB | 4,549 MiB | 38.0 dB | 0.9914 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | Q4_K_M | none | 12.16 秒 | 1.48 秒 | 4.93 | — | 60,731 MiB | 3,805 MiB | 40.95 dB | 0.9954 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 12.2 秒 | 1.48 秒 | 4.92 | — | 56,071 MiB | 2,666 MiB | 39.61 dB | 0.9927 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | Q5_K_M | Q8_0 | none | 12.62 秒 | 1.59 秒 | 4.75 | — | 48,197 MiB | 4,497 MiB | 35.4 dB | 0.9878 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | Q5_K_M | Q5_K_M | none | 12.64 秒 | 1.595 秒 | 4.75 | — | 38,933 MiB | 4,394 MiB | 32.55 dB | 0.9848 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | Q4_K_M | Q8_0 | none | 12.6 秒 | 1.59 秒 | 4.76 | — | 45,963 MiB | 2,642 MiB | 30.69 dB | 0.9634 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ4_XS | Q8_0 | none | 12.61 秒 | 1.595 秒 | 4.76 | — | 44,075 MiB | 4,530 MiB | 29.65 dB | 0.9539 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | Q4_K_M | Q4_K_M | none | 12.59 秒 | 1.59 秒 | 4.76 | — | 34,943 MiB | 4,003 MiB | 30.51 dB | 0.9622 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ4_XS | IQ4_XS | none | 12.6 秒 | 1.59 秒 | 4.76 | — | 32,215 MiB | 4,484 MiB | 29.58 dB | 0.9533 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ2_S | none | 12.19 秒 | 1.48 秒 | 4.92 | — | 54,283 MiB | 2,691 MiB | 37.99 dB | 0.9896 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ②・balance ② | BF16 | IQ2_XS | none | 12.17 秒 | 1.48 秒 | 4.93 | — | 53,851 MiB | 2,688 MiB | 37.97 dB | 0.99 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ3_S | Q8_0 | none | 12.74 秒 | 1.57 秒 | 4.71 | — | 42,183 MiB | 4,530 MiB | 26.21 dB | 0.9061 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ3_XXS | Q8_0 | none | 12.59 秒 | 1.59 秒 | 4.77 | — | 41,435 MiB | 2,667 MiB | 23.15 dB | 0.8243 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ3_S | IQ3_S | none | 12.79 秒 | 1.56 秒 | 4.69 | — | 27,707 MiB | 2,622 MiB | 26.13 dB | 0.9053 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ3_XXS | IQ3_XXS | none | 12.57 秒 | 1.59 秒 | 4.77 | — | 25,941 MiB | 2,675 MiB | 23.25 dB | 0.827 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ2_S | Q8_0 | none | 12.59 秒 | 1.59 秒 | 4.77 | — | 39,615 MiB | 4,529 MiB | 20.24 dB | 0.695 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | accuracy ①・balance ① | IQ2_XS | Q8_0 | none | 12.59 秒 | 1.59 秒 | 4.77 | — | 38,991 MiB | 2,667 MiB | 18.42 dB | 0.6025 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ2_S | IQ2_S | none | 12.58 秒 | 1.59 秒 | 4.77 | — | 23,007 MiB | 2,663 MiB | 19.46 dB | 0.6606 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130 | ③ | IQ2_XS | IQ2_XS | none | 12.57 秒 | 1.59 秒 | 4.77 | — | 22,019 MiB | 4,528 MiB | 18.46 dB | 0.6074 | 0/2 |

#### text-to-image（2048×2048）（6 ステップ・CFG なし）

集合: ① は TE を基準の組に固定して DiT を替えたもの、② は DiT を固定して TE を替えたもの（モードごと）、③ は DiT と TE が同じ量子化の組、試しは予算によらず指定した組（予算外の試し測り）。PSNR・SSIM は、端末ごとに推定の画質が最も高い組（「基準」。BF16 × BF16 が測れればそれ）と比べた値で、端末をまたいでは比べない。

| 端末 | 集合 | DiT | TE | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | Q8_0 | Q8_0 | none | 5.41 秒 | 0.703 秒 | 11.09 | — | 55,687 MiB | 4,410 MiB | 基準 | 基準 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | Q6_K | Q6_K | te-layer | 5.82 秒 | 0.837 秒 | 10.3 | — | 23,135 MiB | 32,119 MiB | 22.79 dB | 0.8585 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | Q4_K_M | Q4_K_M | te-layer | 5.76 秒 | 0.839 秒 | 10.41 | — | 19,107 MiB | 27,722 MiB | 18.25 dB | 0.7571 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | IQ3_S | IQ3_S | none | 5.7 秒 | 0.729 秒 | 10.53 | — | 26,915 MiB | 2,647 MiB | 16.19 dB | 0.6641 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | IQ3_S | IQ3_S | te-layer | 5.8 秒 | 0.864 秒 | 10.35 | — | 15,117 MiB | 26,182 MiB | 16.19 dB | 0.6641 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer | 試し | IQ2_XS | IQ2_XS | te-layer | 5.59 秒 | 0.838 秒 | 10.74 | — | 12,339 MiB | 21,098 MiB | 12.99 dB | 0.429 | 0/8 |

### TE の残層あり

すべての組に TE の残層を足して測った結果（`bench/run.sh --h3-text`、#153）。RAM の見積もりと実測は残層の分だけ大きい。説明文・翻訳の速さも測った。

#### 端末

| 端末 | 日付 | GPU | CPU | RAM | ドライバ | 詳細 |
|---|---|---|---|---|---|---|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail | 20261118 | RTX 3060 12 GiB | 11th Gen Intel(R) Core(TM) i5-11400F @ 2.60GHz | DDR4-3200・48 GiB（4 枚、OS から 46.9 GiB） | 620.70.06 | [summary](../bench/results/i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail-20261118/summary.md)・[所見](../bench/results/i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail-20261118/notes.md) |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-tail | 20261118 | RTX 3050 8 GiB | Intel(R) Core(TM) i7-8700 CPU @ 3.20GHz | DDR4-2666・20 GiB（2 枚、OS から 19.4 GiB） | 620.70.06 | [summary](../bench/results/i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-tail-20261118/summary.md)・[所見](../bench/results/i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-tail-20261118/notes.md) |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | 20261118 | RTX PRO 6000 Blackwell Max-Q 96 GiB（2 枚のうち 1 枚を使用） | AMD Ryzen Threadripper PRO 7975WX 32-Cores | DDR5-5200・512 GiB（4 枚、OS から 503.2 GiB） | 620.70.06 | [summary](../bench/results/ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail-20261118/summary.md)・[所見](../bench/results/ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail-20261118/notes.md) |

#### 起動しなかった組

ロード中の RAM は計測のジョブの中の値（上限は各端末の summary にある）。見積もりは `scripts/autoconfig.py` の RAM の見積もり。

| 端末 | DiT | TE | オフロード | 結果 | ロード中の RAM ピーク | 見積もりの RAM |
|---|---|---|---|---|---:|---:|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail | Q6_K | IQ3_S | full-layer | 起動中に終了（247.1 秒） | 43,809 MiB | 45.9 GiB |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail | Q4_K_M | Q4_K_M | full-layer | ロードが終わらない（900.6 秒） | 43,098 MiB | 47.2 GiB |
| i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-tail | IQ3_S | IQ3_S | full-layer | ロードが終わらない（902.1 秒） | 13,441 MiB | 38.7 GiB |

#### 基準の組

①②の固定する側（setup.sh がそのモードで選ぶ組）。予算は計測のジョブのメモリ上限を総容量の代わりにして決める。

| 端末 | モード | 予算 | 基準の組 |
|---|---|---|---|
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy | RAM 43.2 GiB（メモリ上限 47.0 GiB の 92%）・VRAM 92.7 GiB（総容量 95.6 GiB の 97%） | DiT BF16 × TE Q8_0・none |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | balance | RAM 28.2 GiB（メモリ上限 47.0 GiB の 60%）・VRAM 92.7 GiB（総容量 95.6 GiB の 97%） | DiT BF16 × TE Q8_0・none |

#### text-to-image（6 ステップ・CFG なし）

集合: ① は TE を基準の組に固定して DiT を替えたもの、② は DiT を固定して TE を替えたもの（モードごと）、③ は DiT と TE が同じ量子化の組、試しは予算によらず指定した組（予算外の試し測り）。PSNR・SSIM は、端末ごとに推定の画質が最も高い組（「基準」。BF16 × BF16 が測れればそれ）と比べた値で、端末をまたいでは比べない。

| 端末 | 集合 | DiT | TE | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail | 試し | Q4_K_M | IQ3_S | full-layer | 48.33 秒 | 7.43 秒 | 1.24 | 246.3 秒 | 6,359 MiB | 39,038 MiB | 基準 | 基準 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail | 試し | IQ3_S | IQ3_S | full-layer | 49.84 秒 | 7.684 秒 | 1.2 | 230.7 秒 | 6,523 MiB | 37,446 MiB | 16.52 dB | 0.6591 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・accuracy ②・balance ①・balance ② | BF16 | Q8_0 | none | 4.95 秒 | 0.634 秒 | 12.13 | 69.0 秒 | 70,383 MiB | 10,749 MiB | 基準 | 基準 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | Q6_K | none | 4.96 秒 | 0.635 秒 | 12.11 | 69.0 秒 | 64,639 MiB | 8,438 MiB | 25.12 dB | 0.8912 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ①・③ | Q8_0 | Q8_0 | none | 5.38 秒 | 0.706 秒 | 11.15 | 70.5 秒 | 55,687 MiB | 10,203 MiB | 25.08 dB | 0.8803 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | Q5_K_M | none | 4.98 秒 | 0.638 秒 | 12.05 | 66.1 秒 | 62,001 MiB | 8,577 MiB | 23.89 dB | 0.876 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ4_XS | none | 4.98 秒 | 0.637 秒 | 12.05 | 66.1 秒 | 59,483 MiB | 7,770 MiB | 22.97 dB | 0.8529 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | Q6_K | Q8_0 | none | 5.41 秒 | 0.71 秒 | 11.1 | 64.5 秒 | 49,727 MiB | 10,241 MiB | 23.15 dB | 0.8672 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | Q6_K | Q6_K | none | 5.42 秒 | 0.711 秒 | 11.08 | 62.5 秒 | 44,989 MiB | 8,450 MiB | 23.74 dB | 0.8774 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ3_S | none | 5.01 秒 | 0.639 秒 | 11.98 | 67.1 秒 | 56,539 MiB | 6,896 MiB | 22.63 dB | 0.8589 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | Q4_K_M | none | 4.97 秒 | 0.637 秒 | 12.06 | 66.1 秒 | 59,599 MiB | 7,365 MiB | 21.83 dB | 0.8396 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 4.98 秒 | 0.637 秒 | 12.05 | 66.1 秒 | 54,939 MiB | 6,534 MiB | 20.39 dB | 0.8062 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | Q5_K_M | Q8_0 | none | 5.41 秒 | 0.71 秒 | 11.1 | 63.5 秒 | 47,857 MiB | 10,202 MiB | 21.94 dB | 0.845 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | Q5_K_M | Q5_K_M | none | 5.42 秒 | 0.712 秒 | 11.07 | 59.5 秒 | 38,593 MiB | 8,580 MiB | 21.07 dB | 0.8363 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | Q4_K_M | Q8_0 | none | 5.41 秒 | 0.71 秒 | 11.1 | 61.5 秒 | 45,623 MiB | 10,215 MiB | 19.52 dB | 0.7861 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ4_XS | Q8_0 | none | 5.41 秒 | 0.71 秒 | 11.09 | 61.5 秒 | 43,735 MiB | 10,205 MiB | 19.18 dB | 0.7604 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | Q4_K_M | Q4_K_M | none | 5.41 秒 | 0.71 秒 | 11.1 | 56.5 秒 | 34,151 MiB | 7,247 MiB | 19.06 dB | 0.7732 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ4_XS | IQ4_XS | none | 5.42 秒 | 0.711 秒 | 11.08 | 54.5 秒 | 31,423 MiB | 7,719 MiB | 18.91 dB | 0.7667 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ2_S | none | 4.98 秒 | 0.638 秒 | 12.05 | 66.1 秒 | 53,151 MiB | 5,927 MiB | 19.66 dB | 0.7969 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ2_XS | none | 4.98 秒 | 0.638 秒 | 12.04 | 59.1 秒 | 52,719 MiB | 6,040 MiB | 18.9 dB | 0.7665 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ3_S | Q8_0 | none | 5.55 秒 | 0.72 秒 | 10.81 | 60.6 秒 | 41,843 MiB | 10,241 MiB | 16.33 dB | 0.6651 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ3_XXS | Q8_0 | none | 5.41 秒 | 0.71 秒 | 11.1 | 59.5 秒 | 41,095 MiB | 10,240 MiB | 14.73 dB | 0.5542 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ3_S | IQ3_S | none | 5.58 秒 | 0.72 秒 | 10.76 | 54.6 秒 | 26,915 MiB | 6,880 MiB | 16.83 dB | 0.6648 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ3_XXS | IQ3_XXS | none | 5.4 秒 | 0.71 秒 | 11.11 | 57.5 秒 | 25,149 MiB | 5,675 MiB | 14.61 dB | 0.5522 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ2_S | Q8_0 | none | 5.41 秒 | 0.71 秒 | 11.1 | 58.5 秒 | 39,275 MiB | 10,204 MiB | 14.22 dB | 0.4962 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ2_XS | Q8_0 | none | 5.39 秒 | 0.708 秒 | 11.12 | 58.5 秒 | 38,651 MiB | 13,201 MiB | 13.15 dB | 0.4277 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ2_S | IQ2_S | none | 5.39 秒 | 0.709 秒 | 11.12 | 55.5 秒 | 22,215 MiB | 5,385 MiB | 14.23 dB | 0.5041 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ2_XS | IQ2_XS | none | 5.39 秒 | 0.708 秒 | 11.12 | 48.4 秒 | 21,227 MiB | 5,096 MiB | 13.21 dB | 0.4323 | 0/8 |

#### text-to-image（要求サイズのまま。min_generation_area=1024）（6 ステップ・CFG なし）

集合: ① は TE を基準の組に固定して DiT を替えたもの、② は DiT を固定して TE を替えたもの（モードごと）、③ は DiT と TE が同じ量子化の組、試しは予算によらず指定した組（予算外の試し測り）。PSNR・SSIM は、端末ごとに推定の画質が最も高い組（「基準」。BF16 × BF16 が測れればそれ）と比べた値で、端末をまたいでは比べない。

| 端末 | 集合 | DiT | TE | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail | 試し | Q4_K_M | IQ3_S | full-layer | 14.52 秒 | 2.075 秒 | 4.13 | — | 6,037 MiB | 39,038 MiB | 基準 | 基準 | 0/8 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail | 試し | IQ3_S | IQ3_S | full-layer | 15.89 秒 | 2.3 秒 | 3.78 | — | 5,889 MiB | 37,446 MiB | 16.88 dB | 0.6584 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・accuracy ②・balance ①・balance ② | BF16 | Q8_0 | none | 1.44 秒 | 0.177 秒 | 41.7 | — | 70,383 MiB | 10,757 MiB | 基準 | 基準 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | Q6_K | none | 1.44 秒 | 0.177 秒 | 41.63 | — | 64,639 MiB | 8,445 MiB | 27.17 dB | 0.9125 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ①・③ | Q8_0 | Q8_0 | none | 1.83 秒 | 0.237 秒 | 32.81 | — | 55,687 MiB | 10,210 MiB | 27.65 dB | 0.9199 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | Q5_K_M | none | 1.45 秒 | 0.177 秒 | 41.42 | — | 62,001 MiB | 8,585 MiB | 26.23 dB | 0.892 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ4_XS | none | 1.44 秒 | 0.177 秒 | 41.52 | — | 59,483 MiB | 7,774 MiB | 24.58 dB | 0.8565 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | Q6_K | Q8_0 | none | 1.85 秒 | 0.241 秒 | 32.41 | — | 49,727 MiB | 10,248 MiB | 24.42 dB | 0.8717 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | Q6_K | Q6_K | none | 1.85 秒 | 0.242 秒 | 32.35 | — | 44,989 MiB | 8,457 MiB | 23.87 dB | 0.8637 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ3_S | none | 1.48 秒 | 0.178 秒 | 40.64 | — | 56,539 MiB | 6,903 MiB | 25.98 dB | 0.8884 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | Q4_K_M | none | 1.44 秒 | 0.177 秒 | 41.59 | — | 59,599 MiB | 7,373 MiB | 25.67 dB | 0.8753 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 1.45 秒 | 0.177 秒 | 41.42 | — | 54,939 MiB | 6,538 MiB | 23.46 dB | 0.8399 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | Q5_K_M | Q8_0 | none | 1.85 秒 | 0.241 秒 | 32.43 | — | 47,857 MiB | 10,209 MiB | 23.84 dB | 0.8438 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | Q5_K_M | Q5_K_M | none | 1.86 秒 | 0.242 秒 | 32.26 | — | 38,593 MiB | 8,587 MiB | 22.82 dB | 0.8344 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | Q4_K_M | Q8_0 | none | 1.85 秒 | 0.24 秒 | 32.45 | — | 45,623 MiB | 10,222 MiB | 22.41 dB | 0.8005 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ4_XS | Q8_0 | none | 1.85 秒 | 0.24 秒 | 32.52 | — | 43,735 MiB | 10,208 MiB | 19.9 dB | 0.7455 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | Q4_K_M | Q4_K_M | none | 1.85 秒 | 0.24 秒 | 32.45 | — | 34,151 MiB | 7,254 MiB | 22.2 dB | 0.8013 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ4_XS | IQ4_XS | none | 1.85 秒 | 0.24 秒 | 32.45 | — | 31,423 MiB | 7,727 MiB | 18.97 dB | 0.7126 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ2_S | none | 1.45 秒 | 0.177 秒 | 41.42 | — | 53,151 MiB | 5,931 MiB | 20.13 dB | 0.7795 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ2_XS | none | 1.44 秒 | 0.177 秒 | 41.63 | — | 52,719 MiB | 6,048 MiB | 20.21 dB | 0.7742 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ3_S | Q8_0 | none | 2.0 秒 | 0.257 秒 | 29.93 | — | 41,843 MiB | 10,248 MiB | 17.85 dB | 0.6808 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ3_XXS | Q8_0 | none | 1.84 秒 | 0.239 秒 | 32.63 | — | 41,095 MiB | 10,248 MiB | 17.31 dB | 0.6215 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ3_S | IQ3_S | none | 2.03 秒 | 0.257 秒 | 29.52 | — | 26,915 MiB | 6,885 MiB | 17.23 dB | 0.6751 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ3_XXS | IQ3_XXS | none | 1.84 秒 | 0.239 秒 | 32.63 | — | 25,149 MiB | 5,682 MiB | 16.81 dB | 0.6089 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ2_S | Q8_0 | none | 1.83 秒 | 0.239 秒 | 32.72 | — | 39,275 MiB | 10,211 MiB | 15.05 dB | 0.5464 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ2_XS | Q8_0 | none | 1.83 秒 | 0.238 秒 | 32.76 | — | 38,651 MiB | 13,209 MiB | 13.99 dB | 0.4839 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ2_S | IQ2_S | none | 1.84 秒 | 0.239 秒 | 32.65 | — | 22,215 MiB | 5,392 MiB | 14.82 dB | 0.5442 | 0/8 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ2_XS | IQ2_XS | none | 1.83 秒 | 0.238 秒 | 32.79 | — | 21,227 MiB | 5,104 MiB | 13.94 dB | 0.4818 | 0/8 |

#### 参考画像 1 枚（6 ステップ・CFG なし）

集合: ① は TE を基準の組に固定して DiT を替えたもの、② は DiT を固定して TE を替えたもの（モードごと）、③ は DiT と TE が同じ量子化の組、試しは予算によらず指定した組（予算外の試し測り）。PSNR・SSIM は、端末ごとに推定の画質が最も高い組（「基準」。BF16 × BF16 が測れればそれ）と比べた値で、端末をまたいでは比べない。

| 端末 | 集合 | DiT | TE | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail | 試し | Q4_K_M | IQ3_S | full-layer | 78.0 秒 | 11.7 秒 | 0.77 | — | 7,015 MiB | 39,062 MiB | 基準 | 基準 | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail | 試し | IQ3_S | IQ3_S | full-layer | 79.4 秒 | 11.93 秒 | 0.76 | — | 6,703 MiB | 37,516 MiB | 26.77 dB | 0.9379 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・accuracy ②・balance ①・balance ② | BF16 | Q8_0 | none | 8.37 秒 | 1.035 秒 | 7.17 | — | 71,083 MiB | 10,820 MiB | 基準 | 基準 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | Q6_K | none | 8.38 秒 | 1.035 秒 | 7.16 | — | 65,339 MiB | 8,506 MiB | 42.02 dB | 0.9946 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ①・③ | Q8_0 | Q8_0 | none | 8.82 秒 | 1.132 秒 | 6.8 | — | 56,027 MiB | 10,270 MiB | 41.47 dB | 0.9941 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | Q5_K_M | none | 8.41 秒 | 1.038 秒 | 7.14 | — | 62,701 MiB | 8,668 MiB | 39.79 dB | 0.994 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ4_XS | none | 8.41 秒 | 1.038 秒 | 7.13 | — | 60,183 MiB | 7,835 MiB | 36.14 dB | 0.99 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | Q6_K | Q8_0 | none | 8.84 秒 | 1.137 秒 | 6.78 | — | 50,067 MiB | 10,312 MiB | 37.46 dB | 0.9909 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | Q6_K | Q6_K | none | 8.87 秒 | 1.14 秒 | 6.77 | — | 45,329 MiB | 8,521 MiB | 38.39 dB | 0.9913 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ3_S | none | 8.44 秒 | 1.04 秒 | 7.11 | — | 57,239 MiB | 6,967 MiB | 36.44 dB | 0.9847 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | Q4_K_M | none | 8.4 秒 | 1.038 秒 | 7.14 | — | 60,299 MiB | 7,458 MiB | 39.73 dB | 0.9923 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 8.41 秒 | 1.04 秒 | 7.13 | — | 55,639 MiB | 6,602 MiB | 37.01 dB | 0.9913 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | Q5_K_M | Q8_0 | none | 8.85 秒 | 1.137 秒 | 6.78 | — | 48,197 MiB | 10,273 MiB | 36.96 dB | 0.9894 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | Q5_K_M | Q5_K_M | none | 8.88 秒 | 1.14 秒 | 6.76 | — | 38,933 MiB | 8,652 MiB | 36.07 dB | 0.9888 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | Q4_K_M | Q8_0 | none | 8.84 秒 | 1.137 秒 | 6.78 | — | 45,963 MiB | 10,286 MiB | 32.8 dB | 0.976 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ4_XS | Q8_0 | none | 8.85 秒 | 1.14 秒 | 6.78 | — | 44,075 MiB | 10,268 MiB | 28.35 dB | 0.9618 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | Q4_K_M | Q4_K_M | none | 8.86 秒 | 1.137 秒 | 6.77 | — | 34,491 MiB | 7,338 MiB | 33.11 dB | 0.9768 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ4_XS | IQ4_XS | none | 8.87 秒 | 1.137 秒 | 6.77 | — | 31,763 MiB | 7,792 MiB | 28.88 dB | 0.9632 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ2_S | none | 8.42 秒 | 1.04 秒 | 7.13 | — | 53,851 MiB | 6,016 MiB | 36.08 dB | 0.9896 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ2_XS | none | 8.41 秒 | 1.04 秒 | 7.14 | — | 53,419 MiB | 6,131 MiB | 36.0 dB | 0.9899 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ3_S | Q8_0 | none | 8.99 秒 | 1.123 秒 | 6.68 | — | 42,183 MiB | 10,312 MiB | 27.73 dB | 0.9444 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ3_XXS | Q8_0 | none | 8.84 秒 | 1.137 秒 | 6.79 | — | 41,435 MiB | 10,308 MiB | 24.14 dB | 0.888 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ3_S | IQ3_S | none | 9.02 秒 | 1.123 秒 | 6.65 | — | 27,255 MiB | 6,948 MiB | 29.23 dB | 0.9457 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ3_XXS | IQ3_XXS | none | 8.85 秒 | 1.137 秒 | 6.78 | — | 25,489 MiB | 5,746 MiB | 23.96 dB | 0.8903 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ2_S | Q8_0 | none | 8.84 秒 | 1.137 秒 | 6.79 | — | 39,615 MiB | 10,271 MiB | 21.22 dB | 0.798 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ2_XS | Q8_0 | none | 8.83 秒 | 1.132 秒 | 6.79 | — | 38,991 MiB | 13,293 MiB | 16.8 dB | 0.6221 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ2_S | IQ2_S | none | 8.85 秒 | 1.135 秒 | 6.78 | — | 22,555 MiB | 5,456 MiB | 21.95 dB | 0.8364 | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ2_XS | IQ2_XS | none | 8.83 秒 | 1.132 秒 | 6.8 | — | 21,567 MiB | 5,167 MiB | 17.25 dB | 0.6395 | 0/4 |

#### 参考画像 2 枚（6 ステップ・CFG なし）

集合: ① は TE を基準の組に固定して DiT を替えたもの、② は DiT を固定して TE を替えたもの（モードごと）、③ は DiT と TE が同じ量子化の組、試しは予算によらず指定した組（予算外の試し測り）。PSNR・SSIM は、端末ごとに推定の画質が最も高い組（「基準」。BF16 × BF16 が測れればそれ）と比べた値で、端末をまたいでは比べない。

| 端末 | 集合 | DiT | TE | オフロード | 1 枚（平均） | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail | 試し | Q4_K_M | IQ3_S | full-layer | 110.95 秒 | 16.43 秒 | 0.54 | — | 7,349 MiB | 39,129 MiB | 基準 | 基準 | 0/2 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail | 試し | IQ3_S | IQ3_S | full-layer | 112.34 秒 | 16.66 秒 | 0.53 | — | 7,079 MiB | 37,535 MiB | 25.86 dB | 0.8977 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・accuracy ②・balance ①・balance ② | BF16 | Q8_0 | none | 12.19 秒 | 1.48 秒 | 4.92 | — | 71,515 MiB | 10,927 MiB | 基準 | 基準 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | Q6_K | none | 12.19 秒 | 1.48 秒 | 4.92 | — | 65,771 MiB | 8,608 MiB | 41.58 dB | 0.9957 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ①・③ | Q8_0 | Q8_0 | none | 12.61 秒 | 1.59 秒 | 4.76 | — | 56,479 MiB | 10,348 MiB | 44.61 dB | 0.9972 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | Q5_K_M | none | 12.18 秒 | 1.48 秒 | 4.93 | — | 63,133 MiB | 8,755 MiB | 42.24 dB | 0.9959 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ4_XS | none | 12.2 秒 | 1.48 秒 | 4.92 | — | 60,615 MiB | 7,932 MiB | 41.36 dB | 0.9957 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | Q6_K | Q8_0 | none | 12.61 秒 | 1.595 秒 | 4.76 | — | 50,067 MiB | 10,399 MiB | 40.23 dB | 0.9943 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | Q6_K | Q6_K | none | 12.64 秒 | 1.6 秒 | 4.75 | — | 45,329 MiB | 8,623 MiB | 39.18 dB | 0.9932 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ3_S | none | 12.21 秒 | 1.48 秒 | 4.92 | — | 57,671 MiB | 7,073 MiB | 38.0 dB | 0.9914 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | Q4_K_M | none | 12.21 秒 | 1.48 秒 | 4.91 | — | 60,731 MiB | 7,497 MiB | 40.95 dB | 0.9954 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ3_XXS | none | 12.19 秒 | 1.48 秒 | 4.92 | — | 56,071 MiB | 6,708 MiB | 39.61 dB | 0.9927 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | Q5_K_M | Q8_0 | none | 12.61 秒 | 1.595 秒 | 4.76 | — | 48,197 MiB | 10,381 MiB | 35.4 dB | 0.9878 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | Q5_K_M | Q5_K_M | none | 12.63 秒 | 1.595 秒 | 4.75 | — | 38,933 MiB | 8,749 MiB | 32.55 dB | 0.9848 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | Q4_K_M | Q8_0 | none | 12.59 秒 | 1.59 秒 | 4.76 | — | 45,963 MiB | 10,393 MiB | 30.69 dB | 0.9634 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ4_XS | Q8_0 | none | 12.61 秒 | 1.595 秒 | 4.76 | — | 44,075 MiB | 10,374 MiB | 29.65 dB | 0.9539 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | Q4_K_M | Q4_K_M | none | 12.65 秒 | 1.59 秒 | 4.74 | — | 34,943 MiB | 7,377 MiB | 30.51 dB | 0.9622 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ4_XS | IQ4_XS | none | 12.61 秒 | 1.59 秒 | 4.76 | — | 32,215 MiB | 7,888 MiB | 29.58 dB | 0.9533 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ2_S | none | 12.22 秒 | 1.48 秒 | 4.91 | — | 54,283 MiB | 6,055 MiB | 37.99 dB | 0.9896 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ②・balance ② | BF16 | IQ2_XS | none | 12.22 秒 | 1.48 秒 | 4.91 | — | 53,851 MiB | 6,171 MiB | 37.97 dB | 0.99 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ3_S | Q8_0 | none | 12.73 秒 | 1.565 秒 | 4.72 | — | 42,183 MiB | 10,399 MiB | 26.21 dB | 0.9061 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ3_XXS | Q8_0 | none | 12.61 秒 | 1.59 秒 | 4.76 | — | 41,435 MiB | 10,399 MiB | 23.15 dB | 0.8243 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ3_S | IQ3_S | none | 12.78 秒 | 1.56 秒 | 4.69 | — | 27,707 MiB | 7,021 MiB | 26.13 dB | 0.9053 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ3_XXS | IQ3_XXS | none | 12.58 秒 | 1.59 秒 | 4.77 | — | 25,941 MiB | 5,849 MiB | 23.25 dB | 0.827 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ2_S | Q8_0 | none | 12.59 秒 | 1.59 秒 | 4.77 | — | 39,615 MiB | 10,377 MiB | 20.24 dB | 0.695 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | accuracy ①・balance ① | IQ2_XS | Q8_0 | none | 12.62 秒 | 1.59 秒 | 4.75 | — | 38,991 MiB | 13,332 MiB | 18.42 dB | 0.6025 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ2_S | IQ2_S | none | 12.59 秒 | 1.59 秒 | 4.77 | — | 23,007 MiB | 5,519 MiB | 19.46 dB | 0.6606 | 0/2 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | ③ | IQ2_XS | IQ2_XS | none | 12.56 秒 | 1.59 秒 | 4.78 | — | 22,019 MiB | 5,254 MiB | 18.46 dB | 0.6074 | 0/2 |

#### 説明文・翻訳（TE の残層あり）

説明文は `bench/assets/ref_apple.jpg` を 200 トークンまで、翻訳は短い日本語 1 文を英語に。各 2 回、貪欲法。秒はサーバーが返す生成の時間の平均、1 トークンはそれを生成したトークン数で割った値。常駐は、先頭の 50 層のうち GPU に置いたままにした層の数。

| 端末 | DiT | TE | オフロード | 説明文 | 1 トークン | 翻訳 | 1 トークン | 常駐 | VRAM ピーク | RAM ピーク | 失敗 |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail | Q4_K_M | IQ3_S | full-layer | 543.87 秒 | 2.72 秒 | 36.64 秒 | 3.053 秒 | 18 | 11,899 MiB | 39,085 MiB | 0/4 |
| i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail | IQ3_S | IQ3_S | full-layer | 545.58 秒 | 2.728 秒 | 36.79 秒 | 3.066 秒 | 19 | 11,911 MiB | 37,491 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | BF16 | Q8_0 | none | 743.19 秒 | 3.716 秒 | 56.84 秒 | 4.059 秒 | 0 | 72,807 MiB | 12,176 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | BF16 | Q6_K | none | 34.13 秒 | 0.171 秒 | 5.34 秒 | 0.381 秒 | 0 | 71,807 MiB | 8,564 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | Q8_0 | Q8_0 | none | 33.92 秒 | 0.17 秒 | 6.13 秒 | 0.438 秒 | 0 | 63,127 MiB | 10,269 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | BF16 | Q5_K_M | none | 34.34 秒 | 0.171 秒 | 4.85 秒 | 0.373 秒 | 0 | 68,549 MiB | 9,763 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | BF16 | IQ4_XS | none | 33.5 秒 | 0.168 秒 | 4.45 秒 | 0.318 秒 | 0 | 64,077 MiB | 8,843 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | Q6_K | Q8_0 | none | 33.85 秒 | 0.17 秒 | 6.13 秒 | 0.438 秒 | 0 | 57,195 MiB | 10,321 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | Q6_K | Q6_K | none | 34.05 秒 | 0.171 秒 | 5.33 秒 | 0.381 秒 | 0 | 50,557 MiB | 8,451 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | BF16 | IQ3_S | none | 40.55 秒 | 0.203 秒 | 4.21 秒 | 0.351 秒 | 0 | 60,687 MiB | 7,782 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | BF16 | Q4_K_M | none | 33.42 秒 | 0.167 秒 | 4.52 秒 | 0.323 秒 | 0 | 65,843 MiB | 8,416 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | BF16 | IQ3_XXS | none | 32.98 秒 | 0.165 秒 | 3.84 秒 | 0.275 秒 | 0 | 59,331 MiB | 7,632 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | Q5_K_M | Q8_0 | none | 33.91 秒 | 0.17 秒 | 6.18 秒 | 0.442 秒 | 0 | 55,577 MiB | 10,337 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | Q5_K_M | Q5_K_M | none | 34.37 秒 | 0.172 秒 | 4.9 秒 | 0.377 秒 | 0 | 44,605 MiB | 9,406 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | Q4_K_M | Q8_0 | none | 33.82 秒 | 0.169 秒 | 6.12 秒 | 0.438 秒 | 0 | 53,037 MiB | 10,038 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | IQ4_XS | Q8_0 | none | 33.84 秒 | 0.169 秒 | 6.12 秒 | 0.438 秒 | 0 | 51,713 MiB | 10,330 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | Q4_K_M | Q4_K_M | none | 33.47 秒 | 0.168 秒 | 4.51 秒 | 0.322 秒 | 0 | 39,667 MiB | 8,219 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | IQ4_XS | IQ4_XS | none | 33.42 秒 | 0.167 秒 | 4.42 秒 | 0.316 秒 | 0 | 36,309 MiB | 8,849 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | BF16 | IQ2_S | none | 32.73 秒 | 0.164 秒 | 3.38 秒 | 0.241 秒 | 0 | 57,283 MiB | 6,907 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | BF16 | IQ2_XS | none | 31.61 秒 | 0.159 秒 | 3.08 秒 | 0.236 秒 | 0 | 56,759 MiB | 6,644 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | IQ3_S | Q8_0 | none | 33.85 秒 | 0.169 秒 | 6.15 秒 | 0.44 秒 | 0 | 49,821 MiB | 10,356 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | IQ3_XXS | Q8_0 | none | 33.88 秒 | 0.17 秒 | 6.13 秒 | 0.438 秒 | 0 | 49,073 MiB | 10,355 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | IQ3_S | IQ3_S | none | 40.53 秒 | 0.203 秒 | 4.19 秒 | 0.349 秒 | 0 | 31,167 MiB | 7,917 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | IQ3_XXS | IQ3_XXS | none | 32.98 秒 | 0.165 秒 | 3.85 秒 | 0.276 秒 | 0 | 29,069 MiB | 6,121 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | IQ2_S | Q8_0 | none | 33.86 秒 | 0.169 秒 | 6.12 秒 | 0.438 秒 | 0 | 47,355 MiB | 10,333 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | IQ2_XS | Q8_0 | none | 33.88 秒 | 0.17 秒 | 6.1 秒 | 0.435 秒 | 0 | 46,731 MiB | 13,183 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | IQ2_S | IQ2_S | none | 32.67 秒 | 0.163 秒 | 3.59 秒 | 0.257 秒 | 0 | 25,633 MiB | 5,698 MiB | 0/4 |
| ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-tail | IQ2_XS | IQ2_XS | none | 31.62 秒 | 0.158 秒 | 3.37 秒 | 0.259 秒 | 0 | 24,475 MiB | 5,724 MiB | 0/4 |