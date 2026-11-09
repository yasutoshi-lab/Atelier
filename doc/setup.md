# 導入とトラブル対処

## setup.sh で導入から起動までまとめて行う

リポジトリ直下の `./setup.sh` を 1 回流すと、次の 4 段を順に進める。

| 段 | 中身 | 2 回目以降 |
|---|---|---|
| 1. `.venv` の構築 | `scripts/setup.sh`。ドライバに合う vLLM・PyTorch のビルドを選んで入れる（[下記](#setupsh-が選ぶビルド)） | 同じビルド・同じ依存（`requirements.txt`・`plugin/pyproject.toml`）なら飛ばす |
| 2. モデルの選択 | `scripts/autoconfig.py`。端末の VRAM・RAM から量子化・オフロード方式を選び、見積もりの表を出す | 毎回出す |
| 3. 取得 | `scripts/download.sh`。選んだ GGUF とベースモデルを HF キャッシュへ。取得する前に、要る容量・空き・所要時間の目安を出して確認する | 取得済みなら飛ばす |
| 4. サーバーの起動 | `scripts/serve.sh`。既定はこの端末で動かし続け、Ctrl-C で止まる | 同じポートでサーバーが動いていれば起動しない |

```bash
./setup.sh                  # 全部
./setup.sh --yes            # 取得の確認を省く（端末から流さないとき・自動化するときは必須）
./setup.sh --background     # サーバーを裏で起動し、受付できるまで待って終わる（ログは logs/serve-<日時>.log。止めるときは表示される kill を使う）
./setup.sh --no-serve       # 取得まで
./setup.sh --no-download    # 取得しない（取得済みのモデルで起動する）
./setup.sh --detect         # 端末の判別と、選ぶモデルを表示するだけ（.venv が無ければ判別だけ）
./setup.sh --port 8092      # サーバーのポート（既定 8091）
./setup.sh --recreate       # .venv を作り直す（--reinstall・--variant cu129 も scripts/setup.sh に渡す）
```

- モデル・量子化・オフロード方式は、環境変数 `QWEN_MODEL`・`QWEN_QUANT`・`QWEN_OFFLOAD` で固定できる（`serve.sh` と同じ）
- 取得の確認は、端末から流したときだけ出す。パイプや systemd など端末の無いところでは、`--yes` を付けないと取得の前で止まる。
  空きが要る容量＋1 GB に満たないときは、確認の前に止まる
- Web UI はサーバーを起動しない。サーバーとは別に `.venv/bin/python scripts/webui.py` で起動する
- 各段は単独でも使える（`scripts/setup.sh`・`python3 scripts/autoconfig.py`・`scripts/download.sh`・`scripts/serve.sh`）

## setup.sh が選ぶビルド

vLLM と PyTorch は CUDA のバージョンごとに別のビルドが配布されている。`setup.sh` はドライバが対応する CUDA のバージョンを読み、
合うビルドを `.venv` に入れる。端末に依存しないもの（vllm-omni・vllm-gguf-plugin・huggingface_hub・`plugin/`）は `requirements.txt` で固定している。
CUDA Toolkit は要らない。CUDA のランタイムは PyTorch とともに `.venv` に入るので、必要なのは NVIDIA ドライバだけだ。

| ドライバの対応 CUDA | 選ぶビルド | vLLM 0.32.0 | PyTorch 2.13.0 |
|---|---|---|---|
| 13.0 以上（ドライバ 580 以上） | `cu130` | PyPI の標準版 | cu130 版 |
| 12.0〜12.9 | `cu129` | GitHub リリースの `+cu129` 版 | cu129 版 |
| 12.0 未満 | 中止 | 配布物なし | |

CUDA 12.0〜12.8 のドライバでは、警告を出したうえで `cu129` を入れる。CUDA 12 系のビルドは同じ 12 系の古いドライバでも動くという
互換の仕組み（マイナーバージョン互換）に頼るためで、動かなければドライバを 575 以上に上げる。
compute capability 8.0 未満の GPU・Jetson・glibc 2.28 未満・x86_64 と aarch64 以外の CPU では、入れる前に止める。

入れ終わると GPU で BF16 の行列積を 1 回流して確かめ、判別結果と入った版を `.venv/device-profile.json` に残す。
既存の `.venv` が別のビルドで作られていれば、自動で作り直す。

```bash
scripts/setup.sh --detect          # 判別結果だけ表示
scripts/setup.sh --dry-run         # 空の一時環境で依存を解決し、入る版を表示するだけ
scripts/setup.sh --variant cu129   # ビルドを手動で指定
scripts/setup.sh --recreate        # .venv を作り直す
```

実機で構築まで通したのは、`cu130`（ドライバ 580・620、RTX 4090 Laptop・RTX 3060）と `cu129`（ドライバ 575、RTX A6000）。どちらも GPU での確認まで通った（2026-11-09）。

## download.sh が取得するもの

`download.sh` は、`autoconfig.py` が選んだ量子化の GGUF を 1 つ（既定は Q5_K_M）と、ベースモデルの DiT 以外（約 18 GB）を HuggingFace のキャッシュへ取得し、
GGUF を配布元の `SHA256SUMS` と照合する。量子化を固定したいときは `QWEN_QUANT=Q4_K_M scripts/download.sh` のように指定する。
GGUF は既定で Turbo 版（`abenzerps/Qwen-Image-2.1-Turbo-Quantized` のリビジョン `24d33dd`）を取得する。
UC 版は `QWEN_MODEL=uc scripts/download.sh` で、リビジョン `7959e65` に固定して取得する（配布元の `main` は Turbo 版に差し替わっている。#5）。
回線によっては、HuggingFace の xet 方式の取得が途中で止まる。そのときは `HF_HUB_DISABLE_XET=1` を付けて HTTP で取り直す。

`HF_HOME` や `HF_HUB_CACHE` でキャッシュの場所を変えるなら、`download.sh` と実行時の両方で同じ値にする。
後述の `run_job.sh` はこれらの変数を引き継がない。

## うまく動かないとき

- **「GPU デバイスが検出できませんでした」で止まる** → メッセージに原因が出る。nvidia-smi が無い（ドライバ未導入）、
  ドライバと通信できない（読み込まれていない・更新後に再起動していない）、GPU が 1 枚も見えない、`CUDA_VISIBLE_DEVICES` に当てはまる GPU が無い、の 4 通り
- **「この端末に収まる組み合わせがありません」で止まる** → VRAM がおよそ 8 GB 未満か、RAM が足りない（te-layer で約 24 GiB、full-layer で約 31 GiB が目安）。
  `python3 scripts/autoconfig.py` で各組み合わせの見積もりを確かめる
- **起動中に `CUDA out of memory`** → ほかのプロセスが GPU を使っているか、見積もりより大きい画像を作ろうとしている。
  `nvidia-smi` で空きを確かめ、必要なら `QWEN_QUANT` で一段小さい量子化を指定する
- **`Following weights were not initialized from checkpoint`、full-layer で `misaligned address`、または Q5_K_M・Q4_K_M で
  `Split sizes add up to 12288`** → `plugin/` が入っていない。`scripts/setup.sh` をもう一度流す
- **「GGUF がキャッシュにありません」・`LocalEntryNotFoundError`** → 使う量子化のファイル（またはベースモデル）を取得していない。
  `scripts/download.sh` を流す（量子化を固定しているなら同じ `QWEN_QUANT` を付ける）
- **`cli.py` が「サーバーに接続できません」で終わる** → `scripts/serve.sh` がまだロード中か、起動していない。`/health` が 200 になるまで待つ。
  Web UI では、画面上部の状態が 🟢 になるまで待つ（🔴 ならログの末尾に原因が出る）
- **`download.sh` が `404 Client Error` / `Entry Not Found` で止まる** → 配布元がリビジョン `7959e65` を消した可能性がある。
  取得済みのファイルはキャッシュに残っていれば使える
- **Blackwell の GPU（RTX PRO 6000 など）とドライバ 575 で、サーバーが最初の生成（`dummy run`）で落ちる**（終了コード -4・-11、
  ログに `Segfault encountered` と `cuModuleLoadData`）→ Triton が Blackwell 向けに使う `ptxas-blackwell` が CUDA 13.1 版で、
  CUDA 12.x のドライバでは作ったカーネルを読み込めない。`serve.sh` は、ドライバが CUDA 13 未満なら `.venv` の CUDA 12.9 版の `ptxas` を
  `TRITON_PTXAS_BLACKWELL_PATH` に設定して避ける。`generate.py` などで vLLM を直接使うときは、同じ環境変数を自分で付けるか、ドライバを 580 以上に上げる
- **`setup.sh` が「torch から GPU が見えません」で止まる** → ドライバとビルドの組み合わせが合っていない。`--detect` の結果を見て、
  必要なら `--variant` で指定し直す

ここにない問題は issue で報告する。テンプレート（Bug report・Installation など）を選ぶと、必要な項目が出る。
環境の欄には `scripts/collect_env.sh` の出力を貼る。OS・GPU・ドライバ・パッケージの版・コミット・`autoconfig.py` の選択結果をまとめて出す
（`.venv` を作る前でも動く。ホスト名は出さず、ホームディレクトリは `~` に置き換える）。

## 長いジョブを systemd で動かす（任意）

GNOME などのデスクトップ環境では、メモリが逼迫すると systemd-oomd がデスクトップのセッションごとプロセスを止めることがある。
`scripts/run_job.sh` は、ジョブを `sudo systemd-run` でログインセッションの外に起動し、メモリ上限（`MemoryHigh=44G`・`MemoryMax=48G`）を付ける。
上限値は RAM 64 GB の環境に合わせてある。既定の full-layer はプロセスと共有メモリで約 30 GiB 使い、32G 程度の上限では余裕が少ない（32G では te-layer の Q8_0 でもスワップに入って遅くなった）。環境変数 `MEM_HIGH`・`MEM_MAX`・`MEM_SWAP_MAX`（既定は `infinity`。`0` にするとスワップを使わず、上限を超えたら止められる）で変えられる。モデル・量子化・オフロード方式、参考画像の K/V の持ち方は `QWEN_MODEL`・`QWEN_QUANT`・`QWEN_OFFLOAD`・`QWEN_PREFIX_KV` を付ければジョブへ渡す（ほかの環境変数は `HOME`・`PATH` だけ渡す。ジョブには `HF_HUB_OFFLINE=1` を付けるが、`./setup.sh` は取得の段だけ外す）。sudo の権限が要る。

```bash
scripts/run_job.sh qwen-serve scripts/serve.sh 8091   # 既定の Q5_K_M・full-layer。ログは logs/qwen-serve-<日時>.log
scripts/run_job.sh qwen-serve ./setup.sh --yes        # 構築・取得からまとめて（--background は付けない。ジョブが終わると裏のサーバーも止められるため）
scripts/run_job.sh qwen-webui .venv/bin/python scripts/webui.py   # Web UI（サーバーとは別のジョブ）
QWEN_OFFLOAD=te-layer QWEN_QUANT=Q8_0 scripts/run_job.sh qwen-serve scripts/serve.sh 8091   # text-to-image だけで速さを優先するとき
QWEN_PREFIX_KV=fp8 scripts/run_job.sh qwen-serve scripts/serve.sh 8091   # 参考画像を 3 枚使うとき
sudo systemctl stop qwen-serve                        # 止める
```

## ディレクトリ構成

```
.
├── setup.sh            # 入口。.venv の構築 → モデルの選択 → 取得 → サーバーの起動を 1 回で行う
├── scripts/
│   ├── setup.sh        # .venv の構築（ドライバに合うビルドを選ぶ。./setup.sh の 1 段目）
│   ├── autoconfig.py   # CPU・RAM・VRAM の検出と、量子化・オフロード方式の自動選択
│   ├── collect_env.sh  # issue に貼る環境情報の収集
│   ├── download.sh     # HF キャッシュへの取得と SHA256 照合
│   ├── serve.sh        # OpenAI 互換サーバー
│   ├── cli.py          # 対話 CLI・非対話の連続生成
│   ├── describe.py     # 画像の説明文を作る CLI（/v1/images/describe）
│   ├── translate.py    # プロンプトを日本語↔英語に翻訳する CLI（/v1/text/translate）
│   ├── webui.py        # Web UI（Gradio）。サーバーの起動・停止もできる
│   ├── imageedit.py    # webui.py の「編集」タブ用。送る画像（印・マスク）とプロンプトを作る
│   ├── server_info.py  # webui.py の状態表示用。logs/server.json と /health からサーバーの状態・構成を読む
│   ├── outputs_browser.py # webui.py の「履歴」タブ用。outputs/ の画像と history.jsonl を読む
│   ├── imagegen.py     # cli.py と webui.py が共有する API 呼び出し・保存処理
│   ├── request.py      # API へ 1 回だけ送るクライアント
│   ├── generate.py     # オフライン生成
│   └── run_job.sh      # systemd-run でメモリ上限を付けて起動（任意）
├── .github/ISSUE_TEMPLATE/ # issue のテンプレート（vLLM の構成に準拠）
├── bench/              # ベンチマーク（bench/README.md）
│   ├── run.sh          # 計測の入口。収まる量子化×オフロード方式をすべて測る
│   ├── collect_env.sh  # 計測結果と一緒に残す環境情報（JSON）。issue 用は scripts/collect_env.sh
│   ├── plan.py / measure.py / score.py / report.py # 組み合わせの決定・計測・集計・doc/benchmarks.md の生成
│   ├── assets/         # 計測に使う参考画像
│   ├── results/        # 端末ごとの結果（<端末名>-<日付>/）
│   ├── archive/        # bench/ を作る前の記録
│   ├── turbo_compare/  # UC 版と Turbo 版の比較（doc/turbo-compare.md）
│   └── quant_bench/    # 参考画像ありの量子化×オフロードの比較（doc/how-it-works.md）
├── plugin/             # vLLM-Omni 0.32.0 向けパッチ（vllm.general_plugins）
├── doc/                # 詳しい文書
├── prompts/sample.txt  # generate.py 用のプロンプト例（1 行 1 プロンプト）
├── requirements.txt    # 端末に依存しないパッケージ
├── outputs/            # 生成物（git 追跡外）
└── logs/               # run_job.sh のログ（git 追跡外）
```
