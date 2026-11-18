# i7-8700_ddr4-2666-20GiB_rtx3050-8GiB_CU130-tail（20261118）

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
| ビルド | cu130・Python 3.12.3・torch 2.14.0+cu130・vLLM 0.33.0・vLLM-Omni 0.33.0rc2.dev290+gfc308a7f4 |
| リポジトリ | 8b6250a |

## 条件

モデルは `yasutoshi-lab/MiniMax-H3-Image-GGUF`（リビジョン `2d29043`）。ネガティブプロンプトは空白 1 文字。各条件の最初に計測しない 1 枚を生成してから測る。すべての組に TE の残層（`text_encoder_tail/`）を足して読み込み、説明文・翻訳も測った（`--h3-text`）。

| 条件 | 画像 | ステップ | CFG | 枚数 |
|---|---|---:|---:|---:|

画質（PSNR・SSIM）の基準は **DiT None × TE ・None**（測った組のうち推定の画質が最も高い組）。同じプロンプト・シードの画像と比べた平均で、基準と同じ画像になったものは PSNR を出さない。

## 集合

予算は setup.sh の `--mode` と同じ割合。計測のジョブのメモリ上限があれば、それを総容量の代わりにする。オフロード方式は、組ごとに予算に収まるうち最も速いもの。

| 集合 | モード | 予算 | 基準の組 | 固定 | 組数 |
|---|---|---|---|---|---:|
| 試し | accuracy | RAM 12.0 GiB（メモリ上限 13.0 GiB の 92%）・VRAM 7.8 GiB（総容量 8.0 GiB の 97%） | — | 指定した組（予算外の試し測り。RAM の予算は見ない） | 1 |

## 指標の定義

- **1 枚**: リクエストを送ってから PNG が返るまで。**1 ステップ**: サーバーのログの進捗表示（tqdm）の平均
- **初回レイテンシ**: サーバーの起動から、最初の 1 枚（計測しない 1 枚）が返るまで。モデルのロードを含む
- **VRAM ピーク**: `nvidia-smi` で見た GPU 全体の値。サーバーが返す `metrics.peak_memory_mb` は result.json の `vram_peak_server_mib`
- **RAM ピーク**: systemd のユニット内の anon＋shmem（プロセスと共有メモリ）
- **推定の画質**: doc/quant-gguf.md の実測から求めた、文字からの生成の PSNR（dB）の推定。基準の組を決めるのに使う（99 は BF16 × BF16）
- **失敗**: VRAM 不足・停止（サーバーのログが 90 秒進まない）・エラーの合計 / 枚数
