# i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-unlock（20261116）

`bench/run.sh` が生成した要約。手で書き換えない。

## 端末

| 項目 | 値 |
|---|---|
| CPU | Intel(R) Core(TM) i7-8700 CPU @ 3.20GHz（12 スレッド） |
| RAM | DDR4-2666・20 GiB（2 枚、OS から 19.4 GiB） |
| GPU | NVIDIA GeForce RTX 3050（VRAM 8,192 MiB、compute capability 8.6、PCIe Gen3 x16） |
| マザーボード | Gateway DX6785 |
| OS | Ubuntu 24.04.3 LTS（カーネル 6.8.0-149-generic） |
| NVIDIA ドライバ | 620.70.06（CUDA 13.5） |
| CUDA Toolkit | なし |
| ビルド | cu130・Python 3.12.3・torch 2.13.0+cu130・vLLM 0.32.0・vLLM-Omni 0.32.0 |
| リポジトリ | ebec96f |

## 条件

モデルは `yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF`（リビジョン `90c6664`）。ネガティブプロンプトは空白 1 文字。各条件の最初に計測しない 1 枚を生成してから測る。

| 条件 | 画像 | ステップ | CFG | 枚数 |
|---|---|---:|---:|---:|
| text-to-image | 1024x1024 | 8 | 1 | 8 |
| 参考画像 1 枚 | 1024x1024 | 8 | 1 | 4 |

画質（PSNR・SSIM）の基準は **DiT IQ3_S × TE IQ3_S・full-layer**（測った組のうち推定の画質が最も高い組）。同じプロンプト・シードの画像と比べた平均で、基準と同じ画像になったものは PSNR を出さない。

## 集合

予算は setup.sh の `--mode` と同じ割合。計測のジョブのメモリ上限があれば、それを総容量の代わりにする。オフロード方式は、組ごとに予算に収まるうち最も速いもの。

| 集合 | モード | 予算 | 基準の組 | 固定 | 組数 |
|---|---|---|---|---|---:|
| accuracy ① | accuracy | RAM 14.7 GiB（メモリ上限 16.0 GiB の 92%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | DiT IQ2_XS × TE IQ3_S・full-layer | TE（DiT を替える） | 1 |
| accuracy ② | accuracy | RAM 14.7 GiB（メモリ上限 16.0 GiB の 92%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | DiT IQ2_XS × TE IQ3_S・full-layer | DiT（TE を替える） | 4 |
| balance ① | balance | RAM 9.6 GiB（メモリ上限 16.0 GiB の 60%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | 測らない（エラー: --mode balance の予算（RAM 9.6 GiB（メモリ上限 16.0 GiB の 60%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%））に収まる組み合わせがありません。いちばん小さいもの（DiT IQ2_XS × TE IQ3_S・full-layer）でも RAM 14.6 GiB・VRAM 7.0 GiB 要ります。--mode accuracy を試すか、QWEN_QUANT・QWEN_TE_QUANT で小さい量子化を指定してください。見積もりは python3 scripts/autoconfig.py --mode balance で確認できます） | | 0 |
| balance ② | balance | RAM 9.6 GiB（メモリ上限 16.0 GiB の 60%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | 測らない（エラー: --mode balance の予算（RAM 9.6 GiB（メモリ上限 16.0 GiB の 60%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%））に収まる組み合わせがありません。いちばん小さいもの（DiT IQ2_XS × TE IQ3_S・full-layer）でも RAM 14.6 GiB・VRAM 7.0 GiB 要ります。--mode accuracy を試すか、QWEN_QUANT・QWEN_TE_QUANT で小さい量子化を指定してください。見積もりは python3 scripts/autoconfig.py --mode balance で確認できます） | | 0 |
| ③ | accuracy | RAM 14.7 GiB（メモリ上限 16.0 GiB の 92%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | — | DiT と TE を同じ量子化に | 1 |
| 試し | accuracy | RAM 14.7 GiB（メモリ上限 16.0 GiB の 92%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | — | 指定した組（予算外の試し測り。RAM の予算は見ない） | 13 |

## text-to-image

### accuracy ①

| DiT | TE | オフロード | 推定の画質 | 1 枚（平均） | 最小〜最大 | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IQ2_XS | IQ3_S | full-layer | 17.58 dB | 22.8 秒 | 22.77〜22.87 秒 | 2.111 秒 | 2.63 | 102.8 秒 | 5,083 MiB | 13,366 MiB | 19.96 dB | 0.8165 | 0/8 |

![text-to-image・accuracy ①](sheet_t2i_accuracy-te-fixed.jpg)

### accuracy ②

