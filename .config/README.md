# 起動の設定（`.config/`）

`pnpm start:dev` / `start:local` / `start:container` が読む設定。`scripts/config.mjs` が読み込み、環境変数に展開してから各サーバーを起こす。

| ファイル | 用途 |
|---|---|
| `config.dev.json` | `pnpm start:dev` の既定 |
| `config.local.json` | `pnpm start:local` の既定 |
| `config.container.json` | `pnpm start:container` の既定（ホストへ公開するポート） |
| `config.example.json` | 見本（すべての項目） |
| `config.<env>.local.json` | 手元だけの上書き（git 追跡外）。`config.<env>.json` の上に重ねる |

## 項目と環境変数

| 項目 | 環境変数 | 内容 |
|---|---|---|
| `frontend.host` / `frontend.port` | `FRONTEND_HOST` / `FRONTEND_PORT` | Next.js の待ち受け |
| `api.host` / `api.port` | `API_HOST` / `API_PORT` | FastAPI の待ち受け |
| （`api` から作る） | `API_ORIGIN` | Next.js の中継先（`http://127.0.0.1:<api.port>`） |
| `db.port` | `DB_PORT` | PostgreSQL をホストへ公開するポート |
| `db.name` | `DB_NAME` | DB の名前。既定は `atelier_<起動方法>`（`atelier_dev`・`atelier_local`・`atelier_container`） |
| `data.dir` | `DATA_DIR` | 画像の置き場所（リポジトリからの相対か絶対パス）。既定は `data/<起動方法>`。container では使わない（ボリューム `atelier-data`） |
| `vllm.url` | `VLLM_URL` | vLLM-Omni の URL |
| `origins` | `ALLOWED_ORIGINS` | 画面のオリジン（カンマ区切り）。`http://localhost:<port>` と LAN の IP は自動で足す |

- **実行時の環境変数が最優先。** 例: `FRONTEND_PORT=3001 pnpm start:dev`
- **DB と画像の置き場所は起動方法ごとに分ける。** 同じ Postgres の中で DB の名前を変え、画像も別の場所に置く。片方で作った画像がもう片方の一覧に出て、開くと見つからない、ということが起きないようにするため。`db.name` と `data.dir` を変えるときは、必ず組で変える
- 秘密（`SESSION_SECRET`・DB のパスワード・GitHub の Client Secret）はここに書かず、ルートの `.env` に置く（見本は `.env.example`）
