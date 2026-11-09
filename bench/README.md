# ベンチマーク

端末ごとに、量子化・オフロード方式による生成時間・メモリ・画質の差を、同じ手順で測って記録する。
結果の一覧は [doc/benchmarks.md](../doc/benchmarks.md) にある（`report.py` が生成する）。
ここは仕様（条件・指標・記録する項目）をまとめる。ほかの端末で実際に流す手順と、端末ごとの注意は [新しい端末でベンチマークを測る](../doc/benchmark-guide.md) にある。

## 測り方

```bash
scripts/setup.sh                 # まだなら
bench/run.sh                     # 端末の呼び名はハードウェアから付ける（下記）
```

`run.sh` は次を順に行い、結果を `bench/results/<端末名>-<日付>/` に保存する。
**端末名はハードウェアから付ける。** 形は `CPU_RAM_GPU_CUDA` で、各部は次のとおり（`bench/plan.py --hw-name` で確かめられる）。
**ホスト名・IP アドレスは結果に残さない**（ホスト名と同じ名前を `--name` に渡すと止まる）。

| 部分 | 中身 | 例 |
|---|---|---|
| CPU | 型番（メーカー名・世代・周波数は省く） | `i9-14900hx`、`i5-11400f` |
| RAM | 世代-実際の速度（MT/s）-搭載容量。udev が DMI から読む値で、root は要らない | `ddr5-4800-64GiB`、`ddr4-3200-48GiB` |
| GPU | 型番-VRAM。型番が数字で始まるときは `rtx` とつなげる | `rtx4090-laptop-16GiB`、`rtx-a6000-48GiB` |
| CUDA | `setup.sh` が選んだビルド | `CU130`、`CU129` |

例: `i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130`。同じ構成の端末が 2 台あるときは、`--name` で末尾に `-b` などを付けて分ける。

1. **環境の収集**（`collect_env.sh` → `env.json`）
2. **組み合わせの決定**（`plan.py` → `plan.json`）。`scripts/autoconfig.py` の見積もりで、VRAM と RAM に収まる量子化×オフロード方式をすべて選ぶ
3. **GGUF の取得**。足りない量子化を `scripts/download.sh` で取得し、SHA256 を照合する（`--no-download` で飛ばす）。途中で止まったら 5 回までやり直し、2 回目からは xet を使わず HTTP で取る
4. **計測**（`measure.py`）。メモリ上限を付けて動かし、終わるまで待つ。sudo が使えれば `scripts/run_job.sh` でシステム側のユニット `qwen-bench-<端末名>` として、使えなければユーザーの systemd の一時的なサービス `qwen-bench-<端末名>.service` として動かす（`--job` で選べる。`--no-job` はこのシェルで直接、上限なし）
5. **完全精度（BF16）の計測**（`plan.py --bf16` → `plan_bf16.json`、`fetch_bf16.py`、`measure.py`）。下の「完全精度」を参照
6. **集計**（`score.py` → `result.json`・`summary.md`・`sheet_<条件>.jpg`）
7. **一覧の更新**（`report.py` → `doc/benchmarks.md`）

かかる時間の目安は、1 組あたり 5〜10 分（ロード約 80 秒、text-to-image 9 枚、参考画像あり 5 枚）。
収まる組み合わせが 10 組ある端末で、1〜2 時間かかる。

途中で止まっても、同じ `--date` で流し直せば、測定済みの組み合わせを飛ばして続きから測る。
画像やサーバーのログなどの生データは `outputs/bench/<端末名>-<日付>/` に残す（git では追跡しない）。

```bash
bench/run.sh --quants Q8_0 --offloads full-layer --conditions t2i               # 1 組・1 条件だけ測る
bench/run.sh --date 20261109                                                      # 中断した計測を続ける
sudo systemctl stop qwen-bench-<端末名>                                           # 計測を止める（--job user なら systemctl --user stop qwen-bench-<端末名>.service）
.venv/bin/python bench/report.py                                                  # doc/benchmarks.md だけ作り直す
```

GPU が複数ある端末では、1 枚で測る。使う GPU は `CUDA_VISIBLE_DEVICES=1 bench/run.sh` のように選ぶ（既定は 0 番）。
端末名と VRAM の値はその 1 枚のもので、`env.json` にはすべての GPU と、どれを使ったか（`used`）を残す。

