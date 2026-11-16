# 新しい端末でベンチマークを測る

新しい端末を手に入れたときに、その端末で `bench/run.sh` を流し、結果をこのリポジトリに入れるまでの手順。
ssh でつないだ端末で作業し、手元の機械を止めても計測が進むようにする前提で書く。

1〜3 章は初めて測るときに通して読む。4 章以降はつまずいたときや結果をリポジトリに入れるときに引けばよい。
何を・どの条件で測るか（組み合わせの決め方・条件・指標・端末名の規則）は [bench/README.md](../bench/README.md) にあり、ここでは繰り返さない。
結果の一覧は [端末ごとの生成速度](benchmarks.md)。

## 1. 全体の流れ

リポジトリを clone して `scripts/setup.sh` を流し、モデルを HDD からコピーしたあと、`bench/run.sh` を 1 回流す。
setup.sh の `--mode`（accuracy・balance）の予算で DiT × TE の組み合わせ（①TE 固定・②DiT 固定・③同じ量子化の組）を決めて測り、
`bench/results/<端末名>-<日付>/` に保存して `doc/benchmarks.md` を作り直す。`bench/run.sh` はモデルを取得しない。
端末名は CPU・RAM・GPU・CUDA から自動で付き、ホスト名は使わない。

かかる時間とディスクの目安は次のとおり。

| | 目安 |
|---|---|
| ディスク | 約 125 GB（公開している GGUF のリポジトリ 114 GB、ベースモデルの設定類 16 MB、`.venv` 約 9 GB） |
| モデルの用意 | HDD からのコピーなら、USB 3 の HDD で 20〜30 分。回線から取るなら、50 MB/s で 1 時間、1 MB/s では 2 日近く |
| 計測 | 1 組あたり、RTX 3060 で約 8.5 分（33 組で約 4.5 時間）、RTX 4090 Laptop で約 4 分。組数は端末とメモリ上限で変わり、VRAM 16 GB・上限 47G の端末で 44 組、VRAM 12 GB・上限 40G の端末で 33 組 |

## 2. tmux での実行

ssh の接続が切れたり手元の機械を止めたりしても計測が止まらないよう、端末の上で tmux を使って流す。始める前に次を確かめる。

