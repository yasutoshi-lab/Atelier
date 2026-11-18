#!/usr/bin/env bash
# ベンチマークに使うモデル（公開している GGUF と、ベースモデル）を用意する（#106）。
# bench/run.sh はモデルを取得しない。大容量の HDD などに一度取得しておき、計測する端末へはコピーする運用にする。
#
# 使い方:
#   bench/models.sh fetch [--dest HUB]   公開している GGUF（scripts/autoconfig.py で固定したリビジョンの全ファイル）と、
#                                        ベースモデル（Qwen/Qwen-Image-2.1。設定類だけ。重みは GGUF のリポジトリから読む）を取得する。
#                                        既定の取得先はこの端末の HF キャッシュ。HDD に置くなら --dest <HDD>/hub
#   bench/models.sh copy SRC_HUB         SRC_HUB（HDD の hub など、HF キャッシュの形のディレクトリ）から、
#                                        この端末の HF キャッシュへコピーする
#   bench/models.sh import DIR [--all] [--dest HUB]
#                                        リポジトリをそのまま並べた控え（DIR に BACKUP-INFO.txt の revision と SHA256SUMS がある形）を、
#                                        HF キャッシュの形で取り込む。既定はベンチで使う GGUF だけ（--all で控えの全ファイル）。
#                                        コピーしたファイルは SHA256 を照合する。取り込み済みで大きさが合うものは飛ばす
#   bench/models.sh check [--dest HUB]   揃っているか確かめる（大きさも見る）。足りなければ終了コード 1
#
# モデル種別は環境変数 ATELIER_MODEL_TYPE（qwen（既定）/ minimax。#136）で選ぶ。その既定の版の GGUF と、
# モデル種別のベースモデル（minimax は MiniMaxAI/MiniMax-H3-Image の固定したリビジョンの設定類）を扱う。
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
  import)
    SRC=${1:-}; shift || true
    [[ -n $SRC && -f $SRC/SHA256SUMS && -f $SRC/BACKUP-INFO.txt ]] || die "控えのディレクトリ（SHA256SUMS と BACKUP-INFO.txt がある）を指定してください"
    ALL=0
    while [[ $# -gt 0 ]]; do
      case $1 in
        --all) ALL=1; shift ;;
        --dest) DEST=$2; shift 2 ;;
        *) die "未知の引数: $1" ;;
      esac
    done ;;
  -h|--help|"") sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  *) die "未知のコマンド: $CMD（fetch・copy・import・check）" ;;
esac
[[ -n $DEST ]] && export HF_HUB_CACHE=$DEST

# リポジトリと固定するリビジョン・取得するファイルの決まりは autoconfig.py から読む（setup.sh・serve.sh と同じ）
repos() {
  "$PY" - <<'PY'
import sys
sys.path.insert(0, "scripts")
import autoconfig as a
m = a.MODELS[a.get_model_type().default_model]
print(m.repo, m.revision)
repo, rev = a.base_repo(m.key)
print(repo, rev or "main")
PY
}

check() {
  "$PY" - <<'PY'
import sys
sys.path.insert(0, "scripts")
import autoconfig as a
m = a.MODELS[a.get_model_type().default_model]
snap = a.gguf_snapshot(m.key)
bad = []
# ベンチで使う GGUF のリポジトリのファイル（DiT・TE の全量子化と、TE のビジョン部・VAE、TE の残層（#153））
want = [*m.quants, *m.te_quants, *m.te_tails, *[("", f, size) for f, size in m.shared_files]]
for name, fname, size in want:
    p = snap / fname
    if not p.is_file():
        bad.append(f"無い: {fname}")
    elif p.stat().st_size != size:
        bad.append(f"大きさが違う: {fname}（{p.stat().st_size:,} バイト、正しくは {size:,}）")
base = a.base_is_local(m.key)
print(f"GGUF: {m.repo}@{m.revision[:7]}（{snap}）")
print(f"  ベンチで使う {len(want)} ファイルのうち {len(want) - len(bad)} ファイルが揃っている")
for b in bad:
    print(f"  {b}")
print(f"ベースモデル: {a.base_repo(m.key)[0]}（設定類）… {'揃っている' if base else '無い'}")
sys.exit(0 if not bad and base else 1)
PY
}

case $CMD in
  check) check ;;
  import)
    ALL=$ALL "$PY" - "$SRC" <<'PY' || exit 1
import hashlib, os, shutil, sys
sys.path.insert(0, "scripts")
sys.path.insert(0, "bench")
import autoconfig as a
from pathlib import Path
src = Path(sys.argv[1])
m = a.MODELS[a.get_model_type().default_model]
info = dict(ln.split(":", 1) for ln in (src / "BACKUP-INFO.txt").read_text().splitlines() if ":" in ln)
rev = info.get("revision", "").strip()
if rev != m.revision:
    sys.exit(f"エラー: 控えのリビジョン（{rev[:7] or '不明'}）が、固定しているリビジョン（{m.revision[:7]}）と違います")
sums = {}
for ln in (src / "SHA256SUMS").read_text().splitlines():
    if ln.strip():
        h, f = ln.split(None, 1)
        sums[f.strip().lstrip("*")] = h
need = {f for _, f, _ in m.quants} | {f for _, f, _ in m.te_quants} | {f for f, _ in m.shared_files}
files = sorted(sums) if os.environ.get("ALL") == "1" else sorted(f for f in sums if f in need)
lost = sorted(need - set(sums))
if lost:
    print("控えに無い: " + ", ".join(lost))
repo_dir = a.hf_hub_cache() / f"models--{m.repo.replace('/', '--')}"
snap = repo_dir / "snapshots" / m.revision
blobs = repo_dir / "blobs"
blobs.mkdir(parents=True, exist_ok=True)
todo = []
for f in files:
    dst = snap / f
    if dst.is_file() and dst.stat().st_size == (src / f).stat().st_size:
        continue
    todo.append(f)
size = sum((src / f).stat().st_size for f in todo)
free = shutil.disk_usage(blobs).free
print(f"取り込み先: {repo_dir}")
print(f"取り込むもの: {len(todo)} ファイル・{size / 1e9:.1f} GB（空き {free / 1e9:.1f} GB）")
if size > free - 5e9:
    sys.exit("エラー: 取り込み先の空きが足りません（5 GB の余裕を残します）。--dest で別の場所を指定してください")
for i, f in enumerate(todo, 1):
    h = sums[f]
    blob = blobs / h
    if not (blob.is_file() and blob.stat().st_size == (src / f).stat().st_size):
        tmp = blobs / f"{h}.incomplete"
        print(f"[{i}/{len(todo)}] コピー: {f}（{(src / f).stat().st_size / 1e9:.1f} GB）", flush=True)
        digest = hashlib.sha256()
        with open(src / f, "rb") as r, open(tmp, "wb") as w:
            while chunk := r.read(64 << 20):
                digest.update(chunk)
                w.write(chunk)
        if digest.hexdigest() != h:
            tmp.unlink()
            sys.exit(f"エラー: {f} の SHA256 が合いません（読み出しの誤り。控えを確かめてください）")
        tmp.rename(blob)
    dst = snap / f
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_symlink() or dst.exists():
        dst.unlink()
    dst.symlink_to(os.path.relpath(blob, dst.parent))
print("取り込みが終わりました")
PY
    check ;;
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
m = a.MODELS[a.get_model_type().default_model]
ignore = a.base_ignore(m.key) if repo == a.base_repo(m.key)[0] else None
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