測るときは、ほかに GPU やメモリを使う作業を止めておく。計測用のサーバーはポート 8091 で起動するので、
Web UI などでサーバーを動かしていれば先に止める（動いていると、起動できずに失敗として記録される）。

## 完全精度

量子化（GGUF）による画質の劣化を測るため、完全精度（BF16）を画質の基準にする。GGUF の配布元は BF16 を配っていないので、
**公式の [`Qwen/Qwen-Image-2.1-Turbo`](https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo)（リビジョン `fc13ba1`）の DiT** を使う。
GGUF はこの公式版を量子化したもの（配布元の README の Base Model）。

- **DiT だけを差し替える。** text encoder・VAE・scheduler は、GGUF のときと同じベースモデル（`Qwen/Qwen-Image-2.1`）のものを使い、
  DiT の差（量子化による差）だけを比べる。公式の Turbo 版のパイプラインは scheduler の設定（`sample_sigmas` など）が違うので、そのままは使わない。
  `scripts/serve.sh` に `QWEN_TRANSFORMER_DIR`（公式版の `transformer/`）と `QWEN_OFFLOAD` を渡すと、この形で起動する
- **Q8_0 で VRAM 不足（OOM）が 1 件でもあれば、BF16 は取得も計測もしない。** BF16 の DiT（14.2 GB）は Q8_0（7.6 GB）の約 2 倍で、収まらないため。
  Q8_0 を測っていない端末・Q8_0 のサーバーが起動できなかった端末でも測らない。理由は `plan_bf16.json` の `blocked` と `summary.md` に残す
- 測るときは、GGUF を測り終えてから、DiT（約 14.2 GB）を取得して SHA256 を照合し、見積もりで収まるオフロード方式をすべて測る
- BF16 を測れた端末では BF16 が画質の基準、測れなかった端末では Q8_0 が基準になる。`--no-bf16` で測らない

## 条件

条件は `measure.py` の `CONDITIONS` で固定している。端末をまたいで比べるため、変えるときは `SCHEMA` を上げ、この節も直す。

| 条件 | 画像 | ステップ | CFG | プロンプト | シード | 枚数 |
|---|---|---:|---:|---|---|---:|
| `t2i`（text-to-image） | 1024×1024 | 8 | 1.0 | リンゴ・カフェ・水彩の山と湖・老人の肖像 | 1, 2 | 8 |
| `ref`（参考画像 1 枚） | 参考画像に合わせる（1024×1024） | 8 | 1.0 | リンゴを洋梨に替える・テーブルを白い大理石にする | 1, 2 | 4 |

- モデルは Turbo 版（`abenzerps/Qwen-Image-2.1-Turbo-Quantized` のリビジョン `24d33dd`）。ネガティブプロンプトは空白 1 文字
- 参考画像は [assets/ref_apple.jpg](assets/ref_apple.jpg)。`t2i` のリンゴのプロンプトで生成した画像（RTX 3060 の端末、Turbo 版・Q8_0・full-layer・シード 1）。
  はじめは生成したカフェの画像で「雪の夜にする」「椅子に猫を足す」を試したが、Turbo 版の 8 ステップでは指示が効かず、
  元の画像の色調が強まるだけだった（量子化・`QWEN_PREFIX_KV` を変えても同じ）。リンゴを洋梨に替える指示は効いたので、こちらにした
- 各条件の最初に、計測しない 1 枚（シード 0）を生成して、CUDA グラフの取り込みなどを済ませてから測る
- 生成が途中で止まったもの（サーバーのログが 90 秒進まない）は失敗として数え、サーバーを起動し直して次へ進む。VRAM 不足（HTTP 500）も失敗として数える
- メモリ上限は、計測の直前に空いている RAM に合わせて決める（MemoryMax = min(48G, MemAvailable − 4G)、MemoryHigh = MemoryMax − 1G、スワップ 0）。MemoryHigh を超えると処理を遅くされ、スワップ 0 ではプロセスと共有メモリの分は取り戻せないので、MemoryMax に近づけている。VM などがメモリを使っている端末でも、ほかを圧迫しないため。上限を超えるとユニットごと止められ、その組み合わせは途中までの記録になる

## 記録する項目

`result.json` の `runs[].scores.<条件>` に、組み合わせ×条件ごとに入る。

