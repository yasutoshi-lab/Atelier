# ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-te-layer-80G（20261118）

`bench/run.sh` が生成した要約。手で書き換えない。

## 端末

| 項目 | 値 |
|---|---|
| CPU | AMD Ryzen Threadripper PRO 7975WX 32-Cores（64 スレッド） |
| RAM | DDR5-5200・512 GiB（4 枚、OS から 503.2 GiB） |
| GPU | NVIDIA RTX PRO 6000 Blackwell Max-Q Workstation Edition（VRAM 97,887 MiB、compute capability 12.0、PCIe Gen5 x16）（2 枚のうち 1 枚を使用） |
| マザーボード | Supermicro H13SRA-TF |
| OS | Ubuntu 24.04.4 LTS（カーネル 6.8.0-146-generic） |
| NVIDIA ドライバ | 620.70.06（CUDA 13.5） |
| CUDA Toolkit | なし |
| ビルド | cu130・Python 3.12.3・torch 2.14.0+cu130・vLLM 0.33.0・vLLM-Omni 0.33.0rc2.dev290+gfc308a7f4 |
| リポジトリ | d574696 |

## 条件

モデルは `yasutoshi-lab/MiniMax-H3-Image-GGUF`（リビジョン `2d29043`）。ネガティブプロンプトは空白 1 文字。各条件の最初に計測しない 1 枚を生成してから測る。TE の残層（説明文・翻訳に使う `text_encoder_tail/`）は読み込んでいない。

| 条件 | 画像 | ステップ | CFG | 枚数 |
|---|---|---:|---:|---:|
| text-to-image | 1024x1024 | 6 | - | 8 |

画質（PSNR・SSIM）の基準は **DiT BF16 × TE Q8_0・te-layer**（測った組のうち推定の画質が最も高い組）。同じプロンプト・シードの画像と比べた平均で、基準と同じ画像になったものは PSNR を出さない。

## 集合

予算は setup.sh の `--mode` と同じ割合。計測のジョブのメモリ上限があれば、それを総容量の代わりにする。オフロード方式は、組ごとに予算に収まるうち最も速いもの。

| 集合 | モード | 予算 | 基準の組 | 固定 | 組数 |
|---|---|---|---|---|---:|
| 試し | accuracy | RAM 72.7 GiB（メモリ上限 79.0 GiB の 92%）・VRAM 92.7 GiB（総容量 95.6 GiB の 97%） | — | 指定した組（予算外の試し測り。RAM の予算は見ない） | 2 |

## text-to-image

### 試し

| DiT | TE | オフロード | 推定の画質 | 1 枚（平均） | 最小〜最大 | 1 ステップ | 枚/分 | 初回レイテンシ | VRAM ピーク | RAM ピーク | PSNR | SSIM | 失敗 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BF16 | Q8_0 | te-layer | 34.88 dB | 5.39 秒 | 5.32〜5.44 秒 | 0.754 秒 | 11.13 | 87.5 秒 | 45,401 MiB | 30,949 MiB | 基準 | 基準 | 0/8 |
| Q8_0 | Q8_0 | te-layer | 31.76 dB | 5.82 秒 | 5.74〜5.88 秒 | 0.824 秒 | 10.31 | 89.9 秒 | 27,949 MiB | 30,841 MiB | 25.08 dB | 0.8803 | 0/8 |

![text-to-image・試し](sheet_t2i_try.jpg)

## 指標の定義

- **1 枚**: リクエストを送ってから PNG が返るまで。**1 ステップ**: サーバーのログの進捗表示（tqdm）の平均
- **初回レイテンシ**: サーバーの起動から、最初の 1 枚（計測しない 1 枚）が返るまで。モデルのロードを含む
- **VRAM ピーク**: `nvidia-smi` で見た GPU 全体の値。サーバーが返す `metrics.peak_memory_mb` は result.json の `vram_peak_server_mib`
- **RAM ピーク**: systemd のユニット内の anon＋shmem（プロセスと共有メモリ）
- **推定の画質**: doc/quant-gguf.md の実測から求めた、文字からの生成の PSNR（dB）の推定。基準の組を決めるのに使う（99 は BF16 × BF16）
- **失敗**: VRAM 不足・停止（サーバーのログが 90 秒進まない）・エラーの合計 / 枚数
