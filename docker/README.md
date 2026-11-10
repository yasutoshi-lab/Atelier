# docker/

`compose.yaml` が使うイメージの定義。build context はどれもリポジトリのルート（送らないものはルートの `.dockerignore`）。

| ファイル | サービス | 内容 |
|---|---|---|
| `Dockerfile.db` | `db` | PostgreSQL 17。初回の初期化（`db/init.sql`）で `pg_trgm` を入れ、テスト用の `atelier_test` を作る |
| `Dockerfile.api` | `api` | `python:3.12-slim` ＋ uv（`uv sync --frozen --no-dev`）。起動のたびに DB（`atelier_container`）が無ければ作り、`alembic upgrade head` を流してから uvicorn（8000）。非 root（uid 10001）。画像は `/data`（ボリューム `atelier-data`） |
| `Dockerfile.web` | `web` | `node:24-slim` ＋ pnpm 11.22.0。`next build`（standalone）の `server.js` を起こす（3000）。非 root（`node`） |
| `Dockerfile.vllm` | `vllm` | 公式の `vllm/vllm-openai:v0.32.0`（cu129 は `-cu129`）に vllm-omni・GGUF プラグイン・`plugin/`・`packages/qwen_image_core` を足す。`scripts/serve.sh` を `HOST=0.0.0.0` で起こす（8091）。土台を選んだ理由は冒頭のコメント |
| `compose.container.yaml` | — | `pnpm start:container` が `compose.yaml` に重ねる上書き。db をホストへ公開しない |

## 起こし方

| 用途 | コマンド |
|---|---|
| db だけ（`start:dev`・`start:local` が使う。`127.0.0.1:${DB_PORT}` に公開） | `docker compose --profile db up -d --wait db` |
| 全部（GPU） | `pnpm start:container`（= `docker compose -f compose.yaml -f docker/compose.container.yaml --profile all up --build`） |
| vLLM 抜き（db・api・web だけ） | `pnpm start:container --no-vllm`（`--profile app`。api は `VLLM_URL`、既定 `http://host.docker.internal:8091` へつなぐ） |
| 前提の確認だけ | `pnpm start:container --check` |

- ホストへ公開するのは `web` の `FRONTEND_PORT`（既定 3000）だけ。`api` は `web` の中継（`/api/*`）を通る
- **`web` の中継先（`API_ORIGIN`）は build のときに決まる。** Next.js の rewrites は `next build` で `.next/routes-manifest.json` と `server.js` に焼き込まれ、実行時の環境変数では変わらない（2026-11-10 に確認）。`Dockerfile.web` は build 引数 `API_ORIGIN`（既定 `http://api:8000`）で渡し、実行時にも同じ値を置く（サーバーコンポーネントの `src/lib/server-api.ts` は実行時の値を読む）
- `SESSION_SECRET`・`GITHUB_*` などは `.env` を `api` に `env_file` で渡す。シェルの環境変数だけに置いても `api` には届かない
- `vllm` はホストの HF キャッシュ（`HF_HUB_CACHE_HOST`、既定 `~/.cache/huggingface/hub`）を読み取り専用でマウントし、`HF_HUB_OFFLINE=1` で動く。モデルは先にホストで `./setup.sh --no-serve` で取る。RAM の上限は `VLLM_MEM_LIMIT`（既定 36g。full-layer に合わせた値）、CUDA の版は `VLLM_VARIANT`（`cu130` / `cu129`）
- `--no-vllm` でホストの vLLM を使うときは、vLLM がコンテナから届くアドレスで待ち受けている必要がある（`127.0.0.1` だけでは届かない。`HOST=0.0.0.0 scripts/serve.sh` など）

## データ

- db はボリューム `atelier-db`、画像は `atelier-data` に残る。`docker compose stop`・Ctrl-C では消えない。消すときは `docker compose down -v`
- `init.sql` はボリュームが空のときだけ流れる。書き換えたら、ボリュームを消して作り直す
- 同じ compose のプロジェクト（既定はディレクトリ名）では、`start:dev`・`start:local` とコンテナ起動が同じ db（ボリューム `atelier-db`）を使う。DB の名前は起動方法ごとに分かれていて（`atelier_dev`・`atelier_local`・`atelier_container`）、画像も dev・local はホストの `data/<起動方法>/`、container はボリューム `atelier-data` と分かれる（`doc/setup.md` の「起動方法ごとのデータ」）