| DiT | TE | オフロード | 推定の画質 | 1 枚（平均） | 最小〜最大 | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IQ2_XS | IQ3_S | full-layer | 17.58 dB | 22.8 秒 | 22.77〜22.87 秒 | 2.111 秒 | 2.63 | 102.8 秒 | 5,083 MiB | 13,366 MiB | 19.96 dB | 0.8165 | 0/8 |
| IQ2_XS | IQ3_XXS | full-layer | 17.27 dB | 22.68 秒 | 22.64〜22.72 秒 | 2.103 秒 | 2.65 | 97.7 秒 | 4,989 MiB | 13,288 MiB | 19.35 dB | 0.8029 | 0/8 |
| IQ2_XS | IQ2_XS | full-layer | 16.99 dB | 22.55 秒 | 22.46〜22.59 秒 | 2.099 秒 | 2.66 | 81.6 秒 | 5,019 MiB | 12,296 MiB | 18.52 dB | 0.791 | 0/8 |
| IQ2_XS | IQ2_S | full-layer | 16.92 dB | 22.63 秒 | 22.58〜22.66 秒 | 2.107 秒 | 2.65 | 94.6 秒 | 4,969 MiB | 10,403 MiB | 19.2 dB | 0.7976 | 0/8 |

![text-to-image・accuracy ②](sheet_t2i_accuracy-dit-fixed.jpg)

### ③

| DiT | TE | オフロード | 推定の画質 | 1 枚（平均） | 最小〜最大 | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IQ2_XS | IQ2_XS | full-layer | 16.99 dB | 22.55 秒 | 22.46〜22.59 秒 | 2.099 秒 | 2.66 | 81.6 秒 | 5,019 MiB | 12,296 MiB | 18.52 dB | 0.791 | 0/8 |

![text-to-image・③](sheet_t2i_same.jpg)

### 試し

| DiT | TE | オフロード | 推定の画質 | 1 枚（平均） | 最小〜最大 | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IQ4_XS | IQ4_XS | full-layer | 22.52 dB | 起動失敗 | | | | | | | | | |
| IQ4_XS | IQ2_XS | full-layer | 20.68 dB | 起動失敗 | | | | | | | | | |
| IQ3_S | IQ3_S | full-layer | 20.6 dB | 23.43 秒 | 23.35〜23.48 秒 | 2.12 秒 | 2.56 | 117.5 秒 | 5,255 MiB | 16,120 MiB | 基準 | 基準 | 0/8 |
| IQ3_S | IQ2_XS | full-layer | 19.48 dB | 23.29 秒 | 23.23〜23.32 秒 | 2.119 秒 | 2.58 | 95.3 秒 | 5,129 MiB | 14,769 MiB | 22.89 dB | 0.8844 | 0/8 |
| IQ3_XXS | IQ3_XXS | full-layer | 19.13 dB | 22.65 秒 | 22.61〜22.67 秒 | 2.1 秒 | 2.65 | 109.8 秒 | 5,091 MiB | 13,050 MiB | 20.28 dB | 0.8366 | 0/8 |
| IQ3_XXS | IQ2_XS | full-layer | 18.72 dB | 22.59 秒 | 22.53〜22.65 秒 | 2.105 秒 | 2.66 | 93.6 秒 | 5,059 MiB | 14,415 MiB | 18.96 dB | 0.8045 | 0/8 |
| IQ2_XS | IQ4_XS | full-layer | 17.68 dB | 22.85 秒 | 22.78〜22.9 秒 | 2.105 秒 | 2.63 | 102.9 秒 | 5,123 MiB | 15,272 MiB | 19.72 dB | 0.8122 | 0/8 |
| IQ2_XS | IQ3_S | full-layer | 17.58 dB | 22.8 秒 | 22.77〜22.87 秒 | 2.111 秒 | 2.63 | 102.8 秒 | 5,083 MiB | 13,366 MiB | 19.96 dB | 0.8165 | 0/8 |
| IQ2_XS | IQ3_XXS | full-layer | 17.27 dB | 22.68 秒 | 22.64〜22.72 秒 | 2.103 秒 | 2.65 | 97.7 秒 | 4,989 MiB | 13,288 MiB | 19.35 dB | 0.8029 | 0/8 |
| IQ2_S | IQ2_XS | full-layer | 17.05 dB | 22.68 秒 | 22.61〜22.72 秒 | 2.115 秒 | 2.65 | 89.7 秒 | 5,035 MiB | 14,489 MiB | 20.26 dB | 0.8226 | 0/8 |
| IQ2_XS | IQ2_XS | full-layer | 16.99 dB | 22.55 秒 | 22.46〜22.59 秒 | 2.099 秒 | 2.66 | 81.6 秒 | 5,019 MiB | 12,296 MiB | 18.52 dB | 0.791 | 0/8 |
| IQ2_S | IQ2_S | full-layer | 16.97 dB | 22.64 秒 | 22.6〜22.68 秒 | 2.109 秒 | 2.65 | 101.7 秒 | 5,047 MiB | 13,598 MiB | 20.09 dB | 0.8214 | 0/8 |
| IQ2_XS | IQ2_S | full-layer | 16.92 dB | 22.63 秒 | 22.58〜22.66 秒 | 2.107 秒 | 2.65 | 94.6 秒 | 4,969 MiB | 10,403 MiB | 19.2 dB | 0.7976 | 0/8 |

