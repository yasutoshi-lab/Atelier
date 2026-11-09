# 新しい端末でベンチマークを測る

新しい端末を手に入れたときに、その端末で `bench/run.sh` を流し、結果をこのリポジトリに入れるまでの手順。
ssh でつないだ端末で作業し、手元の機械を止めても計測が進むようにする前提で書く。

1〜3 章は初めて測るときに通して読む。4 章以降は、つまずいたときや結果をリポジトリに入れるときに引けばよい。
何を・どの条件で測るか（条件・指標・完全精度の扱い・端末名の規則）は [bench/README.md](../bench/README.md) にあり、ここでは繰り返さない。
結果の一覧は [端末ごとの生成速度](benchmarks.md)。

## 1. 流れは「clone → `setup.sh` → `bench/run.sh`」で、結果は端末名のディレクトリにそろう

`bench/run.sh` を 1 回流すと、その端末に収まる量子化×オフロード方式をすべて選び、足りないモデルを取得して測り、
`bench/results/<端末名>-<日付>/` に保存して `doc/benchmarks.md` を作り直す。Q8_0 で VRAM 不足が無ければ、
続けて完全精度（公式の Qwen-Image-2.1-Turbo の BF16）も取得して測る。端末名は CPU・RAM・GPU・CUDA から自動で付き、ホスト名は使わない。

かかる時間とディスクの目安は次のとおり（2026-11 に測った 3 台の実績）。

| | 目安 |
|---|---|
| ディスク | 約 70 GB（GGUF 5 種類 26.5 GB、ベースモデル 18.9 GB、公式の BF16 の DiT 14.2 GB、`.venv` 約 9 GB） |
| 取得 | 回線しだい。50 MB/s なら 20 分、0.5〜1 MB/s なら丸一日 |
| 計測 | 1 組あたり、RTX 3060 で約 9 分、RTX PRO 6000 Blackwell で約 1.5 分。組数は端末によって 9〜18 組 |

## 2. 端末の上の tmux で流し、手元の機械を止めても進むようにする

ssh の接続が切れても計測が止まらないよう、端末の上で tmux を使う。始める前に次を確かめる。

- **GPU とメモリを使うほかの作業が無いこと**（`nvidia-smi`・`free -g`）。動いていると値が乱れる。共用の端末ではとくに注意する
- **ポート 8091 が空いていること**。Web UI などでサーバーを動かしていると、計測用のサーバーが起動できずに失敗として記録される（`--port` で変えられる）
- **ディスクに 70 GB ほど空きがあること**（HF のキャッシュ `~/.cache/huggingface` と、リポジトリの `.venv`）

### 手順

1. リポジトリを clone する。`gh` にログイン済みなら `gh repo clone yasutoshi-lab/Atelier-with-Qwen` が手早い

   ```bash
   mkdir -p ~/Documents/project && cd ~/Documents/project
   gh repo clone yasutoshi-lab/Atelier-with-Qwen && cd Atelier-with-Qwen
   ```

