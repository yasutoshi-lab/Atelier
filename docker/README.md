# docker/

`compose.yaml` が使うイメージの定義。

| ファイル | サービス | 内容 |
|---|---|---|
| `Dockerfile.db` | `db` | PostgreSQL 17。初回の初期化（`db/init.sql`）で `pg_trgm` を入れ、テスト用の `atelier_test` を作る |
| `Dockerfile.api` / `Dockerfile.web` / `Dockerfile.vllm` | `api` / `web` / `vllm` | Phase 5 で足す |

- データはボリューム `atelier-db` に残る。`docker compose stop` では消えない。消すときは `docker compose down -v`
- `init.sql` はボリュームが空のときだけ流れる。書き換えたら、ボリュームを消して作り直す
