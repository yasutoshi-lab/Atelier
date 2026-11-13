#!/usr/bin/env bash
# ベンチマークに使うモデル（公開している GGUF と、ベースモデル）を用意する（#106）。
# bench/run.sh はモデルを取得しない。大容量の HDD などに一度取得しておき、計測する端末へはコピーする運用にする。
#
# 使い方:
#   bench/models.sh fetch [--dest HUB]   公開している GGUF（scripts/autoconfig.py で固定したリビジョンの全ファイル）と、
#                                        ベースモデル（Qwen/Qwen-Image-2.1。BF16 の DiT と画像は除く）を取得する。
#                                        既定の取得先はこの端末の HF キャッシュ。HDD に置くなら --dest <HDD>/hub
#   bench/models.sh copy SRC_HUB         SRC_HUB（HDD の hub など、HF キャッシュの形のディレクトリ）から、
#                                        この端末の HF キャッシュへコピーする
#   bench/models.sh check [--dest HUB]   揃っているか確かめる（大きさも見る）。足りなければ終了コード 1
#
# HF キャッシュの場所は HF_HUB_CACHE・HF_HOME で変えられる（huggingface_hub と同じ）。
# 取得は回線によって途中で止まるので、失敗したら DOWNLOAD_RETRIES 回（既定 5）までやり直し、2 回目からは xet を使わず HTTP で取る。
# コピーは、blobs/ の中身がシンボリックリンクのキャッシュ（ほかのキャッシュと実体を共有している場合）でも実体を写す。
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
die() { echo "エラー: $*" >&2; exit 1; }
[[ -x $PY ]] || die ".venv がありません。先に scripts/setup.sh を実行してください"

CMD=${1:-}; shift || true
DEST=""
case $CMD in
  fetch|check)
    while [[ $# -gt 0 ]]; do
      case $1 in
        --dest) DEST=$2; shift 2 ;;
        *) die "未知の引数: $1" ;;
      esac
    done ;;
  copy)
    SRC=${1:-}; [[ -n $SRC ]] || die "コピー元（HF キャッシュの形のディレクトリ）を指定してください"
    [[ -d $SRC ]] || die "コピー元がありません: $SRC" ;;
  -h|--help|"") sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  *) die "未知のコマンド: $CMD（fetch・copy・check）" ;;
esac
[[ -n $DEST ]] && export HF_HUB_CACHE=$DEST

# リポジトリと固定するリビジョン・取得するファイルの決まりは autoconfig.py から読む（setup.sh・serve.sh と同じ）
repos() {
  "$PY" - <<'PY'
import sys
sys.path.insert(0, "scripts")
import autoconfig as a
m = a.get_model("turbo")
print(m.repo, m.revision)
print(a.BASE_REPO, "main")
PY
}

check() {
  "$PY" - <<'PY'
import sys
sys.path.insert(0, "scripts")
import autoconfig as a
m = a.get_model("turbo")
snap = a.gguf_snapshot("turbo")
bad = []
for name, fname, size in [*m.quants, *m.te_quants]:
    p = snap / fname
    if not p.is_file():
        bad.append(f"無い: {fname}")
    elif p.stat().st_size != size:
        bad.append(f"大きさが違う: {fname}（{p.stat().st_size:,} バイト、正しくは {size:,}）")
base = a.base_is_local()
print(f"GGUF: {m.repo}@{m.revision[:7]}（{snap}）")
print(f"  {len(m.quants) + len(m.te_quants) - len(bad)} / {len(m.quants) + len(m.te_quants)} ファイルが揃っている")
for b in bad:
    print(f"  {b}")
print(f"ベースモデル: {a.BASE_REPO} … {'揃っている' if base else '無い'}")
sys.exit(0 if not bad and base else 1)
PY
}

case $CMD in
  check) check ;;
  fetch)
    echo "取得先: $("$PY" -c 'from huggingface_hub import constants; print(constants.HF_HUB_CACHE)')"
    while read -r repo rev; do
      for try in $(seq 1 "${DOWNLOAD_RETRIES:-5}"); do
        echo "== 取得: $repo@${rev:0:7}（$try 回目）"
        xet=(); (( try > 1 )) && xet=(HF_HUB_DISABLE_XET=1)
        if env "${xet[@]}" HF_HUB_DOWNLOAD_TIMEOUT=${HF_HUB_DOWNLOAD_TIMEOUT:-120} "$PY" - "$repo" "$rev" <<'PY'
import sys
sys.path.insert(0, "scripts")
import autoconfig as a
from huggingface_hub import snapshot_download
repo, rev = sys.argv[1], sys.argv[2]
ignore = a.BASE_IGNORE if repo == a.BASE_REPO else None
print(snapshot_download(repo, revision=rev, ignore_patterns=ignore))
PY
        then break; fi
        (( try == ${DOWNLOAD_RETRIES:-5} )) && die "$repo を取得できませんでした。もう一度流すと、続きから取得します"
        sleep 30
      done
    done < <(repos)
    check ;;
  copy)
    DST=$("$PY" -c 'from huggingface_hub import constants; print(constants.HF_HUB_CACHE)')
    mkdir -p "$DST"
    while read -r repo _; do
      dir=models--${repo//\//--}
      [[ -d $SRC/$dir ]] || die "コピー元に $dir がありません（$SRC）"
      echo "== コピー: $SRC/$dir → $DST/$dir"
      # blobs/ は実体を写す（-L）。snapshots/ は blobs/ への相対リンクなので、そのまま写す
      rsync -a --info=progress2 --exclude /blobs "$SRC/$dir/" "$DST/$dir/"
      rsync -aL --info=progress2 "$SRC/$dir/blobs/" "$DST/$dir/blobs/"
    done < <(repos)
    check ;;
esac