![text-to-image・試し](sheet_t2i_try.jpg)

## 参考画像 1 枚

### accuracy ①

| DiT | TE | オフロード | 推定の画質 | 1 枚（平均） | 最小〜最大 | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IQ2_XS | IQ3_S | full-layer | 17.58 dB | 29.8 秒 | 29.78〜29.83 秒 | 2.643 秒 | 2.01 | — | 6,515 MiB | 13,545 MiB | 24.12 dB | 0.9155 | 0/4 |

![参考画像 1 枚・accuracy ①](sheet_ref_accuracy-te-fixed.jpg)

### accuracy ②

| DiT | TE | オフロード | 推定の画質 | 1 枚（平均） | 最小〜最大 | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IQ2_XS | IQ3_S | full-layer | 17.58 dB | 29.8 秒 | 29.78〜29.83 秒 | 2.643 秒 | 2.01 | — | 6,515 MiB | 13,545 MiB | 24.12 dB | 0.9155 | 0/4 |
| IQ2_XS | IQ3_XXS | full-layer | 17.27 dB | 29.66 秒 | 29.63〜29.69 秒 | 2.638 秒 | 2.02 | — | 6,283 MiB | 13,466 MiB | 23.59 dB | 0.9119 | 0/4 |
| IQ2_XS | IQ2_XS | full-layer | 16.99 dB | 29.76 秒 | 29.73〜29.79 秒 | 2.638 秒 | 2.02 | — | 6,303 MiB | 12,475 MiB | 23.94 dB | 0.9067 | 0/4 |
| IQ2_XS | IQ2_S | full-layer | 16.92 dB | 29.67 秒 | 29.6〜29.74 秒 | 2.638 秒 | 2.02 | — | 6,255 MiB | 10,583 MiB | 20.63 dB | 0.897 | 0/4 |

![参考画像 1 枚・accuracy ②](sheet_ref_accuracy-dit-fixed.jpg)

### ③

| DiT | TE | オフロード | 推定の画質 | 1 枚（平均） | 最小〜最大 | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IQ2_XS | IQ2_XS | full-layer | 16.99 dB | 29.76 秒 | 29.73〜29.79 秒 | 2.638 秒 | 2.02 | — | 6,303 MiB | 12,475 MiB | 23.94 dB | 0.9067 | 0/4 |

![参考画像 1 枚・③](sheet_ref_same.jpg)

### 試し

| DiT | TE | オフロード | 推定の画質 | 1 枚（平均） | 最小〜最大 | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IQ4_XS | IQ4_XS | full-layer | 22.52 dB | 起動失敗 | | | | | | | | | |
| IQ4_XS | IQ2_XS | full-layer | 20.68 dB | 起動失敗 | | | | | | | | | |
| IQ3_S | IQ3_S | full-layer | 20.6 dB | 30.84 秒 | 30.4〜32.13 秒 | 2.685 秒 | 1.95 | — | 6,649 MiB | 16,084 MiB | 基準 | 基準 | 0/4 |
| IQ3_S | IQ2_XS | full-layer | 19.48 dB | 30.63 秒 | 30.57〜30.74 秒 | 2.652 秒 | 1.96 | — | 6,637 MiB | 14,949 MiB | 32.94 dB | 0.9745 | 0/4 |
| IQ3_XXS | IQ3_XXS | full-layer | 19.13 dB | 29.68 秒 | 29.63〜29.74 秒 | 2.645 秒 | 2.02 | — | 6,313 MiB | 13,291 MiB | 29.8 dB | 0.9653 | 0/4 |
| IQ3_XXS | IQ2_XS | full-layer | 18.72 dB | 29.8 秒 | 29.75〜29.84 秒 | 2.645 秒 | 2.01 | — | 6,361 MiB | 14,594 MiB | 29.34 dB | 0.9603 | 0/4 |
| IQ2_XS | IQ4_XS | full-layer | 17.68 dB | 29.77 秒 | 29.74〜29.8 秒 | 2.64 秒 | 2.02 | — | 6,575 MiB | 15,454 MiB | 23.82 dB | 0.9151 | 0/4 |
| IQ2_XS | IQ3_S | full-layer | 17.58 dB | 29.8 秒 | 29.78〜29.83 秒 | 2.643 秒 | 2.01 | — | 6,515 MiB | 13,545 MiB | 24.12 dB | 0.9155 | 0/4 |
| IQ2_XS | IQ3_XXS | full-layer | 17.27 dB | 29.66 秒 | 29.63〜29.69 秒 | 2.638 秒 | 2.02 | — | 6,283 MiB | 13,466 MiB | 23.59 dB | 0.9119 | 0/4 |
| IQ2_S | IQ2_XS | full-layer | 17.05 dB | 29.87 秒 | 29.82〜29.92 秒 | 2.645 秒 | 2.01 | — | 6,325 MiB | 14,622 MiB | 25.88 dB | 0.936 | 0/4 |
| IQ2_XS | IQ2_XS | full-layer | 16.99 dB | 29.76 秒 | 29.73〜29.79 秒 | 2.638 秒 | 2.02 | — | 6,303 MiB | 12,475 MiB | 23.94 dB | 0.9067 | 0/4 |
| IQ2_S | IQ2_S | full-layer | 16.97 dB | 29.75 秒 | 29.67〜29.82 秒 | 2.645 秒 | 2.02 | — | 6,269 MiB | 13,776 MiB | 24.99 dB | 0.936 | 0/4 |
| IQ2_XS | IQ2_S | full-layer | 16.92 dB | 29.67 秒 | 29.6〜29.74 秒 | 2.638 秒 | 2.02 | — | 6,255 MiB | 10,583 MiB | 20.63 dB | 0.897 | 0/4 |

