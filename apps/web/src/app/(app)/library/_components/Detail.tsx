"use client";

// ライブラリの詳細（mocks/pc/05 の右の列。モバイルは全画面のダイアログの中）。
// 画像・プロンプト（元の日本語と送った英語）・条件・説明文・系譜と、再利用（生成画面を開く・シード違い・
// 編集・説明文）・お気に入り・ダウンロード・削除。

import { useRouter } from "next/navigation";
import { useState } from "react";
import useSWR from "swr";
import { Button, ButtonLink, cx, Dialog, Notice, Spinner } from "@/components/ui";
import { imageTitle } from "@/components/media/format";
import { FullscreenButton } from "@/components/media/Fullscreen";
import { StepSides, type Step } from "@/components/media/StepNav";
import { api, ApiError } from "@/lib/api";
import { describeError } from "@/lib/errors";
import { jobEvents, jobFromEvent } from "@/lib/events";
import { fileUrl, formatSeconds, thumbUrl } from "@/lib/jobs";
import { isVideoModel, useModel } from "@/lib/model";
import type { Job, JobAccepted, LibraryImage, LibraryListItem, Lineage } from "@/lib/types";
import styles from "./library.module.css";

const DATE_TIME = new Intl.DateTimeFormat("ja-JP", {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
});

export type DetailProps = {
  id: string;
  /** 一覧の値（詳細を読むまでの仮の表示） */
  item: LibraryListItem | null;
  onSelect: (id: string) => void;
  onFavorite: (id: string, favorite: boolean) => Promise<void>;
  onDeleted: (id: string) => void;
  /** 前後の画像へ移る「‹ ›」を画像の左右に置く（モバイルの詳細。一覧の中の位置と件数） */
  nav?: { index: number; total: number; onStep: Step };
  /** 「全画面で見る」（#72）。一覧に無い画像では出さない */
  onFullscreen?: () => void;
};

function CopyButton({ text, label }: { text: string; label: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className={styles.copy}
      aria-label={`${label}をコピー`}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setDone(true);
          setTimeout(() => setDone(false), 2000);
        } catch {
          // クリップボードが使えない（http の IP 指定など）。文は画面に出ているので黙る
        }
      }}
    >
      {done ? "コピーしました" : "コピー"}
    </button>
  );
}

