"use client";

// 結果の欄（mocks/pc/01 の右側・mobile/01 の上）。いまのジョブの状態（待ち → 実行中 → 完了／失敗）と、
// n 枚の枠（できた画像・生成中・待機）、この画面で作った最近の画像を出す。

import Link from "next/link";
import { Button, cx, Notice, Progress } from "@/components/ui";
import { useNow } from "@/lib/clock";
import { errorMessage } from "@/lib/errors";
import { elapsedSeconds, formatAbout, formatClock, formatSeconds, parseSize, thumbUrl } from "@/lib/jobs";
import type { RecentImage } from "@/lib/persist";
import type { ImageOut, Job } from "@/lib/types";
import styles from "./generate.module.css";
import type { ViewerImage } from "./ImageViewer";

export type ResultPaneProps = {
  job: Job | null;
  /** 待ちのときの開始までの目安（秒） */
  startIn: number | null;
  perImage: number;
  recent: RecentImage[];
  onCancel: () => void;
  onRetry: () => void;
  cancelling: boolean;
  /** 画像と、前後へ移る範囲の一覧 */
  onOpen: (image: ViewerImage, list: ViewerImage[]) => void;
};

function pad2(i: number) {
  return String(i + 1).padStart(2, "0");
}

function imagesOf(job: Job): Array<ImageOut | undefined> {
  const total = Math.max(job.progress?.total || 0, job.params.n ?? 0, job.images?.length ?? 0, 1);
  const byIndex: Array<ImageOut | undefined> = Array.from({ length: total });
  (job.images ?? []).forEach((img, i) => {
    const at = img.index_in_job != null && img.index_in_job < total ? img.index_in_job : i;
    byIndex[at] = img;
  });
  return byIndex;
}