2. uv が無ければ入れる。`~/.local/bin` に入り、sudo は要らない

   ```bash
   command -v uv || curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

3. セットアップから計測までを流すスクリプトを置く。`outputs/` は git の追跡外なので、ここに置く。
   失敗した段は時間をおいてやり直し、日付は始めた日に固定する（日をまたいでも同じ結果のディレクトリに続きが入る）

   ```bash
   cat > outputs/bench-pipeline.sh <<'EOF'
   #!/usr/bin/env bash
   set -u
   cd "$(dirname "$0")/.."
   export PATH=$HOME/.local/bin:$PATH UV_HTTP_TIMEOUT=900
   DATE=${DATE:-$(date +%Y%m%d)}
   log() { echo "[$(date "+%F %T")] $*"; }
   log "開始（結果の日付 $DATE）"
   for i in 1 2 3 4 5; do
     log "setup.sh（$i 回目）"
     scripts/setup.sh && break
     [[ $i == 5 ]] && { log "PIPELINE_FAILED: setup.sh"; exit 1; }
     sleep 120
   done
   for i in 1 2 3; do
     log "bench/run.sh（$i 回目）"
     bench/run.sh --date "$DATE" && { log "PIPELINE_DONE"; exit 0; }
     sleep 300
   done
   log "PIPELINE_FAILED: bench/run.sh"
   exit 1
   EOF
   ```

4. tmux のセッションで流す。端末に合わせた環境変数（4 章）は、ここで頭に付ける

   ```bash
   tmux new-session -d -s qwen-bench \
     "bash outputs/bench-pipeline.sh 2>&1 | tee -a logs/bench-pipeline.log; read"
   ```

   GPU が 2 枚ある端末で 0 番だけを使い、xet を使わずに取得する例:

   ```bash
   tmux new-session -d -s qwen-bench \
     "CUDA_VISIBLE_DEVICES=0 HF_HUB_DISABLE_XET=1 bash outputs/bench-pipeline.sh 2>&1 | tee -a logs/bench-pipeline.log; read"
   ```

sudo がパスワードを求める端末でも、このまま流してよい。`bench/run.sh` は sudo が使えないと分かると、
ユーザーの systemd の一時的なサービスとして、同じメモリ上限を付けて計測する（`--job user`）。

## 3. 進み具合はログの区切りで見て、終わりは `PIPELINE_DONE` で判断する

画面を見るなら `tmux attach -t qwen-bench`（抜けるときは Ctrl-b d）。ログは `logs/bench-pipeline.log` に残る。
区切りの行だけを拾うと、どこまで進んだかが分かる。

```bash
tr '\r' '\n' < logs/bench-pipeline.log | grep -E '^\[20|== 取得|: OK$|== 計測|起動しました|^  (ready|exited) |MEASURE_DONE|^完了|^エラー'
```

| ログの行 | 意味 |
|---|---|
| `== 取得: Q8_0（1 回目）` | GGUF を取得している。回数が増えていれば、取得が失敗してやり直している |
| `qwen-image-2.1-turbo-Q8_0.gguf: OK` | 取得したファイルの SHA256 が配布元の値と合った |
| `[Q8_0_full-layer] 起動しました` → `ready 84s` | その組み合わせのサーバーがロードを終えた。この後、生成を測る |
| `exited 26s サーバーが終了しました` | サーバーが落ちた。その組み合わせは失敗として記録され、次へ進む（4 章） |
| `== 完全精度（公式の Turbo 版の BF16）` | GGUF を測り終え、完全精度の段に入った。測らないときは理由が出る |
| `[...] PIPELINE_DONE` | 集計と `doc/benchmarks.md` の更新まで終わった |

取得の進み具合は、HF のキャッシュの大きさで見られる（`du -sh ~/.cache/huggingface/hub/models--abenzerps--Qwen-Image-2.1-Turbo-Quantized`）。

## 4. つまずいたときは、端末の状況から引く

端末の状況ごとに、何が起きて、どうするかをまとめる。

### sudo がパスワードを求める → そのままでよい（ユーザーの一時的なサービスで動く）

`bench/run.sh` が自動で `--job user` を選ぶ。ユーザーの systemd に memory コントローラが委譲されていれば、メモリ上限も効く
（`cat /sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service/cgroup.controllers` に `memory` があるか）。
`systemd-run --user --scope` は、端末によっては Permission denied で作れないため使っていない。

### GPU が 2 枚以上ある → `CUDA_VISIBLE_DEVICES=0` で 1 枚に絞る

計測は GPU 1 枚で行う。96 GB の GPU なら、最も重い BF16・オフロードなしでも VRAM は 33 GiB で、1 枚に余裕を持って収まる。
端末名の GPU の部分と VRAM の値は、選んだ 1 枚のものになる。`env.json` にはすべての GPU と、どれを使ったか（`used`）が残る。

### 取得が止まる・遅い → 最初から `HF_HUB_DISABLE_XET=1` を付ける

回線が 1 MB/s 前後の端末では、xet の取得が「connection struggling」のまま止まることがあった（ログの最後の行もファイルの大きさも増えない）。
`bench/run.sh` は失敗した取得を 2 回目から HTTP でやり直すが、止まったまま失敗しないこともあるので、遅い回線では最初から付けておく。
HTTP の読み取りの待ち時間は `HF_HUB_DOWNLOAD_TIMEOUT`（既定 120 秒）。短いと途中で諦め、次の回は最初から取り直してしまう。

止まった取得を手で止めてやり直すときは、取得途中のファイル（`*.incomplete`）を消す。**消すのは Qwen-Image のディレクトリの中だけにする。**
HF のキャッシュはほかのプロジェクトと共用で、キャッシュ全体を対象に消すと、ほかのモデルの取得途中のファイルまで消える（実際に一度起きた）。

```bash
find ~/.cache/huggingface/hub/models--abenzerps--Qwen-Image-2.1-Turbo-Quantized \
     ~/.cache/huggingface/hub/models--Qwen--Qwen-Image-2.1 \
     ~/.cache/huggingface/hub/models--Qwen--Qwen-Image-2.1-Turbo -name '*.incomplete' -print   # 一覧を見てから消す
