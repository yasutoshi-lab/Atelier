# i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130（20261115）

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
| リポジトリ | 4c5a9c8 |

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
| accuracy ① | accuracy | RAM 14.7 GiB（メモリ上限 16.0 GiB の 92%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | 測らない（エラー: --mode accuracy の予算（RAM 14.7 GiB（メモリ上限 16.0 GiB の 92%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%））に収まる組み合わせがありません。いちばん小さいもの（DiT Q5_K_M × TE IQ3_S・full-layer）でも RAM 17.4 GiB・VRAM 7.1 GiB 要ります。QWEN_QUANT・QWEN_TE_QUANT で小さい量子化を指定してください。見積もりは python3 scripts/autoconfig.py --mode accuracy で確認できます） | | 0 |
| accuracy ② | accuracy | RAM 14.7 GiB（メモリ上限 16.0 GiB の 92%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | 測らない（エラー: --mode accuracy の予算（RAM 14.7 GiB（メモリ上限 16.0 GiB の 92%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%））に収まる組み合わせがありません。いちばん小さいもの（DiT Q5_K_M × TE IQ3_S・full-layer）でも RAM 17.4 GiB・VRAM 7.1 GiB 要ります。QWEN_QUANT・QWEN_TE_QUANT で小さい量子化を指定してください。見積もりは python3 scripts/autoconfig.py --mode accuracy で確認できます） | | 0 |
| balance ① | balance | RAM 9.6 GiB（メモリ上限 16.0 GiB の 60%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | 測らない（エラー: --mode balance の予算（RAM 9.6 GiB（メモリ上限 16.0 GiB の 60%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%））に収まる組み合わせがありません。いちばん小さいもの（DiT Q5_K_M × TE IQ3_S・full-layer）でも RAM 17.4 GiB・VRAM 7.1 GiB 要ります。--mode accuracy を試すか、QWEN_QUANT・QWEN_TE_QUANT で小さい量子化を指定してください。見積もりは python3 scripts/autoconfig.py --mode balance で確認できます） | | 0 |
| balance ② | balance | RAM 9.6 GiB（メモリ上限 16.0 GiB の 60%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | 測らない（エラー: --mode balance の予算（RAM 9.6 GiB（メモリ上限 16.0 GiB の 60%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%））に収まる組み合わせがありません。いちばん小さいもの（DiT Q5_K_M × TE IQ3_S・full-layer）でも RAM 17.4 GiB・VRAM 7.1 GiB 要ります。--mode accuracy を試すか、QWEN_QUANT・QWEN_TE_QUANT で小さい量子化を指定してください。見積もりは python3 scripts/autoconfig.py --mode balance で確認できます） | | 0 |
| ③ | accuracy | RAM 14.7 GiB（メモリ上限 16.0 GiB の 92%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | — | DiT と TE を同じ量子化に | 1 |
| 試し | accuracy | RAM 14.7 GiB（メモリ上限 16.0 GiB の 92%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | — | 指定した組（予算外の試し測り。RAM の予算は見ない） | 13 |

## text-to-image

### ③

| DiT | TE | オフロード | 推定の画質 | 1 枚（平均） | 最小〜最大 | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IQ2_XS | IQ2_XS | full-layer | 16.99 dB | 35.74 秒 | 35.74〜35.75 秒 | 3.44 秒 | 1.68 | 98.8 秒 | 5,019 MiB | 12,253 MiB | 18.52 dB | 0.791 | 0/8 |

![text-to-image・③](sheet_t2i_same.jpg)

### 試し

