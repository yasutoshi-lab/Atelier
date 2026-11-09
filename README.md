# Atelier-with-Qwen

A dedicated image-processing repository for image generation, image editing, captioning, and prompt translation using Qwen-Image.

> [!IMPORTANT]
> **ライセンスは 2 つある。** このリポジトリのコードは [Apache License 2.0](LICENSE)。モデル（Qwen-Image-2.1・Turbo・GGUF 版）は
> [Qwen Research License](https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo/blob/main/LICENSE) で、**非商用（研究・評価目的）に限る**。
> モデルで作った生成物（生成画像・編集画像・画像の説明文・プロンプトの訳文）も、商用目的では作れない・使えない。詳しくは [LICENSE-MODEL.md](LICENSE-MODEL.md)。

画像生成モデル Qwen-Image-2.1 の GGUF 版を、NVIDIA GPU 1 枚で vLLM-Omni 0.32.0 に載せて動かすための環境一式。
OpenAI 互換 API・対話 CLI・Web UI・バッチ生成のスクリプトを含む。同じサーバーで画像の説明文（image-to-text）、生成した画像の編集、プロンプトの翻訳（日本語↔英語）もできる（サーバーの再起動は要らない）。

DiT の GGUF は、既定で Turbo 版（`abenzerps/Qwen-Image-2.1-Turbo-Quantized` のリビジョン `24d33dd`）を使う（2026-11-08 から）。
少ないステップ向けに調整された版で、8 ステップ・CFG 1.0 で仕上がる（text-to-image・1024×1024・Q8_0 で 1 枚 13 秒）。
CLI・Web UI のステップ数と CFG の既定値もこれに合わせてある。
以前の既定だった UC 版（`abenzerps/Qwen-Image-2.1-Uncensored-Quantized` のリビジョン `7959e65`。50 ステップ・CFG 4.0 向け）は、
`QWEN_MODEL=uc ./setup.sh`（または `QWEN_MODEL=uc scripts/serve.sh`）で選べる。2 つの違いは [UC 版と Turbo 版の比較](doc/turbo-compare.md) を参照。

既定では、量子化 Q5_K_M と、DiT と text encoder を 1 層ずつ CPU から GPU へ送るオフロード（full-layer）で起動する。
参考画像からの生成を VRAM 16 GB で動かすための選択で、UC 版・参考画像あり・CFG 4.0・1184×896・50 ステップで 1 枚 135 秒、
VRAM のピークは 11,151 MiB だった（RTX 4090 Laptop）。この組み合わせが収まらない端末では、CPU・RAM・VRAM から
収まる量子化とオフロード方式を自動で選ぶ。text-to-image だけなら、`QWEN_QUANT=Q8_0 QWEN_OFFLOAD=te-layer` のほうが速い
（UC 版・1024×1024・50 ステップで 1 枚 83〜123 秒）。
vLLM-Omni 0.32.0 のままではこの構成で動かないので、`plugin/` のパッチで補っている。
GGUF の配布元は 2026-11-04 に Turbo 版へ改名・差し替えされたため、どちらの版もリビジョンに固定して取得し、
サーバーにはキャッシュ内のパスを渡している（#5・#6）。

> [!WARNING]
> モデルのライセンスは Qwen Research License で、商用利用には制限がある。また、この GGUF 版は安全チェッカーと
> コンテンツフィルタを外した版で、プロンプトどおりに何でも生成する。生成物の責任は利用者が負う。
> 実在の人物や他者の著作物に関わる生成、住んでいる国・地域の法令に触れうる生成はしないこと。

## 動作要件

