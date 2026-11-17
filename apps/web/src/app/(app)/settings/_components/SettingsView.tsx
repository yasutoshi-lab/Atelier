"use client";

// 設定の画面（mocks/pc/13、ui-requirements 5.6 節）。GET /api/me/settings で読み、変えるたびに
// PUT /api/me/settings で保存する（少し待ってまとめて送る）。「すべて既定に戻す」も同じ口。
// 生成画面の既定値（縦横比・枚数）は端末の控えにも書き、生成画面が読む（settings/_lib/settings.ts）。
// テーマ（ライト）と英語の表示は次の版。値は保存するが、画面はダークと日本語のまま。

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import useSWR from "swr";
import { Button, Checkbox, Notice, Segmented, Spinner } from "@/components/ui";
import { HeaderActions } from "@/components/shell/HeaderActions";
import { Section } from "@/app/(app)/account/_components/AccountView";
import a from "@/app/(app)/account/_components/Account.module.css";
import { api } from "@/lib/api";
import { describeError } from "@/lib/errors";
import { modelDefaults } from "@/lib/jobs";
import { capabilitiesOf } from "@/lib/model";
import type { ServerStatus, SettingsEnvelope } from "@/lib/types";
import {
  cacheSettings,
  DEFAULT_SETTINGS,
  parseSettings,
  settingsBody,
  SETTINGS_KEY,
  updateSettings,
  type AppSettings,
} from "../_lib/settings";
import styles from "./Settings.module.css";

/** 変えてから送るまでの待ち（続けて押したときにまとめる） */
export const SAVE_DELAY_MS = 400;

function Row({ label, labelId, children, note }: { label: string; labelId: string; children: React.ReactNode; note?: React.ReactNode }) {
  return (
    <div className={styles.row}>
      <span id={labelId} className={styles.rowLabel}>
        {label}
      </span>
      <div className={styles.rowControl}>
        {children}
        {note ? <span className={styles.rowNote}>{note}</span> : null}
      </div>
    </div>
  );
}

function useOsDark(): boolean | null {
  const [dark, setDark] = useState<boolean | null>(null);
  useEffect(() => {
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    if (!mq) return;
    const on = () => setDark(mq.matches);
    on();
    mq.addEventListener?.("change", on);
    return () => mq.removeEventListener?.("change", on);
  }, []);
  return dark;
}

type SaveState = "idle" | "saving" | "saved" | "error";