| DiT | TE | オフロード | 推定の画質 | 1 枚（平均） | 最小〜最大 | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IQ4_XS | IQ4_XS | full-layer | 22.52 dB | 起動失敗 | | | | | | | | | |
| IQ4_XS | IQ2_XS | full-layer | 20.68 dB | 起動失敗 | | | | | | | | | |
| IQ3_S | IQ3_S | full-layer | 20.6 dB | 36.44 秒 | 36.41〜36.55 秒 | 3.401 秒 | 1.65 | 127.8 秒 | 5,255 MiB | 15,893 MiB | 基準 | 基準 | 0/8 |
| IQ3_S | IQ2_XS | full-layer | 19.48 dB | 36.43 秒 | 36.38〜36.57 秒 | 3.411 秒 | 1.65 | 108.5 秒 | 5,129 MiB | 14,741 MiB | 22.89 dB | 0.8844 | 0/8 |
| IQ3_XXS | IQ3_XXS | full-layer | 19.13 dB | 36.0 秒 | 35.85〜36.99 秒 | 3.44 秒 | 1.67 | 124.9 秒 | 5,091 MiB | 13,042 MiB | 20.28 dB | 0.8366 | 0/8 |
| IQ3_XXS | IQ2_XS | full-layer | 18.72 dB | 35.75 秒 | 35.74〜35.77 秒 | 3.44 秒 | 1.68 | 115.8 秒 | 5,059 MiB | 14,358 MiB | 18.96 dB | 0.8045 | 0/8 |
| IQ2_XS | IQ4_XS | full-layer | 17.68 dB | 36.06 秒 | 36.04〜36.09 秒 | 3.44 秒 | 1.66 | 121.1 秒 | 5,123 MiB | 14,899 MiB | 19.72 dB | 0.8122 | 0/8 |
| IQ2_XS | IQ3_S | full-layer | 17.58 dB | 35.98 秒 | 35.93〜36.1 秒 | 3.44 秒 | 1.67 | 121.2 秒 | 5,083 MiB | 13,340 MiB | 19.96 dB | 0.8165 | 0/8 |
| IQ2_XS | IQ3_XXS | full-layer | 17.27 dB | 35.87 秒 | 35.86〜35.88 秒 | 3.44 秒 | 1.67 | 112.9 秒 | 4,989 MiB | 13,044 MiB | 19.35 dB | 0.8029 | 0/8 |
| IQ2_S | IQ2_XS | full-layer | 17.05 dB | 35.85 秒 | 35.85〜35.86 秒 | 3.45 秒 | 1.67 | 100.9 秒 | 5,035 MiB | 14,503 MiB | 20.26 dB | 0.8226 | 0/8 |
| IQ2_XS | IQ2_XS | full-layer | 16.99 dB | 35.74 秒 | 35.74〜35.75 秒 | 3.44 秒 | 1.68 | 98.8 秒 | 5,019 MiB | 12,253 MiB | 18.52 dB | 0.791 | 0/8 |
| IQ2_S | IQ2_S | full-layer | 16.97 dB | 35.87 秒 | 35.86〜35.89 秒 | 3.45 秒 | 1.67 | 115.9 秒 | 5,047 MiB | 13,331 MiB | 20.09 dB | 0.8214 | 0/8 |
| IQ2_XS | IQ2_S | full-layer | 16.92 dB | 35.81 秒 | 35.8〜35.82 秒 | 3.44 秒 | 1.68 | 106.9 秒 | 4,969 MiB | 10,804 MiB | 19.2 dB | 0.7976 | 0/8 |

![text-to-image・試し](sheet_t2i_try.jpg)

## 参考画像 1 枚

### ③

| DiT | TE | オフロード | 推定の画質 | 1 枚（平均） | 最小〜最大 | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IQ2_XS | IQ2_XS | full-layer | 16.99 dB | 46.95 秒 | 46.95〜46.95 秒 | 4.36 秒 | 1.28 | — | 6,303 MiB | 12,440 MiB | 23.94 dB | 0.9067 | 0/4 |

![参考画像 1 枚・③](sheet_ref_same.jpg)

### 試し

