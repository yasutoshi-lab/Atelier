"use client";

// 設定の画面（表示だけ）。選択は画面の中だけで切り替わり、保存はしない（Phase 4）。

import { useState } from "react";
import { Button, Checkbox, Notice, Segmented } from "@/components/ui";
import { HeaderActions } from "@/components/shell/HeaderActions";
import { Section } from "@/app/(app)/account/_components/AccountView";
import a from "@/app/(app)/account/_components/Account.module.css";
import styles from "./Settings.module.css";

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

export function SettingsView() {
  const [theme, setTheme] = useState<"os" | "light" | "dark">("os");
  const [lang, setLang] = useState<"ja" | "en">("ja");
  const [aspect, setAspect] = useState("auto");
  const [count, setCount] = useState(2);
  const [direction, setDirection] = useState<"ja-en" | "en-ja">("ja-en");
  const [cols, setCols] = useState(6);
  const [thumb, setThumb] = useState<"keep" | "square">("keep");

  return (
    <div className={a.page}>
      <HeaderActions>
        <Button disabled title="保存は次の版で使えるようになります">
          すべて既定に戻す
        </Button>
      </HeaderActions>
      <div className={a.notice}>
        <Notice>設定はこの端末だけでなく、アカウントに保存される予定です。いまは表示だけで、保存はまだできません。</Notice>
      </div>

      <Section id="display" title="表示" description="テーマは OS の設定に従うのが既定です">
        <div className={styles.rows}>
          <Row label="テーマ" labelId="set-theme" note="ライトは次の版で">
            <Segmented
              fit
              labelledBy="set-theme"
              value={theme}
              onChange={setTheme}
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
              value={lang}
              onChange={setLang}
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
              value={aspect}
              onChange={setAspect}
              options={["auto", "1:1", "4:3", "3:4", "16:9", "9:16"].map((v) => ({
                value: v,
                label: v === "auto" ? "参考に合わせる" : v,
              }))}
            />
          </Row>
          <Row label="枚数" labelId="set-count">
            <Segmented
              fit
              labelledBy="set-count"
              value={count}
              onChange={setCount}
              options={[1, 2, 3, 4].map((v) => ({ value: v, label: String(v) }))}
            />
          </Row>
          <Row label="翻訳の既定の向き" labelId="set-dir">
            <Segmented
              fit
              labelledBy="set-dir"
              value={direction}
              onChange={setDirection}
              options={[
                { value: "ja-en", label: "日本語 → 英語" },
                { value: "en-ja", label: "英語 → 日本語" },
              ]}
            />
          </Row>
          <Row label="ステップ数 · CFG" labelId="set-steps">
            <div className={styles.checks}>
              <Checkbox defaultChecked>サーバーのモデルの推奨値を使う</Checkbox>
              <Checkbox>「詳細」を開いた状態で始める</Checkbox>
            </div>
          </Row>
        </div>
      </Section>

      <Section id="library" title="ライブラリの表示" description="画像の格子の見え方">
        <div className={styles.rows}>
          <Row label="列数" labelId="set-cols" note="PC のとき。モバイルは 2 列か 3 列">
            <Segmented
              fit
              labelledBy="set-cols"
              value={cols}
              onChange={setCols}
              options={[4, 6, 8].map((v) => ({ value: v, label: String(v) }))}
            />
          </Row>
          <Row label="サムネイル" labelId="set-thumb">
            <Segmented
              fit
              labelledBy="set-thumb"
              value={thumb}
              onChange={setThumb}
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
          <Checkbox defaultChecked>画面内で知らせる（ジョブのバッジと小さな表示）</Checkbox>
          <Checkbox>ブラウザの通知も使う</Checkbox>
          <p className={styles.checkHint}>タブを離れていても分かります。初回にブラウザの許可を求めます</p>
          <Checkbox defaultChecked>完了時に短い音を鳴らす</Checkbox>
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
    </div>
  );
}