- **GPU とメモリを使うほかの作業が無いこと**（`nvidia-smi`・`free -g`）。動いていると値が乱れる。共用の端末ではとくに注意する
- **ポート 8091 が空いていること**。Web UI などでサーバーを動かしていると、計測用のサーバーが起動できずに失敗として記録される（`--port` で変えられる）
- **ディスクに 140 GB ほど空きがあること**（HF のキャッシュ `~/.cache/huggingface` と、リポジトリの `.venv`）
- **モデルを入れた HDD がつながっていること**。HDD にまだ無ければ、回線のある端末で先に `bench/models.sh fetch --dest <HDD>/hub` を流しておく（[bench/README.md](../bench/README.md#モデルの用意)）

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

3. モデルを HDD からこの端末の HF キャッシュへコピーし、揃っていることを確かめる。`bench/models.sh` は `.venv` を使うので、先に `scripts/setup.sh` を流しておく

   ```bash
   scripts/setup.sh
   bench/models.sh copy /media/<ユーザー>/<HDD>/hub
   ```

4. セットアップから計測までを流すスクリプトを置く。`outputs/` は git の追跡外なので、ここに置く。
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

5. tmux のセッションで流す。端末に合わせた環境変数（4 章）は、ここで頭に付ける

   ```bash
   tmux new-session -d -s qwen-bench \
     "bash outputs/bench-pipeline.sh 2>&1 | tee -a logs/bench-pipeline.log; read"
   ```

   GPU が 2 枚ある端末で 0 番だけを使うときは次のようにする。

   ```bash
   tmux new-session -d -s qwen-bench \
     "CUDA_VISIBLE_DEVICES=0 bash outputs/bench-pipeline.sh 2>&1 | tee -a logs/bench-pipeline.log; read"
   ```

sudo がパスワードを求める端末でも、このまま流してよい。`bench/run.sh` は sudo が使えないと分かると、
ユーザーの systemd の一時的なサービスとして、同じメモリ上限を付けて計測する（`--job user`）。

## 3. 進み具合の確認

進み具合はログの区切りの行で見て、終わったかどうかは `PIPELINE_DONE` の行で判断する。
画面を見るなら `tmux attach -t qwen-bench`（抜けるときは Ctrl-b d）。ログは `logs/bench-pipeline.log` に残る。
区切りの行だけを拾うと、どこまで進んだかが分かる。

```bash
tr '\r' '\n' < logs/bench-pipeline.log | grep -E '^\[20|== 測る|基準の組|== 計測|起動しました|^  (ready|exited) |MEASURE_DONE|^完了|^エラー'
```

| ログの行 | 意味 |
|---|---|
| `balance ①（--mode balance、予算 …）: 基準の組 DiT Q8_0 × TE Q8_0・full-layer` | 集合ごとの予算と基準の組。続けて、測る組み合わせの一覧が出る |
| `エラー: モデルが足りません` | GGUF かベースモデルが足りない。直前に足りないファイルの一覧が出る（4 章） |
| `[Q8_0_Q8_0_full-layer] 起動しました` → `ready 84s` | その組み合わせ（DiT_TE_オフロード方式）のサーバーがロードを終えた。この後、生成を測る |
| `exited 26s サーバーが終了しました` | サーバーが落ちた。その組み合わせは失敗として記録され、次へ進む（4 章） |
| `[...] PIPELINE_DONE` | 集計と `doc/benchmarks.md` の更新まで終わった |

## 4. 端末ごとの対処

端末の状況ごとに、何が起きて、どうするかをまとめる。

### sudo がパスワードを求める端末

そのまま流してよい。`bench/run.sh` が自動で `--job user` を選び、ユーザーの systemd の一時的なサービスとして動かす。ユーザーの systemd に memory コントローラが委譲されていれば、メモリ上限も効く
（`cat /sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service/cgroup.controllers` に `memory` があるか）。
`systemd-run --user --scope` は、端末によっては Permission denied で作れないため使っていない。

### GPU が 2 枚以上ある端末

`CUDA_VISIBLE_DEVICES=0` のように付けて、1 枚に絞る。計測は GPU 1 枚で行う。96 GB の GPU なら、最も重い BF16・オフロードなしでも VRAM は 33 GiB で、1 枚に余裕を持って収まる。
端末名の GPU の部分と VRAM の値は、選んだ 1 枚のものになる。`env.json` にはすべての GPU と、どれを使ったか（`used`）が残る。

### モデルが足りないと言われる

`bench/run.sh` はモデルを取得しない。足りないファイルの一覧を出して止まるので、HDD からコピーし直す（`bench/models.sh copy <HDD の hub>`）。
`bench/models.sh check` で、どのファイルが無いか・大きさが違うかが分かる。HDD に無いファイルは、回線のある端末で `bench/models.sh fetch --dest <HDD の hub>` を流して足す。
その場で測れる組だけを測るなら、`bench/run.sh --skip-missing` を付ける（足りない組は「GGUF が無い」として記録される）。

### 取得が止まる・遅いとき（`bench/models.sh fetch`）

遅い回線では最初から `HF_HUB_DISABLE_XET=1` を付けておく。回線が 1 MB/s 前後の端末では、xet の取得が「connection struggling」のまま止まることがあった（ログの最後の行もファイルの大きさも増えない）。
`bench/models.sh fetch` は失敗した取得を 2 回目から HTTP でやり直すが、止まったまま失敗しないこともある。
HTTP の読み取りの待ち時間は `HF_HUB_DOWNLOAD_TIMEOUT`（既定 120 秒）。短いと途中で諦め、次の回は最初から取り直してしまう。

止まった取得を手で止めてやり直すときは、取得途中のファイル（`*.incomplete`）を消す。**消すのは Qwen-Image のディレクトリの中だけにする。**
HF のキャッシュはほかのプロジェクトと共用で、キャッシュ全体を対象に消すと、ほかのモデルの取得途中のファイルまで消える（実際に一度起きた）。

```bash
find <取得先の hub>/models--yasutoshi-lab--Qwen-Image-2.1-Turbo-GGUF \
     <取得先の hub>/models--Qwen--Qwen-Image-2.1 -name '*.incomplete' -print   # 一覧を見てから消す
```

### サーバーが最初の生成で落ちる（終了コード -4・-11）

Blackwell の GPU（RTX PRO 6000 など）とドライバ 575（CUDA 12.9）の組み合わせで起きた。vLLM 0.32.0 のころは、`serve.sh` が `.venv` の
CUDA 12.9 版の `ptxas` を `TRITON_PTXAS_BLACKWELL_PATH` に設定して避けていた。vLLM 0.33.0 からはドライバ 580 以上が必要で（#90）、
この組み合わせでは `setup.sh` が止まるので起きない。古いコードで測った結果は、生データを退避してから測り直す（5 章）。

### 参考画像ありで VRAM 不足が出る

その組み合わせの結果として記録される。12 GB の GPU の te-layer などで起きる。計測は止まらず、失敗として数えて次へ進む。VRAM 不足のあと、サーバーの `/health` が 503 になることがあり、
そのときは計測側がサーバーを起動し直す（`restarts` に数が残る）。

### RAM が少ない・VM などがメモリを使っている端末

メモリ上限は計測の直前の空き（MemAvailable）から `MemoryMax = min(48G, 空き − 4G)`、`MemoryHigh = MemoryMax − 1G` で決まる。
変えたいときは `MEM_MAX=40G MEM_HIGH=39G` のように付ける。この上限が `--mode` の予算の基準になる（上限 43G なら、balance の RAM の予算は 25.8 GiB）ので、
上限を変えると測る組み合わせも変わる。上限を超えると、その組み合わせのサーバーごと止められ、失敗として記録される。

### 同じ構成の端末が 2 台あるとき

自動の端末名は構成だけで決まるので、同じ構成なら同じ名前になる。`bench/run.sh --name <自動の名前>-b` のように末尾を足す。
ホスト名は渡さない（ホスト名と同じ名前を渡すと止まる）。

## 5. 再開と測り直し

途中で止まったら、同じ `--date` で流し直せば続きから測る。測り終えた組み合わせは、生データのディレクトリ `outputs/bench/<端末名>-<日付>/` に `<DiT>_<TE>_<オフロード>.json` として残り、
流し直すと飛ばされる。tmux のスクリプトは結果の日付を始めた日に固定しているので、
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

## 6. 結果の PR

結果は手元に回収し、所見を書いてから PR にする。リポジトリに入れるのは `bench/results/<端末名>-<日付>/` のファイルだけ。画像やサーバーのログなどの生データは端末に残す（git の追跡外）。

1. 手元のリポジトリにブランチを切り、端末から結果を取ってくる。Azure Arc 経由の `scp` では `{a,b}` の展開が効かないので、1 ファイルずつ取る

   ```bash
   N=<端末名>-<日付>
   mkdir -p bench/results/$N
   for f in $(ssh <端末> ls Documents/project/Atelier-with-Qwen/bench/results/$N); do
     scp <端末>:Documents/project/Atelier-with-Qwen/bench/results/$N/$f bench/results/$N/
   done
   ```

2. 並べた画像（`sheet_<条件>_<集合>.jpg`）を開き、崩れや失敗が無いかを見る。参考画像ありで指示が効いているかもここで確かめる
3. 必要なら所見を `bench/results/$N/notes.md` に書く（任意）。置けば `summary.md` と `doc/benchmarks.md` から自動でリンクされる。
   ほかの端末の `notes.md` が書き方の例になる。単位は GiB にそろえ、MiB の値を GiB と書き間違えないよう、数値は `result.json` と照らし合わせる
4. 一覧を作り直し、ホスト名・IP が入っていないことを確かめる

   ```bash
   .venv/bin/python bench/report.py
   grep -rn -E '<ホスト名>|192\.168\.' bench/results/$N doc/benchmarks.md   # 何も出なければよい
   ```

5. コミットして PR にする。PR には端末の構成と、推奨の構成（最も速い・画質が高いのはどれか）を書く

端末側の作業ツリーには、計測で作り直した `doc/benchmarks.md` などが未コミットの差分として残る。次に `git pull` やブランチの切り替えをするときは、
`git checkout doc/benchmarks.md` で戻してからにする。

## 用語

| 用語 | 意味 |
|---|---|
| オフロード方式 | 重みをどこに置くか。none は全部 GPU、te-layer は text encoder を層ごとに CPU から送る、full-layer は DiT も層ごとに送る |
| 集合 | 測る組み合わせのまとまり。①TE 固定・DiT 可変、②DiT 固定・TE 可変（モードごと）と、③同じ量子化の組 |
| 基準の組 | ①②で固定する側を決める組。setup.sh がそのモードで選ぶ組と同じ（予算に収まる中で推定の画質が最も高い組） |
| 画質の基準 | PSNR・SSIM を測るときに比べる組。測った中で推定の画質が最も高い組（BF16 × BF16 が収まればそれ） |
| 端末名 | CPU_RAM_GPU_CUDA の形の呼び名（例: `i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130`）。決め方は [bench/README.md](../bench/README.md) |
| 生データ | 端末の `outputs/bench/<端末名>-<日付>/` に残る、組み合わせごとの JSON・画像・サーバーのログ。git には入れない |

## 困ったとき

このガイドで解決しないことは、issue に書く。測った結果の読み方や比べ方の相談は「⚡ Discussion on the performance」、
`bench/run.sh` やサーバーが落ちるなどの不具合は「🐛 Bug report」のテンプレートを使い、`scripts/collect_env.sh` の出力を貼る。

最終更新: 2026-11-13