| DiT | TE | オフロード | 推定の画質 | 1 枚（平均） | 最小〜最大 | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| IQ4_XS | IQ4_XS | full-layer | 22.52 dB | 起動失敗 | | | | | | | | | |
| IQ4_XS | IQ2_XS | full-layer | 20.68 dB | 起動失敗 | | | | | | | | | |
| IQ3_S | IQ3_S | full-layer | 20.6 dB | 47.6 秒 | 47.57〜47.67 秒 | 4.32 秒 | 1.26 | — | 6,673 MiB | 16,070 MiB | 基準 | 基準 | 0/4 |
| IQ3_S | IQ2_XS | full-layer | 19.48 dB | 47.57 秒 | 47.55〜47.6 秒 | 4.312 秒 | 1.26 | — | 6,637 MiB | 14,925 MiB | 32.94 dB | 0.9745 | 0/4 |
| IQ3_XXS | IQ3_XXS | full-layer | 19.13 dB | 47.65 秒 | 46.86〜49.84 秒 | 4.36 秒 | 1.26 | — | 6,313 MiB | 13,285 MiB | 29.8 dB | 0.9653 | 0/4 |
| IQ3_XXS | IQ2_XS | full-layer | 18.72 dB | 46.98 秒 | 46.96〜46.99 秒 | 4.36 秒 | 1.28 | — | 6,361 MiB | 14,542 MiB | 29.34 dB | 0.9603 | 0/4 |
| IQ2_XS | IQ4_XS | full-layer | 17.68 dB | 46.95 秒 | 46.94〜46.95 秒 | 4.37 秒 | 1.28 | — | 6,575 MiB | 15,080 MiB | 23.82 dB | 0.9151 | 0/4 |
| IQ2_XS | IQ3_S | full-layer | 17.58 dB | 46.98 秒 | 46.97〜47.01 秒 | 4.37 秒 | 1.28 | — | 6,515 MiB | 13,523 MiB | 24.12 dB | 0.9155 | 0/4 |
| IQ2_XS | IQ3_XXS | full-layer | 17.27 dB | 46.88 秒 | 46.87〜46.89 秒 | 4.37 秒 | 1.28 | — | 6,283 MiB | 13,231 MiB | 23.59 dB | 0.9119 | 0/4 |
| IQ2_S | IQ2_XS | full-layer | 17.05 dB | 47.08 秒 | 47.07〜47.09 秒 | 4.38 秒 | 1.27 | — | 6,325 MiB | 14,686 MiB | 25.88 dB | 0.936 | 0/4 |
| IQ2_XS | IQ2_XS | full-layer | 16.99 dB | 46.95 秒 | 46.95〜46.95 秒 | 4.36 秒 | 1.28 | — | 6,303 MiB | 12,440 MiB | 23.94 dB | 0.9067 | 0/4 |
| IQ2_S | IQ2_S | full-layer | 16.97 dB | 46.95 秒 | 46.95〜46.96 秒 | 4.375 秒 | 1.28 | — | 6,269 MiB | 13,513 MiB | 24.99 dB | 0.936 | 0/4 |
| IQ2_XS | IQ2_S | full-layer | 16.92 dB | 46.89 秒 | 46.88〜46.9 秒 | 4.37 秒 | 1.28 | — | 6,255 MiB | 10,987 MiB | 20.63 dB | 0.897 | 0/4 |

![参考画像 1 枚・試し](sheet_ref_try.jpg)

## 指標の定義

- **1 枚**: リクエストを送ってから PNG が返るまで。**1 ステップ**: サーバーのログの進捗表示（tqdm）の平均
- **初回レイテンシ**: サーバーの起動から、最初の 1 枚（計測しない 1 枚）が返るまで。モデルのロードを含む
- **VRAM ピーク**: `nvidia-smi` で見た GPU 全体の値。サーバーが返す `metrics.peak_memory_mb` は result.json の `vram_peak_server_mib`
- **RAM ピーク**: systemd のユニット内の anon＋shmem（プロセスと共有メモリ）
- **推定の画質**: doc/quant-gguf.md の実測から求めた、文字からの生成の PSNR（dB）の推定。基準の組を決めるのに使う（99 は BF16 × BF16）
- **失敗**: VRAM 不足・停止（サーバーのログが 90 秒進まない）・エラーの合計 / 枚数

## 測らなかった組み合わせ

- ③: DiT BF16 × TE BF16: 予算に収まらない
- ③: DiT Q8_0 × TE Q8_0: 予算に収まらない
- ③: DiT Q6_K × TE Q6_K: 予算に収まらない
- ③: DiT Q5_K_M × TE Q5_K_M: 予算に収まらない
- ③: DiT Q4_K_M × TE Q4_K_M: 予算に収まらない
- ③: DiT IQ4_XS × TE IQ4_XS: 予算に収まらない
- ③: DiT IQ3_S × TE IQ3_S: 予算に収まらない
- ③: DiT IQ3_XXS × TE IQ3_XXS: 予算に収まらない
- ③: DiT IQ2_S × TE IQ2_S: 予算に収まらない