export function ResultPane({ job, startIn, perImage, recent, onCancel, onRetry, cancelling, onOpen }: ResultPaneProps) {
  const running = job?.status === "running";
  const now = useNow(running || job?.status === "queued");

  return (
    <section aria-label="結果" className={styles.results}>
      {job ? <JobStatusRow job={job} now={now} startIn={startIn} perImage={perImage} onCancel={onCancel} onRetry={onRetry} cancelling={cancelling} /> : null}
      <div className={styles.stage}>
        {job ? (
          <JobGrid job={job} onOpen={onOpen} />
        ) : (
          <div className={styles.emptyStage}>
            <p className={styles.emptyTitle}>ここに結果が出ます</p>
            <p className="muted">プロンプトを入れて「生成する」を押してください。Ctrl（⌘）＋ Enter でも送れます。</p>
          </div>
        )}
      </div>
      {recent.length ? (
        <div className={styles.recent}>
          <div className={styles.recentHead}>
            <span className="cap">この画面の結果</span>
            <span className={cx("muted", styles.recentNote)}>ジョブとライブラリにも残ります</span>
            <Link href="/library" className={styles.recentLink}>
              ライブラリで見る →
            </Link>
          </div>
          <ul className={styles.recentList}>
            {recent.map((img) => (
              <li key={img.id}>
                <button
                  type="button"
                  className={styles.recentItem}
                  onClick={() => onOpen({ ...img }, recent.map((r) => ({ ...r })))}
                  aria-label={`結果を拡大（seed ${img.seed ?? "不明"}）`}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る */}
                  <img
                    src={thumbUrl(img.id)}
                    alt={img.prompt}
                    width={img.width ?? undefined}
                    height={img.height ?? undefined}
                    loading="lazy"
                    className={styles.recentImg}
                    style={img.width && img.height ? { aspectRatio: `${img.width} / ${img.height}` } : undefined}
                  />
                </button>
                <span className={cx("muted mono", styles.recentSeed)}>{img.seed ?? "—"}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}

function JobStatusRow({
  job,
  now,
  startIn,
  perImage,
  onCancel,
  onRetry,
  cancelling,
}: {
  job: Job;
  now: number;
  startIn: number | null;
  perImage: number;
  onCancel: () => void;
  onRetry: () => void;
  cancelling: boolean;
}) {
  const total = Math.max(job.progress?.total || 0, job.params.n ?? 0, 1);
  const done = Math.min(job.progress?.done || 0, total);
  const cancelRequested = job.cancel_requested || cancelling;

  if (job.status === "failed") {
    return (
      <div className={styles.statusBox}>
        <Notice tone="err" title="生成できませんでした" action={<Button size="sm" onClick={onRetry}>やり直す</Button>}>
          {errorMessage(job.error?.kind ?? "unknown")}
        </Notice>
      </div>
    );
  }

  if (job.status === "queued") {
    return (
      <div role="status" className={styles.status}>
        <div className={styles.statusLine}>
          <span className="cap">待ち</span>
          <span className={styles.statusMain}>
            {job.queue?.position ? `${job.queue.position} 番目` : "次に始まります"}
          </span>
          {startIn ? <span className="muted mono">開始まで {formatAbout(startIn)}</span> : null}
          <Button size="sm" className={styles.statusAction} onClick={onCancel} disabled={cancelling}>
            取り消し
          </Button>
        </div>
        <Progress value={0} label={`${total} 枚中 0 枚`} valueText="待ち" />
        <p className={styles.statusNote}>待っている間に取り消すと、すぐに止まります。</p>
      </div>
    );
  }

  if (job.status === "running") {
    const elapsed = now ? elapsedSeconds(job.started_at, now) : null;
    // 1 枚あたりの目安: できた画像の実測の平均、無ければ Backend の残りの目安から、それも無ければ既定
    const measured = (job.images ?? []).map((i) => i.seconds).filter((v): v is number => v != null);
    const per = measured.length
      ? measured.reduce((a, b) => a + b, 0) / measured.length
      : job.queue && total > done
        ? job.queue.eta_seconds / (total - done)
        : perImage;
    const eta = per * total;
    const remaining = elapsed != null ? Math.max(0, eta - elapsed) : null;
    // 1 枚ずつしか進み具合が取れないので、いまの 1 枚の分は経過時間で少しずつ伸ばす（その 1 枚の 9 割まで）
    const partial = elapsed != null && eta > 0 ? Math.min(elapsed / eta, (done + 0.9) / total) : 0;
    const value = Math.max(done / total, partial);
    const current = Math.min(done + 1, total);
    return (
      <div role="status" className={styles.status}>
        <div className={styles.statusLine}>
          <span className="cap">実行中</span>
          <span className={styles.statusMain} data-testid="job-progress">
            {total} 枚中 {current} 枚目
          </span>
          <span className="muted mono">
            {elapsed != null ? <span className={styles.pcOnlyInline}>{formatClock(elapsed)} 経過 · </span> : null}
            残り {remaining != null ? `約 ${formatClock(remaining)}` : "—"}
          </span>
          <Button size="sm" className={styles.statusAction} onClick={onCancel} disabled={cancelRequested}>
            {cancelRequested ? "取り消し中" : "取り消し"}
          </Button>
        </div>
        <Progress value={value} label={`${total} 枚中 ${done} 枚できました`} valueText={`${total} 枚中 ${done} 枚`} />
        <p className={styles.statusNote}>
          {cancelRequested
            ? "いま作っている 1 枚が終わったところで止めます。"
            : "実行中の 1 枚は終わるまで止まりません。取り消すと次の 1 枚から止めます。"}
        </p>
      </div>
    );
  }

  // done・cancelled
  const label = job.status === "done" ? "完了" : "取り消し";
  return (
    <div role="status" className={styles.status}>
      <div className={styles.statusLine}>
        <span className="cap">{label}</span>
        <span className={styles.statusMain}>
          {job.status === "done" ? `${job.images?.length ?? done} 枚` : `${total} 枚中 ${done} 枚で止めました`}
        </span>
        {job.seconds != null ? <span className="muted mono">{formatSeconds(job.seconds)}</span> : null}
      </div>
    </div>
  );
}

function JobGrid({ job, onOpen }: { job: Job; onOpen: ResultPaneProps["onOpen"] }) {
  const slots = imagesOf(job);
  const dims = parseSize(job.params.size);
  const ratio = dims ? `${dims[0]} / ${dims[1]}` : "1 / 1";
  const prompt = String(job.params.prompt ?? "");
  const toViewer = (img: ImageOut, i: number): ViewerImage => ({
    id: img.id,
    seed: img.seed ?? null,
    width: img.width ?? dims?.[0] ?? null,
    height: img.height ?? dims?.[1] ?? null,
    prompt,
    label: pad2(i),
  });
  const done = slots.flatMap((img, i) => (img ? [toViewer(img, i)] : []));
  return (
    <div className={cx(styles.grid, slots.length === 1 && styles.gridOne)}>
      {slots.map((img, i) => {
        if (img) {
          const w = img.width ?? dims?.[0] ?? null;
          const h = img.height ?? dims?.[1] ?? null;
          return (
            <figure key={img.id} className={styles.figure} data-testid="result-image">
              <button
                type="button"
                className={styles.figureButton}
                onClick={() => onOpen(toViewer(img, i), done)}
                aria-label={`${pad2(i)} を拡大`}
              >
                {/* eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る */}
                <img
                  src={thumbUrl(img.id)}
                  alt={prompt || `結果 ${i + 1}`}
                  width={w ?? undefined}
                  height={h ?? undefined}
                  className={styles.figureImg}
                  style={{ aspectRatio: w && h ? `${w} / ${h}` : ratio }}
                />
              </button>
              <figcaption className={cx("muted mono", styles.caption)}>
                {pad2(i)} · {img.seed ?? "—"}
                {img.seconds != null ? ` · ${formatSeconds(img.seconds)}` : ""}
              </figcaption>
            </figure>
          );
        }
        const generating = job.status === "running" && i === (job.progress?.done || 0);
        const label = generating ? "生成中" : job.status === "running" || job.status === "queued" ? "待機" : "—";
        return (
          <figure key={`slot-${i}`} className={styles.figure}>
            <div
              className={cx("img-placeholder", styles.placeholder, generating && "shimmer", generating && styles.placeholderActive)}
              style={{ aspectRatio: ratio }}
            >
              <span className="muted mono">{label}</span>
            </div>
            <figcaption className={cx("muted mono", styles.caption)}>{pad2(i)} · —</figcaption>
          </figure>
        );
      })}
    </div>
  );
}