![参考画像 1 枚・試し](sheet_ref_try.jpg)

## 指標の定義

- **1 枚**: リクエストを送ってから PNG が返るまで。**1 ステップ**: サーバーのログの進捗表示（tqdm）の平均
- **初回レイテンシ**: サーバーの起動から、最初の 1 枚（計測しない 1 枚）が返るまで。モデルのロードを含む
- **VRAM ピーク**: `nvidia-smi` で見た GPU 全体の値。サーバーが返す `metrics.peak_memory_mb` は result.json の `vram_peak_server_mib`
- **RAM ピーク**: systemd のユニット内の anon＋shmem（プロセスと共有メモリ）
- **推定の画質**: doc/quant-gguf.md の実測から求めた、文字からの生成の PSNR（dB）の推定。基準の組を決めるのに使う（99 は BF16 × BF16）
- **失敗**: VRAM 不足・停止（サーバーのログが 90 秒進まない）・エラーの合計 / 枚数

## 測らなかった組み合わせ

- accuracy ①: DiT BF16 × TE IQ3_S: 予算に収まらない
- accuracy ①: DiT Q8_0 × TE IQ3_S: 予算に収まらない
- accuracy ①: DiT Q6_K × TE IQ3_S: 予算に収まらない
- accuracy ①: DiT Q5_K_M × TE IQ3_S: 予算に収まらない
- accuracy ①: DiT Q4_K_M × TE IQ3_S: 予算に収まらない
- accuracy ①: DiT IQ4_XS × TE IQ3_S: 予算に収まらない
- accuracy ①: DiT IQ3_S × TE IQ3_S: 予算に収まらない
- accuracy ①: DiT IQ3_XXS × TE IQ3_S: 予算に収まらない
- accuracy ①: DiT IQ2_S × TE IQ3_S: 予算に収まらない
- accuracy ②: DiT IQ2_XS × TE BF16: 予算に収まらない
- accuracy ②: DiT IQ2_XS × TE Q8_0: 予算に収まらない
- accuracy ②: DiT IQ2_XS × TE Q6_K: 予算に収まらない
- accuracy ②: DiT IQ2_XS × TE Q5_K_M: 予算に収まらない
- accuracy ②: DiT IQ2_XS × TE Q4_K_M: 予算に収まらない
- accuracy ②: DiT IQ2_XS × TE IQ4_XS: 予算に収まらない
- ③: DiT BF16 × TE BF16: 予算に収まらない
- ③: DiT Q8_0 × TE Q8_0: 予算に収まらない
- ③: DiT Q6_K × TE Q6_K: 予算に収まらない
- ③: DiT Q5_K_M × TE Q5_K_M: 予算に収まらない
- ③: DiT Q4_K_M × TE Q4_K_M: 予算に収まらない
- ③: DiT IQ4_XS × TE IQ4_XS: 予算に収まらない
- ③: DiT IQ3_S × TE IQ3_S: 予算に収まらない
- ③: DiT IQ3_XXS × TE IQ3_XXS: 予算に収まらない
- ③: DiT IQ2_S × TE IQ2_S: 予算に収まらない
