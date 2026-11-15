# ベンチマーク

端末ごとに、DiT と text encoder（TE）の量子化の組み合わせによる生成時間・メモリ・画質の差を、同じ手順で測って記録する。
測る組み合わせは、setup.sh の `--mode`（accuracy・balance）の予算で決める（#106）。
結果の一覧は [doc/benchmarks.md](../doc/benchmarks.md) にある（`report.py` が生成する）。
ここは仕様（組み合わせ・条件・指標・記録する項目）をまとめる。ほかの端末で実際に流す手順と、端末ごとの注意は [新しい端末でベンチマークを測る](../doc/benchmark-guide.md) にある。

## 測り方

```bash
scripts/setup.sh                       # まだなら
bench/models.sh copy <HDD の hub>       # モデルを用意する（下記「モデルの用意」）
bench/run.sh                           # 端末の呼び名はハードウェアから付ける（下記）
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
2. **組み合わせの決定**（`plan.py` → `plan.json`）。下の「組み合わせ」を参照
3. **モデルの確認**。足りない GGUF・ベースモデルがあれば、一覧を出して止まる（`--skip-missing` で、足りない組を飛ばして測る）。`run.sh` は取得しない
4. **計測**（`measure.py`）。メモリ上限を付けて動かし、終わるまで待つ。sudo が使えれば `scripts/run_job.sh` でシステム側のユニット `qwen-bench-<端末名>` として、使えなければユーザーの systemd の一時的なサービス `qwen-bench-<端末名>.service` として動かす（`--job` で選べる。`--no-job` はこのシェルで直接、上限なし）
5. **集計**（`score.py` → `result.json`・`summary.md`・`sheet_<条件>_<集合>.jpg`）
6. **一覧の更新**（`report.py` → `doc/benchmarks.md`）

かかる時間の目安は、1 組あたり 5〜10 分（ロード約 80 秒、text-to-image 9 枚、参考画像あり 5 枚）。
組数は端末とメモリ上限で変わり、VRAM 16 GB・上限 43G の端末では、重なりを除いて 44 組（4〜7 時間）になる。

途中で止まっても、同じ `--date` で流し直せば、測定済みの組み合わせを飛ばして続きから測る。
画像やサーバーのログなどの生データは `outputs/bench/<端末名>-<日付>/` に残す（git では追跡しない）。

```bash
bench/plan.py --mem-high 43G --mem-max 44G                         # 測る組み合わせだけを見る
bench/run.sh --modes balance --no-same --conditions t2i             # balance の①②だけを、text-to-image だけで測る
bench/run.sh --date 20261113                                        # 中断した計測を続ける
bench/run.sh --try IQ2_XS:IQ2_XS,IQ2_S:IQ2_S                        # 予算に収まらなくても、指定した組を試し測りする
sudo systemctl stop qwen-bench-<端末名>                              # 計測を止める（--job user なら systemctl --user stop qwen-bench-<端末名>.service）
.venv/bin/python bench/report.py                                     # doc/benchmarks.md だけ作り直す
```

GPU が複数ある端末では、1 枚で測る。使う GPU は `CUDA_VISIBLE_DEVICES=1 bench/run.sh` のように選ぶ（既定は 0 番）。
端末名と VRAM の値はその 1 枚のもので、`env.json` にはすべての GPU と、どれを使ったか（`used`）を残す。

測るときは、ほかに GPU やメモリを使う作業を止めておく。計測用のサーバーはポート 8091 で起動するので、
Web アプリ用などでサーバーを動かしていれば先に止める（動いていると、起動できずに失敗として記録される）。

## 組み合わせ

`plan.py` が、setup.sh と同じ `--mode` の予算（`scripts/autoconfig.py` の `RUN_MODES`。RAM と VRAM の割合）で決める。

| 集合 | いつ | 中身 |
|---|---|---|
| ① TE 固定・DiT 可変（`<mode>:te-fixed`） | モードごと（accuracy・balance） | 基準の組の TE に固定し、予算に収まる DiT をすべて |
| ② DiT 固定・TE 可変（`<mode>:dit-fixed`） | モードごと | 基準の組の DiT に固定し、予算に収まる TE をすべて |
| ③ 同じ量子化の組（`same`） | 1 回だけ | DiT と TE が同じ量子化の組で、accuracy の予算に収まるものすべて |
| 試し（`try`） | `--try` を付けたとき | 指定した組（`DIT:TE`）。予算に収まるかによらず測る（#128） |

- **基準の組**: setup.sh がそのモードで選ぶ組（`autoconfig.choose`）。予算に収まる組のうち、推定の画質が最も高いもの。
  段 A（DiT が Q6_K 以上、TE が IQ4_XS 以上）を優先する。単に「最高精度」を固定すると、片方が BF16 になり、もう片方は IQ2 系しか収まらない、ということが起こりうる。それを避けるため、この組を基準にする
- **③を分ける理由**: ①②は、モードの予算によって固定する側（基準の組）が変わる。③は組が決まっているので、モードで変わらない
- **予算の基準**: 計測のジョブのメモリ上限（MemoryHigh・MemoryMax の小さいほう）を総容量の代わりにする。setup.sh を `scripts/run_job.sh` から起動したときと同じ扱いで、上限を超える組を選ばないため。`--no-job` なら端末の総容量
- **オフロード方式**: 組ごとに、予算に収まるうち最も速いもの（setup.sh と同じ）
- **試し測り**: 予算に収まる組が無い端末（VRAM 8 GB・RAM 20 GB など）で、小さい組が実際に動くかを確かめるためのもの。オフロード方式は VRAM の予算（accuracy）に収まるうち最も速いもので、RAM の予算は見ない。予算に収まらない組は、サーバーを `QWEN_IGNORE_BUDGET=1`（DiT・TE・オフロード方式をすべて固定したときだけ効く）で起動して測る。メモリ上限は同じように付けるので、足りなければ失敗として残る
- **重なり**: 同じ組（DiT・TE・オフロード方式）が複数の集合に入っても、測るのは 1 回。結果の `sets` に、入っていた集合をすべて残す
- **測る量子化の範囲**: 自動では選ばない量子化（IQ3・IQ2 系）も、予算に収まれば測る。TE の BF16 は GGUF の `TE-BF16.gguf`（setup.sh と同じ）。
  2026-11-15 より前の結果の TE の BF16 は、ベースモデルの safetensors（`BF16-safetensors`）で測っている
- **サーバーに渡す値**: 組を `QWEN_QUANT`・`QWEN_TE_QUANT`・`QWEN_OFFLOAD` で固定し、`QWEN_MODE=accuracy` で起動する（どの組も accuracy の予算に収まる）
- **画質の基準**: 測った組のうち推定の画質が最も高い組（BF16 × BF16 が収まればそれ）。DiT と TE の両方の量子化による劣化を、この組との PSNR・SSIM で表す

## モデルの用意

`run.sh` はモデルを取得しない。公開している GGUF（[`yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF`](https://huggingface.co/yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF)。
リビジョンは `scripts/autoconfig.py` で固定）と、ベースモデル（`Qwen/Qwen-Image-2.1`。設定類だけ、約 16 MB）を先に用意する。
重み（DiT・TE・TE のビジョン部・VAE）はすべて GGUF のリポジトリのものを使う。
大容量の HDD に一度取得しておき、計測する端末へはコピーする運用にする。

```bash
bench/models.sh fetch --dest /media/<HDD>/hub   # 回線のある端末で、HDD に取得する（GGUF のリポジトリ約 114 GB と、ベースモデルの設定類約 16 MB）
bench/models.sh copy /media/<HDD>/hub           # 計測する端末で、HDD からこの端末の HF キャッシュへコピーする
bench/models.sh import /media/<HDD>/<控え>        # リポジトリをそのまま並べた控え（BACKUP-INFO.txt・SHA256SUMS 付き）から取り込む
bench/models.sh check                           # 揃っているか確かめる（ファイルの大きさも見る）
```

- `import` は、ベンチで使うファイル（DiT 10 種・TE 10 種・`mmproj-F16.gguf`・`vae/`、約 114 GB）だけを取り込み、コピーした中身の SHA256 を照合する（`--all` で控えの全ファイル）。
  取り込み先の空きが足りなければ、コピーする前に止まる。`--dest <hub>` で取り込み先を変えられ、その場合は計測のときも `HF_HUB_CACHE=<hub>` を付ける

- `copy` は `blobs/` の実体を写す（HF キャッシュの `blobs/` がほかのキャッシュへのリンクになっている端末でも、リンクではなく中身が移る）
- 取得は失敗したら 5 回までやり直し、2 回目からは xet を使わず HTTP で取る（`DOWNLOAD_RETRIES`・`HF_HUB_DOWNLOAD_TIMEOUT`）

## 条件

条件は `measure.py` の `CONDITIONS` で固定している。端末をまたいで比べるため、変えるときは `SCHEMA` を上げ、この節も直す。
今の `SCHEMA` は 2（#106。DiT × TE を `--mode` の予算で選ぶ）。1（DiT の量子化 × オフロード方式の総当たり。TE は BF16、GGUF は旧配布元）の結果は消した。`bench/report.py` は schema 1 の結果を載せない。

| 条件 | 画像 | ステップ | CFG | プロンプト | シード | 枚数 |
|---|---|---:|---:|---|---|---:|
| `t2i`（text-to-image） | 1024×1024 | 8 | 1.0 | リンゴ・カフェ・水彩の山と湖・老人の肖像 | 1, 2 | 8 |
| `ref`（参考画像 1 枚） | 参考画像に合わせる（1024×1024） | 8 | 1.0 | リンゴを洋梨に替える・テーブルを白い大理石にする | 1, 2 | 4 |

- モデルは Turbo 版（`yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF`。リビジョンは `scripts/autoconfig.py` で固定）。ネガティブプロンプトは空白 1 文字
- 参考画像は [assets/ref_apple.jpg](assets/ref_apple.jpg)。`t2i` のリンゴのプロンプトで生成した画像（RTX 3060 の端末、Turbo 版・Q8_0・full-layer・シード 1）。
  はじめは生成したカフェの画像で「雪の夜にする」「椅子に猫を足す」を試したが、Turbo 版の 8 ステップでは指示が効かず、
  元の画像の色調が強まるだけだった（量子化・`QWEN_PREFIX_KV` を変えても同じ）。リンゴを洋梨に替える指示は効いたので、こちらにした
- 各条件の最初に、計測しない 1 枚（シード 0）を生成して、CUDA グラフの取り込みなどを済ませてから測る
- 生成が途中で止まったもの（サーバーのログが 90 秒進まない）は失敗として数え、サーバーを起動し直して次へ進む。VRAM 不足（HTTP 500）も失敗として数える
- メモリ上限は、計測の直前に空いている RAM に合わせて決める（MemoryMax = min(48G, MemAvailable − 4G)、MemoryHigh = MemoryMax − 1G、スワップ 0）。MemoryHigh を超えると処理を遅くされ、スワップ 0 ではプロセスと共有メモリの分は取り戻せないので、MemoryMax に近づけている。VM などがメモリを使っている端末でも、ほかを圧迫しないため。上限を超えるとユニットごと止められ、その組み合わせは途中までの記録になる

## 記録する項目

`result.json` の `runs[].scores.<条件>` に、組み合わせ×条件ごとに入る。組み合わせは `runs[].quant`（DiT）・`te_quant`（TE。`BF16-safetensors` は 2026-11-15 より前の、ベースモデルの safetensors）・`offload` で、入っていた集合は `runs[].sets`、見積もり（VRAM・RAM・推定の画質）は `runs[].estimate`。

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
| RAM ピーク | `ram_peak_mib` | ユニットの中なら cgroup の anon＋shmem（プロセスと共有メモリ）。`--no-job` なら端末全体の使用量。どちらかは `runs[].ram_source`。ロードとウォームアップの間の値は含めない |
| ロード中のピーク | `runs[].load`・`warmup_ram_peak_mib` | ロード中（`load`。VRAM・RAM）と、条件ごとのウォームアップ中（RAM）のピーク。画像ごとの値とは分けて記録する（#111） |
| 起動前の RAM | `runs[].before` | サーバーを起動する直前の RAM と、直前の組のメモリの解放を待った秒数（`settle_sec`）。計測を始めたときより 1 GiB 以上多いまま 120 秒たつと `settled` が false |
| スワップ | `swap_used_max_mib` | 端末全体のスワップ使用量の最大 |
| 画質 | `psnr`・`ssim` | 端末内で推定の画質が最も高い組（`reference`。BF16 × BF16 が測れればそれ）と、同じプロンプト・シードの画像を比べた平均。完全に同じ画像は `identical` に数える |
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
├── models.sh         # モデルの用意（HDD への取得・HDD からのコピー・確認）
├── collect_env.sh    # 環境情報 → env.json
├── plan.py           # 測る組み合わせ → plan.json
├── measure.py        # 計測（条件の定義もここ）
├── score.py          # 集計 → result.json・summary.md・sheet_<条件>_<集合>.jpg
├── report.py         # bench/results/ → doc/benchmarks.md
├── tests/            # plan.py の単体テスト（.venv/bin/python -m pytest bench/tests）
├── assets/           # 計測に使う参考画像
├── results/<端末名>-<日付>/
│   ├── env.json      # 環境情報
│   ├── plan.json     # 集合ごとの基準の組・予算、測った組み合わせ、外した組み合わせ
│   ├── result.json   # 計測結果
│   ├── summary.md    # 結果の要約（score.py が生成）
│   ├── notes.md      # 所見（任意・手で書く）。あれば summary.md と doc/benchmarks.md からリンクする
│   └── sheet_*.jpg   # 集合ごとに、組み合わせを並べた画像
├── turbo_compare/    # UC 版と Turbo 版の比較（doc/turbo-compare.md）
└── quant_bench/      # 参考画像ありの量子化×オフロードの比較・UC 版 50 ステップ（doc/how-it-works.md）
```