- Linux（x86_64 / aarch64、glibc 2.28 以上）、[uv](https://docs.astral.sh/uv/)
- NVIDIA GPU（compute capability 8.0 以上、VRAM 8 GB 以上）と、対応 CUDA 12.0 以上のドライバ。CUDA Toolkit は不要
- RAM 32 GB 以上、ディスク 31〜41 GB（モデル 22〜32 GB と `.venv` 約 9 GB。量子化によって変わる）

## クイックスタート

```bash
git clone <このリポジトリ> Atelier-with-Qwen && cd Atelier-with-Qwen
./setup.sh      # .venv の構築 → 端末に合うモデルの選択 → 取得（約 22〜32 GB。容量を出して確認する）→ サーバーの起動
```

`./setup.sh` は 1 回で、ドライバに合う vLLM・PyTorch の `.venv` への導入、端末の VRAM・RAM に合う量子化・オフロード方式の選択、
そのモデルの取得、サーバーの起動（ロードに約 50 秒）まで進める。サーバーはこの端末で動き続け、Ctrl-C で止まる。
2 回目以降は、`.venv` の作り直しもダウンロードもせずにサーバーを起動する。
裏で起動したいときは `--background`、取得の確認を省くときは `--yes`、途中まで（取得まで）なら `--no-serve`。
選ばれる組み合わせだけを見るときは `./setup.sh --detect`（[詳しく](doc/setup.md#setupsh-で導入から起動までまとめて行う)）。

別のターミナルで画像を作る。

```bash
.venv/bin/python scripts/cli.py "A ceramic teapot on a wooden table" -n 2
# -> outputs/<日時>_cli/001_seed<シード>.png, 002_seed<シード>.png
```

参考画像を渡すと、参考画像とプロンプトから画像を作る（`--image` は最大 4 回。Web UI にも入力欄がある）。
既定の Q5_K_M・full-layer のサーバーならそのまま使える（[使い方](doc/usage.md#参考画像から生成する)）。

```bash
.venv/bin/python scripts/cli.py --image photo.png "Turn this into a snowy winter scene at night" --negative-prompt " "
```

同じサーバーのまま、画像の説明文も作れる（image-to-text。text encoder の Qwen3-VL を使い回すので読み込み直しは要らないが、
既定の構成で 1 秒に 3 トークンほどと遅い。[使い方](doc/usage.md#画像の説明文を作るimage-to-text)）。

```bash
.venv/bin/python scripts/describe.py photo.png -p "この画像を詳しく説明してください。"
```

ブラウザから使うときは、サーバーとは別に Web UI を立ち上げ、起動時に出る `http://<この端末の IP>:7860` を開く。同じ LAN の別の PC からも開ける。
日本語のプロンプトは「英語に翻訳」ボタン（CLI は `scripts/translate.py`）で英語にすると、指示に従いやすくなる（[使い方](doc/usage.md#プロンプトを翻訳する日本語英語)）。
生成した画像は、Web UI の「編集」タブで指示どおりに直せる。編集する場所は、画像の上に赤いブラシで囲んで指定できる（[使い方](doc/usage.md#生成した画像を編集する編集タブ)）。
Web UI はサーバーを起動・停止しない（画面上部にサーバーの状態とモデル・量子化を出すだけ）。サーバーは `./setup.sh` か `scripts/serve.sh` で起動する。
UI には既定で認証がないので、ほかの人もいるネットワークでは `--auth-file` でログインを付ける
（この端末だけで使うなら `--host 127.0.0.1`。[詳しく](doc/usage.md#別のマシン同じ-lanから使う)）。

```bash
.venv/bin/python scripts/webui.py
```

デスクトップ環境（GNOME など）で使うときは、メモリ上限を付けてログインセッションの外で起動する。
メモリが逼迫したときに、systemd-oomd がデスクトップごと止めるのを避けるため（[詳しく](doc/setup.md#長いジョブを-systemd-で動かす任意)）。
sudo の権限が要る。

```bash
scripts/run_job.sh qwen-serve ./setup.sh --yes    # サーバー（上限は MemoryHigh 44G・MemoryMax 48G）。--background は付けない
scripts/run_job.sh qwen-webui .venv/bin/python scripts/webui.py
sudo systemctl stop qwen-serve qwen-webui        # 止める
```

GPU やドライバが見つからない端末、収まる組み合わせが無い端末では、原因を表示して止まる。

## 文書

- [使い方](doc/usage.md) — API（curl・OpenAI SDK）、対話 CLI、Web UI、参考画像からの生成、オフライン生成、パラメータ
- [仕組み](doc/how-it-works.md) — 量子化とオフロード方式の自動選択、パッチの内容、実測、検証の範囲
- [UC 版と Turbo 版の比較](doc/turbo-compare.md) — 同じ条件・プロンプト・シードでの生成物と生成速度の違い（Q8_0）、既定の構成（Turbo 版）での参考画像 1〜3 枚の検証
- [端末ごとの生成速度](doc/benchmarks.md) — 端末ごとに、収まる量子化×オフロード方式をすべて測った生成時間・メモリ・画質（測り方は [bench/README.md](bench/README.md)）
- [新しい端末でベンチマークを測る](doc/benchmark-guide.md) — セットアップから計測・結果の PR までの手順と、sudo が無い・GPU が複数・回線が遅いなど端末ごとの注意
- [導入とトラブル対処](doc/setup.md) — `setup.sh` が選ぶビルド、エラーごとの対処、ディレクトリ構成
- [Web UI の機能要件と画面設計](doc/design/ui-requirements.md) — #34 で作り直す Web UI の要件（GitHub ログイン・待ち行列・ライブラリ）と、PC・モバイルの画面モック（[doc/design/mocks/](doc/design/mocks/README.md)）
- [アプリケーション化の設計](doc/design/app-architecture.md) — Next.js・FastAPI・PostgreSQL・vLLM の構成、ジョブの待ち行列、認証、DB、API、3 通りの起動（実装の順番は [実装計画](doc/design/app-implementation-plan.md)）

## ライセンス

| 対象 | ライセンス | 商用利用 |
|---|---|---|
| このリポジトリのコード・文書 | [Apache License 2.0](LICENSE) | できる（Apache-2.0 の条件に従う） |
| モデル（`Qwen/Qwen-Image-2.1`・`Qwen/Qwen-Image-2.1-Turbo`・GGUF 版）と、モデルで作った生成物 | [Qwen Research License](https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo/blob/main/LICENSE) | できない（研究・評価目的に限る） |

モデルの重みは含まない。`download.sh` が各配布元から取得するので、利用者は配布元の条件に従う。
生成物も商用目的では作れない・使えない、というのはこのリポジトリの読み方（生成物を作るにはモデルを使うため）。
要点と注意は [LICENSE-MODEL.md](LICENSE-MODEL.md) にまとめた。商用で使えるかは条文を読み、必要なら専門家に相談する。
