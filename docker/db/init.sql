-- 初回（ボリュームが空のとき）だけ流れる。
-- template1 に入れておくと、テスト用の DB（atelier_test など）にも pg_trgm が入る。
\connect template1
CREATE EXTENSION IF NOT EXISTS pg_trgm;
\connect atelier
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE DATABASE atelier_test OWNER atelier;