export function Detail({ id, item, onSelect, onFavorite, onDeleted, nav, onFullscreen }: DetailProps) {
  const { caps } = useModel();
  const router = useRouter();
  const key = `/api/images/${encodeURIComponent(id)}`;
  const { data, error } = useSWR<LibraryImage>(key, { revalidateOnFocus: false });
  const { data: lineage } = useSWR<Lineage>(`${key}/lineage`, { revalidateOnFocus: false, shouldRetryOnError: false });
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const img = data ?? null;
  const base = img ?? item;
  if (!base) {
    return (
      <div className={styles.detail}>
        {error ? <Notice tone="err">{describeError(error)}</Notice> : <Spinner label="読み込み中" />}
      </div>
    );
  }
  const favorite = !!(img?.favorite ?? item?.favorite);
  const isGenerated = base.kind === "generated";
  // 動画（MiniMax-H3。#160）は再生して保存するだけ（編集・説明文・シード違いは無い）
  const isVideo = base.kind === "video";
  const jobId = img?.job_id ?? null;

  async function anotherSeed() {
    if (!jobId) return;
    setBusy(true);
    setNotice(null);
    try {
      const job = jobFromEvent(await api<Job | { job: Job }>(`/api/jobs/${encodeURIComponent(jobId)}`));
      if (!job) throw new ApiError(404, "not_found", "");
      const p = job.params;
      const fd = new FormData();
      fd.set("prompt", String(p.prompt ?? img?.prompt ?? ""));
      if (p.prompt_ja) fd.set("prompt_ja", String(p.prompt_ja));
      fd.set("size", String(p.size ?? img?.size ?? "auto"));
      fd.set("n", "1");
      // ステップ数・CFG・ネガティブプロンプトは、いまのモデルが使えるときだけ送る（#92）
      if (caps.adjustable_sampling && p.steps != null) fd.set("steps", String(p.steps));
      if (caps.adjustable_sampling && p.cfg_scale != null) fd.set("cfg_scale", String(p.cfg_scale));
      if (caps.negative_prompt && p.negative_prompt) fd.set("negative_prompt", String(p.negative_prompt));
      for (const r of job.ref_image_ids ?? []) fd.append("ref_image_ids[]", r);
      const res = await api<JobAccepted>("/api/jobs/generate", { method: "POST", body: fd });
      jobEvents().upsertJob(res.job);
      router.push(`/?job=${encodeURIComponent(res.job.id)}`);
    } catch (e) {
      setNotice(describeError(e));
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      await api(key, { method: "DELETE" });
      setConfirm(false);
      onDeleted(id);
    } catch (e) {
      setConfirm(false);
      setNotice(describeError(e));
    } finally {
      setBusy(false);
    }
  }

  const promptJa = img?.prompt_ja ?? item?.prompt_ja ?? null;
  const prompt = img?.prompt ?? item?.prompt ?? null;
  const instruction = img?.edit_instruction ?? null;
  const steps = img?.steps;
  const cfg = img?.cfg_scale;
  const parentId = img?.parent_image_id ?? item?.parent_image_id ?? null;
  const parent = lineage?.parent ?? null;
  const children = lineage?.children ?? [];

  return (
    <div className={styles.detail} data-testid="library-detail" data-image-id={id}>
      <StepSides index={nav?.index ?? 0} total={nav && nav.index >= 0 ? nav.total : 0} onStep={nav?.onStep ?? (() => {})}>
        <div className={styles.detailImageWrap}>
          {isVideo ? (
            <video
              src={fileUrl(id)}
              poster={thumbUrl(id)}
              controls
              playsInline
              preload="metadata"
              className={styles.detailImage}
              style={{ aspectRatio: `${base.width} / ${base.height}`, background: "#000" }}
              aria-label={prompt || imageTitle(base)}
            />
          ) : (
          <a
            href={fileUrl(id)}
            target="_blank"
            rel="noreferrer"
            className={styles.detailImageLink}
            style={{ aspectRatio: `${base.width} / ${base.height}` }}
            aria-label="元の大きさで開く"
          >
            {/* eslint-disable-next-line @next/next/no-img-element -- Backend が配る画像 */}
            <img src={fileUrl(id)} alt={prompt || imageTitle(base)} width={base.width} height={base.height} className={styles.detailImage} />
          </a>
          )}
          {onFullscreen && !isVideo ? <FullscreenButton onClick={onFullscreen} /> : null}
        </div>
      </StepSides>

      <div className={styles.detailHead}>
        <h2 className={styles.detailTitle}>{imageTitle(base)}</h2>
        <button
          type="button"
          className={cx(styles.heart, favorite && styles.heartOn)}
          aria-pressed={favorite}
          aria-label="お気に入り"
          onClick={() => void onFavorite(id, !favorite).catch((e) => setNotice(describeError(e)))}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill={favorite ? "currentColor" : "none"} stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
            <path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z" />
          </svg>
        </button>
      </div>

      {notice ? <Notice tone="err">{notice}</Notice> : null}

      {/* プロンプト（元の日本語と送った英語） */}
      <div className={styles.detailBlock}>
        <div className={styles.detailLabelRow}>
          <span className={styles.detailLabel}>{base.kind === "edited" ? "指示" : "プロンプト"}</span>
          {prompt ? <CopyButton text={prompt} label="送ったプロンプト" /> : null}
        </div>
        {base.kind === "edited" && instruction && instruction !== prompt ? <p className={styles.promptJa}>{instruction}</p> : null}
        {promptJa ? <p className={styles.promptJa}>{promptJa}</p> : null}
        {prompt ? <p className={cx("mono", styles.promptEn)}>{prompt}</p> : <p className="muted">—</p>}
      </div>

      <dl className={styles.facts}>
        {base.kind === "edited" ? (
          <>
            <dt>方法</dt>
            <dd>{(img?.edit_method ?? item?.edit_method) === "mark" ? "印で囲んだ場所" : "全体"}</dd>
            <dt>元画像</dt>
            <dd>
              {parentId ? (
                <button type="button" className={styles.linkUnderline} onClick={() => onSelect(parentId)}>
                  {parent ? imageTitle(parent) : "開く"}
                </button>
              ) : (
                "—"
              )}
            </dd>
          </>
        ) : null}
        {img?.negative_prompt ? (
          <>
            <dt>ネガティブ</dt>
            <dd className={styles.factText}>{img.negative_prompt}</dd>
          </>
        ) : null}
        <dt>シード</dt>
        <dd className="mono">
          {base.seed ?? "—"}
          {base.seed != null ? <CopyButton text={String(base.seed)} label="シード" /> : null}
        </dd>
        <dt>サイズ</dt>
        <dd className="mono">
          {base.width} × {base.height}
        </dd>
        {img?.model_label ? (
          <>
            <dt>モデル</dt>
            <dd>{img.model_label}</dd>
          </>
        ) : null}
        {steps != null || cfg != null ? (
          <>
            <dt>steps · cfg</dt>
            <dd className="mono">
              {steps ?? "—"} · {cfg != null ? cfg.toFixed(1) : "—"}
            </dd>
          </>
        ) : null}
        {isVideo && (img?.duration ?? item?.duration) ? (
          <>
            <dt>長さ</dt>
            <dd className="mono">{(img?.duration ?? item?.duration ?? 0).toFixed(1)} 秒</dd>
          </>
        ) : null}
        {img?.seconds != null ? (
          <>
            <dt>所要時間</dt>
            <dd className="mono">{formatSeconds(img.seconds)}</dd>
          </>
        ) : null}
        {base.created_at ? (
          <>
            <dt>作成日時</dt>
            <dd className="mono">{DATE_TIME.format(new Date(base.created_at))}</dd>
          </>
        ) : null}
      </dl>

      {img?.ref_image_ids?.length ? (
        <div className={styles.detailBlock}>
          <span className={styles.detailLabel}>参考画像（渡した順）</span>
          <ol className={styles.refList}>
            {img.ref_image_ids.map((r, i) => (
              <li key={r}>
                {/* eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る */}
                <img src={thumbUrl(r)} alt={`参考画像 ${i + 1}`} className={styles.refThumb} />
              </li>
            ))}
          </ol>
        </div>
      ) : null}

      {parent || children.length ? (
        <div className={styles.detailBlock}>
          <span className={styles.detailLabel}>{isVideo ? "延長の系譜" : "編集の系譜"}</span>
          <ol className={styles.lineageRow}>
            {parent ? (
              <li>
                <button type="button" className={styles.lineageThumb} onClick={() => onSelect(parent.id)} aria-label={isVideo ? "延長の元の動画を開く" : `元画像（${imageTitle(parent)}）を開く`}>
                  {/* eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る */}
                  <img src={thumbUrl(parent.id)} alt="" />
                </button>
                <span className="muted">元</span>
              </li>
            ) : null}
            <li>
              <span className={cx(styles.lineageThumb, styles.lineageThumbOn)}>
                {/* eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る */}
                <img src={thumbUrl(id)} alt="" />
              </span>
              <span>これ</span>
            </li>
            {children.map((c, i) => (
              <li key={c.id}>
                <button type="button" className={styles.lineageThumb} onClick={() => onSelect(c.id)} aria-label={isVideo ? `この動画の延長 ${i + 1} を開く` : `この画像を元にした編集 ${i + 1} を開く`}>
                  {/* eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る */}
                  <img src={thumbUrl(c.id)} alt="" />
                </button>
                <span className="muted">{isVideo ? "延長" : "編集"} {i + 1}</span>
              </li>
            ))}
          </ol>
        </div>
      ) : null}

      {img?.descriptions?.length ? (
        <div className={styles.detailBlock}>
          <span className={styles.detailLabel}>説明文</span>
          {img.descriptions.map((d) => (
            <div key={d.id} className={styles.description}>
              <p>{d.text}</p>
              <div className={styles.descriptionFoot}>
                {d.truncated ? <span className={styles.warnText}>上限に達して途中で切れている可能性があります</span> : <span />}
                <CopyButton text={d.text} label="説明文" />
              </div>
            </div>
          ))}
        </div>
      ) : null}

      {isVideo ? (
        isVideoModel(caps) ? (
          <div className={styles.detailActions}>
            <ButtonLink href={`/?extend=${encodeURIComponent(id)}`} variant="primary" size="lg" block>
              続きを作る
            </ButtonLink>
            {/* 音声の作り直しは 1 回に作れる長さ（14.4 秒）まで。#165 */}
            {(img?.duration ?? item?.duration ?? 0) <= 345 / 24 + 0.01 ? (
              <div className={styles.actionRow}>
                <ButtonLink href={`/?audio=${encodeURIComponent(id)}`}>音声を作り直す</ButtonLink>
              </div>
            ) : null}
          </div>
        ) : null
      ) : (
      <div className={styles.detailActions}>
        {isGenerated && jobId ? (
          <ButtonLink href={`/?from=${encodeURIComponent(jobId)}`} variant="primary" size="lg" block>
            この条件で生成画面を開く
          </ButtonLink>
        ) : null}
        <div className={styles.actionRow}>
          {isGenerated && jobId ? (
            <Button disabled={busy} onClick={() => void anotherSeed()}>
              シード違い
            </Button>
          ) : null}
          <ButtonLink href={`/edit?image=${encodeURIComponent(id)}`}>編集</ButtonLink>
          {caps.text_generation ? <ButtonLink href={`/describe?image=${encodeURIComponent(id)}`}>説明文</ButtonLink> : null}
        </div>
      </div>
      )}
      <div className={styles.detailFoot}>
        <a className={styles.downloadLink} href={`${fileUrl(id)}?download=1`} download>
          {isVideo ? "MP4 を保存" : "PNG を保存"}
        </a>
        {isVideo ? (
          <a className={styles.downloadLink} href={`${fileUrl(id)}?download=1&audio=0`} download>
            音声なしで保存
          </a>
        ) : null}
        <Button variant="danger" onClick={() => setConfirm(true)}>
          削除
        </Button>
      </div>

      <Dialog
        open={confirm}
        onClose={() => setConfirm(false)}
        title={isVideo ? "この動画を削除しますか" : "この画像を削除しますか"}
        actions={
          <>
            <Button onClick={() => setConfirm(false)}>キャンセル</Button>
            <Button variant="danger" disabled={busy} onClick={() => void remove()}>
              削除する
            </Button>
          </>
        }
      >
        <p>画像のファイルと説明文も消え、元に戻せません。この画像を元にした編集の系譜からも見えなくなります。</p>
      </Dialog>
    </div>
  );
}