export function SettingsView() {
  const { data, error, isLoading, mutate } = useSWR<SettingsEnvelope>(SETTINGS_KEY, { revalidateOnFocus: false });
  const { data: server } = useSWR<ServerStatus>("/api/server/status");
  const [local, setLocal] = useState<AppSettings | null>(null);
  const [save, setSave] = useState<SaveState>("idle");
  const [saveError, setSaveError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pending = useRef<AppSettings | null>(null);
  const osDark = useOsDark();

  const remote = useMemo(() => (data ? parseSettings(data.settings) : null), [data]);
  const s = local ?? remote ?? DEFAULT_SETTINGS;

  // 読めた値を端末の控えにも置く（生成画面の既定値）
  useEffect(() => {
    if (remote && !local) cacheSettings(remote);
  }, [remote, local]);

  const flush = useCallback(async () => {
    const next = pending.current;
    if (!next) return;
    pending.current = null;
    setSave("saving");
    setSaveError(null);
    try {
      const res = await api<SettingsEnvelope>(SETTINGS_KEY, { method: "PUT", json: settingsBody(next, data?.settings ?? {}) });
      cacheSettings(next);
      await mutate(res ?? { settings: { ...(data?.settings ?? {}), ...next } }, { revalidate: false });
      if (!pending.current) setSave("saved");
    } catch (e) {
      setSave("error");
      setSaveError(describeError(e));
    }
  }, [data, mutate]);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  function change(next: AppSettings) {
    setLocal(next);
    cacheSettings(next);
    pending.current = next;
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => void flush(), SAVE_DELAY_MS);
  }

  function set<K extends keyof AppSettings>(key: K, value: Partial<AppSettings[K]> | AppSettings[K]) {
    change(updateSettings(s, key, value));
  }

  const defaults = modelDefaults(server);
  const caps = capabilitiesOf(server);
  const ready = !!data;

  return (
    <div className={a.page}>
      <HeaderActions>
        <span className={styles.headerNote}>この端末だけでなく、アカウントに保存されます</span>
        <span className={styles.saveState} role="status" aria-live="polite">
          {save === "saving" ? "保存中" : save === "saved" ? "保存しました" : ""}
        </span>
        <Button disabled={!ready} onClick={() => change(DEFAULT_SETTINGS)}>
          すべて既定に戻す
        </Button>
      </HeaderActions>
      {error ? (
        <div className={a.notice}>
          <Notice tone="err">{describeError(error)}</Notice>
        </div>
      ) : save === "error" && saveError ? (
        <div className={a.notice}>
          <Notice tone="err" title="保存できませんでした" action={<Button size="sm" onClick={() => change(s)}>もう一度</Button>}>
            {saveError}
          </Notice>
        </div>
      ) : null}
      {isLoading ? (
        <div className={a.notice}>
          <Spinner label="読み込み中" showLabel />
        </div>
      ) : null}

      <fieldset className={styles.fieldset} disabled={!ready}>
        <legend className="visually-hidden">設定</legend>
        <Section id="display" title="表示" description="テーマは OS の設定に従うのが既定です">
          <div className={styles.rows}>
            <Row
              label="テーマ"
              labelId="set-theme"
              note={s.theme === "os" && osDark != null ? `いまは OS が${osDark ? "ダーク" : "ライト"}（ライトの表示は次の版で）` : "ライトの表示は次の版で"}
            >
              <Segmented
                fit
                labelledBy="set-theme"
                value={s.theme}
                onChange={(theme) => set("theme", theme)}
                options={[
                  { value: "os", label: "OS に従う" },
                  { value: "light", label: "ライト" },
                  { value: "dark", label: "ダーク" },
                ]}
              />
            </Row>
            <Row label="表示の言語" labelId="set-lang" note="英語は次の版で">
              <Segmented
                fit
                labelledBy="set-lang"
                value={s.language}
                onChange={(language) => set("language", language)}
                options={[
                  { value: "ja", label: "日本語" },
                  { value: "en", label: "English" },
                ]}
              />
            </Row>
          </div>
        </Section>

        <Section id="defaults" title="生成の既定値" description="生成画面を開いたときの初期値。ジョブごとに変えられます">
          <div className={styles.rows}>
            <Row label="縦横比" labelId="set-aspect">
              <Segmented
                fit
                labelledBy="set-aspect"
                value={s.generate.aspect}
                onChange={(aspect) => set("generate", { aspect })}
                options={(["ref", "1:1", "4:3", "3:4", "16:9", "9:16"] as const).map((v) => ({
                  value: v,
                  label: v === "ref" ? "参考に合わせる" : v,
                }))}
              />
            </Row>
            <Row label="枚数" labelId="set-count">
              <Segmented
                fit
                labelledBy="set-count"
                value={s.generate.n}
                onChange={(n) => set("generate", { n })}
                options={[1, 2, 3, 4].map((v) => ({ value: v, label: String(v) }))}
              />
            </Row>
            {/* 翻訳は文章を作れないモデル（MiniMax-H3-Image）では使えないので出さない（#92） */}
            {caps.text_generation ? (
            <Row label="翻訳の既定の向き" labelId="set-dir">
              <Segmented
                fit
                labelledBy="set-dir"
                value={s.generate.translate}
                onChange={(translate) => set("generate", { translate })}
                options={[
                  { value: "en", label: "日本語 → 英語" },
                  { value: "ja", label: "英語 → 日本語" },
                ]}
              />
            </Row>
            ) : null}
            <Row label="ステップ数 · CFG" labelId="set-steps">
              <div className={styles.checks}>
                <Checkbox
                  checked={s.generate.use_model_defaults}
                  onChange={(e) => set("generate", { use_model_defaults: e.currentTarget.checked })}
                >
                  サーバーのモデルの推奨値を使う{" "}
                  <span className="muted mono">
                    （いまは {caps.name} の {defaults.steps} · {defaults.cfg_scale.toFixed(1)}
                    {caps.adjustable_sampling ? "" : "。固定"}）
                  </span>
                </Checkbox>
                <Checkbox
                  checked={s.generate.open_details}
                  onChange={(e) => set("generate", { open_details: e.currentTarget.checked })}
                >
                  「詳細」を開いた状態で始める
                </Checkbox>
              </div>
            </Row>
          </div>
        </Section>

        <Section id="library" title="ライブラリの表示" description="画像の格子の見え方">
          <div className={styles.rows}>
            <Row label="列数" labelId="set-cols" note="PC のとき。モバイルは 3 列">
              <Segmented
                fit
                labelledBy="set-cols"
                value={s.library.columns}
                onChange={(columns) => set("library", { columns })}
                options={([4, 6, 8] as const).map((v) => ({ value: v, label: String(v) }))}
              />
            </Row>
            <Row label="サムネイル" labelId="set-thumb">
              <Segmented
                fit
                labelledBy="set-thumb"
                value={s.library.thumb}
                onChange={(thumb) => set("library", { thumb })}
                options={[
                  { value: "keep", label: "縦横比を保つ" },
                  { value: "square", label: "正方形に切る" },
                ]}
              />
            </Row>
          </div>
        </Section>

        <Section id="notify" title="通知" description="画面の外でジョブが終わったときの知らせ方">
          <div className={styles.checks}>
            <Checkbox checked={s.notify.in_app} onChange={(e) => set("notify", { in_app: e.currentTarget.checked })}>
              画面内で知らせる（ジョブのバッジと小さな表示）
            </Checkbox>
            <Checkbox checked={s.notify.browser} onChange={(e) => set("notify", { browser: e.currentTarget.checked })}>
              ブラウザの通知も使う
            </Checkbox>
            <p className={styles.checkHint}>タブを離れていても分かります。初回にブラウザの許可を求めます（次の版で）</p>
            <Checkbox checked={s.notify.sound} onChange={(e) => set("notify", { sound: e.currentTarget.checked })}>
              完了時に短い音を鳴らす
            </Checkbox>
          </div>
        </Section>

        <Section id="keys" title="キーボード" description="PC のとき">
          <div className={styles.rows}>
            <Row label="生成・編集・説明を送る" labelId="set-key-send" note="macOS は ⌘ ↵">
              <kbd className={styles.kbd}>Ctrl ↵</kbd>
            </Row>
            <Row label="ライブラリで画像を送る" labelId="set-key-lib">
              <kbd className={styles.kbd}>← →</kbd>
            </Row>
          </div>
        </Section>
      </fieldset>
    </div>
  );
}