| 項目 | キー | 内容 |
|---|---|---|
| 1 枚の時間 | `sec_mean`・`sec_min`・`sec_max` | リクエストを送ってから PNG が返るまで（秒） |
| エンジン内の時間 | `engine_sec_mean` | サーバーのログの `[OmniTiming] total`。1 枚の時間との差が HTTP・PNG の転送分 |
| 1 ステップの時間 | `step_sec_mean` | サーバーのログの進捗表示（tqdm）の平均。最初の 1 ステップは速いので、定常の値より少し小さく出る |
| 1 分あたりの枚数 | `images_per_min` | 60 ÷ 1 枚の時間 |
| 初回レイテンシ | `runs[].first_latency_sec` | サーバーの起動から、最初の 1 枚（計測しない 1 枚）が返るまで。モデルのロードを含む |
| ロード時間 | `runs[].load_sec` | サーバーの起動から `/health` が応答するまで |
| VRAM ピーク | `vram_peak_smi_mib` | `nvidia-smi` で見た GPU 全体の値。0.5 秒ごとに測った最大 |
| VRAM ピーク（サーバー） | `vram_peak_server_mib` | サーバーが返す `metrics.peak_memory_mb`。`nvidia-smi` の値より約 420 MiB 小さく出る |
| RAM ピーク | `ram_peak_mib` | ユニットの中なら cgroup の anon＋shmem（プロセスと共有メモリ）。`--no-job` なら端末全体の使用量。どちらかは `runs[].ram_source` |
| スワップ | `swap_used_max_mib` | 端末全体のスワップ使用量の最大 |
| 画質 | `psnr`・`ssim` | 端末内で最も精度の高い組み合わせ（`reference`。測れれば完全精度の BF16、無ければ Q8_0）と、同じプロンプト・シードの画像を比べた平均。完全に同じ画像は `identical` に数える |
| 失敗 | `failed`・`oom`・`stalled` | 失敗の合計、うち VRAM 不足、うち停止 |

`env.json` には次を記録する。個体を特定できる情報（ホスト名・シリアル番号・MAC アドレス・ユーザー名・ホームディレクトリのパス）は記録しない。

- 端末名（`name`）
- ハードウェア: CPU の型番・コア数・スレッド数、RAM の世代・実際の速度・定格の速度・搭載容量・枚数、OS から見える RAM とスワップの容量、GPU の型番・VRAM・compute capability・PCIe の世代とレーン数・電力上限、マザーボードのメーカーと型番
- システム: OS、カーネル、glibc、NVIDIA ドライバと対応 CUDA、CUDA Toolkit（`nvcc` があれば）、Python、torch・vLLM・vLLM-Omni などの版、`setup.sh` が選んだビルド
- リポジトリのコミットと、`scripts/autoconfig.py --json` の選択結果

## ディレクトリ

```
bench/
├── run.sh            # 入口
├── collect_env.sh    # 環境情報 → env.json
├── plan.py           # 測る組み合わせ → plan.json・plan_bf16.json
├── fetch_bf16.py     # 公式の Qwen/Qwen-Image-2.1-Turbo の DiT（BF16）の取得と SHA256 の照合
├── measure.py        # 計測（条件の定義もここ）
├── score.py          # 集計 → result.json・summary.md・sheet_<条件>.jpg
├── report.py         # bench/results/ → doc/benchmarks.md
├── assets/           # 計測に使う参考画像
├── results/<端末名>-<日付>/
│   ├── env.json      # 環境情報
│   ├── plan.json     # 測った組み合わせと外した組み合わせ（GGUF）
│   ├── plan_bf16.json # 完全精度（公式の BF16）を測った組み合わせと、測らなかった理由（blocked）
│   ├── result.json   # 計測結果
│   ├── summary.md    # 結果の要約（score.py が生成）
│   ├── notes.md      # 所見（任意・手で書く）。あれば summary.md と doc/benchmarks.md からリンクする
│   └── sheet_*.jpg   # 組み合わせごとに並べた画像
├── archive/          # bench/ を作る前の記録（条件が違うので results/ とは比べない）
├── turbo_compare/    # UC 版と Turbo 版の比較（doc/turbo-compare.md）
└── quant_bench/      # 参考画像ありの量子化×オフロードの比較・UC 版 50 ステップ（doc/how-it-works.md）
```