```

### サーバーが最初の生成で落ちる（終了コード -4・-11）→ Blackwell と古いドライバ。`serve.sh` が自動で避ける

Blackwell の GPU（RTX PRO 6000 など）とドライバ 575（CUDA 12.9）の組み合わせで起きた。`serve.sh` が `.venv` の CUDA 12.9 版の `ptxas` を
`TRITON_PTXAS_BLACKWELL_PATH` に設定するので、いまのコードでは起きない。古いコードで測った結果は、生データを退避してから測り直す（5 章）。
詳しくは [導入とトラブル対処](setup.md#うまく動かないとき)。

### 参考画像ありで VRAM 不足が出る → その組み合わせの結果として記録される

12 GB の GPU の te-layer などで起きる。計測は止まらず、失敗として数えて次へ進む。VRAM 不足のあと、サーバーの `/health` が 503 になることがあり、
そのときは計測側がサーバーを起動し直す（`restarts` に数が残る）。Q8_0 で VRAM 不足があった端末では、完全精度は取得も計測もしない。

### RAM が少ない・VM などがメモリを使っている → 上限は空いている量から決まる

メモリ上限は、計測の直前の空き（MemAvailable）から `MemoryMax = min(48G, 空き − 4G)`、`MemoryHigh = MemoryMax − 1G` で決まる。
変えたいときは `MEM_MAX=40G MEM_HIGH=39G` のように付ける。上限を超えると、その組み合わせのサーバーごと止められ、失敗として記録される。

### 同じ構成の端末が 2 台ある → `--name` で付け分ける

自動の端末名は構成だけで決まるので、同じ構成なら同じ名前になる。`bench/run.sh --name <自動の名前>-b` のように末尾を足す。
ホスト名は渡さない（ホスト名と同じ名前を渡すと止まる）。

## 5. 途中で止まったら、同じ `--date` で流し直せば続きから測る

測り終えた組み合わせは、生データのディレクトリ `outputs/bench/<端末名>-<日付>/` に `<量子化>_<オフロード>.json` として残り、
流し直すと飛ばされる。取得済みのモデルも取り直さない。tmux のスクリプトは結果の日付を始めた日に固定しているので、
`DATE=20261109 bash outputs/bench-pipeline.sh` のように同じ日付を渡して流し直す。

**測り直したい組み合わせがあるときは、その JSON を別のディレクトリに退避してから流す。** 失敗した組み合わせも JSON が残るので、
原因を直したあとに退避しないと、測り直されない。

計測を止めるときは、動かし方に合わせて止める。

| 動かし方 | 止め方 |
|---|---|
| sudo が使える（`--job system`） | `sudo systemctl stop qwen-bench-<端末名>` |
| sudo が使えない（`--job user`） | `systemctl --user stop qwen-bench-<端末名>.service` |
| tmux ごと | `tmux kill-session -t qwen-bench`（計測のサービスは別に止める） |

計測用のサーバーを手で探して止めるときは、`pgrep -af '[v]llm serve'` のように書く。`pkill -f "vllm serve"` は自分のコマンド行にも当たり、
同じシェルのほかのコマンドまで止めてしまう。

## 6. 結果は手元に回収し、所見を書いてから PR にする

リポジトリに入れるのは `bench/results/<端末名>-<日付>/` の 7 ファイルだけ。画像やサーバーのログなどの生データは端末に残す（git の追跡外）。

1. 手元のリポジトリにブランチを切り、端末から結果を取ってくる。Azure Arc 経由の `scp` では `{a,b}` の展開が効かないので、1 ファイルずつ取る

   ```bash
   N=<端末名>-<日付>
   mkdir -p bench/results/$N
   for f in env.json plan.json plan_bf16.json result.json summary.md sheet_t2i.jpg sheet_ref.jpg; do
     scp <端末>:Documents/project/Atelier-with-Qwen/bench/results/$N/$f bench/results/$N/
   done
   ```

2. 並べた画像（`sheet_t2i.jpg`・`sheet_ref.jpg`）を開き、崩れや失敗が無いかを見る。参考画像ありで指示が効いているかもここで確かめる
3. 必要なら所見を `bench/results/$N/notes.md` に書く（任意）。置けば `summary.md` と `doc/benchmarks.md` から自動でリンクされる。
   ほかの端末の `notes.md` が書き方の例になる。単位は GiB にそろえ、MiB の値を GiB と書き間違えないよう、数値は `result.json` と照らし合わせる
4. 一覧を作り直し、ホスト名・IP が入っていないことを確かめる

   ```bash
   .venv/bin/python bench/report.py
   grep -rn -E '<ホスト名>|192\.168\.' bench/results/$N doc/benchmarks.md   # 何も出なければよい
   ```

5. コミットして PR にする。PR には、端末の構成と、推奨の構成（最も速い・画質が高いのはどれか）を書く

端末側の作業ツリーには、計測で作り直した `doc/benchmarks.md` などが未コミットの差分として残る。次に `git pull` やブランチの切り替えをするときは、
`git checkout doc/benchmarks.md` で戻してからにする。

## 用語

| 用語 | 意味 |
|---|---|
| オフロード方式 | 重みをどこに置くか。none は全部 GPU、te-layer は text encoder を層ごとに CPU から送る、full-layer は DiT も層ごとに送る |
| 完全精度（BF16） | 公式の `Qwen/Qwen-Image-2.1-Turbo` の DiT。量子化していない重みで、画質の基準になる |
| 端末名 | CPU_RAM_GPU_CUDA の形の呼び名（例: `i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130`）。決め方は [bench/README.md](../bench/README.md) |
| 生データ | 端末の `outputs/bench/<端末名>-<日付>/` に残る、組み合わせごとの JSON・画像・サーバーのログ。git には入れない |

## 困ったとき

このガイドで解決しないことは、issue に書く。測った結果の読み方や比べ方の相談は「⚡ Discussion on the performance」、
`bench/run.sh` やサーバーが落ちるなどの不具合は「🐛 Bug report」のテンプレートを使い、`scripts/collect_env.sh` の出力を貼る。

最終更新: 2026-11-09
