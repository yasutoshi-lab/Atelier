# RTX 3060・Q8_0・full-layer（sub-pc、2026-11-09）

`bench/` を作る前に、`bench/turbo_compare/gen.py` で測った記録。条件（Turbo 版・8 ステップ・CFG 1.0・1024×1024・8 枚）は
`bench/run.sh` の text-to-image と同じだが、初回レイテンシや RAM の測り方は違う。

比較のため、同じ時期に開発機（RTX 4090 Laptop）で測った値: Q5_K_M・full-layer で 1 枚 22.4〜23.1 秒
（[既定の構成での検証](../../../doc/turbo-compare.md#既定の構成での検証参考画像を含む2026-11-08)）、
Q8_0・te-layer で 1 枚 13.0 秒（[UC 版と Turbo 版の比較](../../../doc/turbo-compare.md#生成速度)）。

## 結論

- **1 枚 26.2 秒で、8 枚のばらつきは 0.2 秒以内。** 停止・失敗は 0 件。内訳は、ノイズ除去が 18〜19 秒（1 ステップ約 2.4 秒）で、
  残りの約 7 秒がテキストエンコーダ・VAE のデコード・PNG の転送
- **VRAM は 6.3 GiB しか使わない。** 12 GB に対して半分ほど余る。full-layer で DiT と text encoder を 1 層ずつ GPU に送るため
- **RAM は約 33.6 GiB 使う。** `autoconfig.py` の見積もり（34.1 GiB）どおりで、46.9 GiB の端末で約 13.3 GiB 余った
- **同じ full-layer なら、RTX 4090 Laptop（Q5_K_M）より 1 枚 3〜4 秒遅いだけ。** full-layer では、GPU の速さよりも、重みを CPU から GPU へ送る時間が効いていると考えられる（推測）

## 条件

| 項目 | 値 |
|---|---|
| 機材 | Intel Core i5-11400F（12 スレッド）・RAM 46.9 GiB・NVIDIA GeForce RTX 3060 12 GB（compute capability 8.6） |
| ソフトウェア | ドライバ 620.70.06（CUDA 13.5）・`cu130` ビルド（torch 2.13.0+cu130・vLLM 0.32.0・vLLM-Omni 0.32.0） |
| モデル | Turbo 版 `qwen-image-2.1-turbo-Q8_0.gguf`（`abenzerps/Qwen-Image-2.1-Turbo-Quantized` のリビジョン `24d33dd`）。ベースのパイプラインは `Qwen/Qwen-Image-2.1` |
| 構成 | オフロードは full-layer、参考画像の K/V は既定の `fp8_v` |
| 画像 | 1024×1024、8 ステップ、CFG 1.0、ネガティブプロンプトは空白 1 文字 |
| プロンプト | [UC 版と Turbo 版の比較](../../../doc/turbo-compare.md#条件) と同じ 4 種類（リンゴ、カフェ、水彩の山と湖、老人の肖像） |
| シード | 1 と 2（計 8 枚） |
| 実行 | `scripts/run_job.sh` でメモリ上限（MemoryHigh 40G・MemoryMax 42G・スワップ 0）を付けて実行。ほかの重い作業はなし |

RAM が 64 GB より少ないので、メモリ上限は `run_job.sh` の既定（44G・48G）より下げた。

再現手順:

```bash
G=~/.cache/huggingface/hub/models--abenzerps--Qwen-Image-2.1-Turbo-Quantized/snapshots/24d33ddeffd21374e8b04a84f93eb73a645fc74e/qwen-image-2.1-turbo-Q8_0.gguf
MEM_HIGH=40G MEM_MAX=42G MEM_SWAP_MAX=0 scripts/run_job.sh qwen-bench \
  env OFFLOAD=full-layer .venv/bin/python bench/turbo_compare/gen.py outputs/bench-q8-full turbo "$G" 8:1.0
```

計測のルールは [UC 版と Turbo 版の比較](../../../doc/turbo-compare.md#条件) と同じ。最初に計測しない 1 枚（シード 0）を生成してから測り、
サーバーのログが 90 秒進まなければ停止として失敗に数える。

## 結果

| 項目 | 値 |
|---|---|
| サーバーのロード | 78 秒 |
| 1 枚（平均） | 26.21 秒（8 枚、最小 26.10 秒・最大 26.23 秒） |
| ノイズ除去 | 18〜19 秒（1 ステップ 2.37〜2.39 秒） |
| 計測しない 1 枚目 | 26.1 秒（計測する 8 枚と同じ） |
| VRAM ピーク | 6,425 MiB（`nvidia-smi` で見た GPU 全体） |
| 空きメモリ（MemAvailable）の最小 | 13,597 MiB |
| 停止・失敗・再起動 | 0 件 |

- 1 枚の時間は、リクエストを送ってから PNG が返るまで。ノイズ除去の時間は、サーバーのログの進捗表示（秒単位）から出した
- 1 枚ごとの値は [turbo.json](turbo.json) にある
- システムのスワップに 30 MiB が載っていたが、ジョブはスワップ 0 の上限で動いていて、生成中に増えなかった

生成した 8 枚（上段がシード 1、下段がシード 2）。崩れはなく、カフェの看板の `OPEN` も読める。

![RTX 3060・Q8_0・full-layer で生成した 8 枚](sheet.jpg)

## 気づいたこと

- ドライバ 620 の `nvidia-smi` は、CUDA の版を `CUDA UMD Version: 13.5` と表示する。これを読めずに `setup.sh` が何も出さずに止まったので、
  直した（#28）
- `setup.sh` の確認で、FlashInfer のカーネルを使わないという警告が出る（nvcc が無いため）。CUDA Toolkit を入れない構成では出るもので、生成には影響しなかった
