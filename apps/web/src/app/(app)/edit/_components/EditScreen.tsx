"use client";

// 編集（/edit）。見た目の正本は mocks/pc/02（描く）・14（結果）・mobile/05、機能は ui-requirements 5.3 節。
// - 元画像は ?image=<id>（ライブラリ・生成結果の「編集」から来る）。ライブラリから選び直す・アップロードもできる
// - 送ったジョブは ?job=<id>。終わったら、キャンバスの代わりに元画像と結果を並べる
// - 「履歴」から選ぶと、そのリクエストの元画像・指示・方法を戻して結果を出す（?image= と ?job= を差し替える）。
//   印は戻さない（結果の「印を見せる」で送った印を見られる）。「＋ 新規」で元画像も指示も空にする
// - 指示と方法は localStorage に残す。印（ストローク）は画面の中だけ（元画像が変わったら消す）
// - 送信は POST /api/jobs/edit（multipart。印はストロークだけの透過 PNG）

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useId, useMemo, useRef, useState, useSyncExternalStore } from "react";
import useSWR from "swr";
import { Button, ButtonHint, ButtonLink, cx, Dialog, Notice, Progress, Segmented, Spinner, TextArea } from "@/components/ui";
import { imageTitle } from "@/components/media/format";
import { Fullscreen } from "@/components/media/Fullscreen";
import { useTrackedJob } from "@/components/media/jobs";
import { LibraryPicker } from "@/components/media/LibraryPicker";
import { RequestHistory } from "@/components/media/RequestHistory";
import { useTranslator } from "@/components/media/translate";
import { isImageFile, uploadImages } from "@/components/media/upload";
import { api, ApiError } from "@/lib/api";
import { useNow } from "@/lib/clock";
import { describeError, errorMessage } from "@/lib/errors";
import { jobEvents, jobFromEvent } from "@/lib/events";
import { elapsedSeconds, fileUrl, formatAbout, formatClock, formatSeconds, thumbUrl } from "@/lib/jobs";
import type {
  EditJob,
  EditMethod,
  ImageOut,
  Job,
  JobAcceptedWithWarnings,
  LibraryImage,
  LibraryListItem,
  Lineage,
  TranslateTarget,
} from "@/lib/types";
import { useModel } from "@/lib/model";
import {
  buildEditBody,
  buildEditPrompt,
  loadEditForm,
  H3_EDIT_PREFIX,
  MARK_SUFFIX,
  needsMarkHint,
  saveEditForm,
  validateEdit,
  type EditErrors,
  type EditFormState,
} from "../_lib/prompt";
import { brushWidth, BRUSH_SIZES, hasStrokes, strokesToPng, type BrushSize, type Stroke } from "../_lib/strokes";
import styles from "./edit.module.css";
import { MarkCanvas, StrokeOverlay } from "./MarkCanvas";

/** 編集 1 回の目安（ui-requirements 1 節: 12〜25 秒） */
const EDIT_SECONDS = 20;

function subscribeNothing() {
  return () => {};
}

export function EditScreen() {
  const mounted = useSyncExternalStore(subscribeNothing, () => true, () => false);
  if (!mounted) {
    return (
      <div className={styles.screen} aria-busy="true">
        <Spinner label="読み込み中" />
      </div>
    );
  }
  return <EditForm />;
}

function editUrl(imageId: string | null, jobId: string | null): string {
  const p = new URLSearchParams();
  if (imageId) p.set("image", imageId);
  if (jobId) p.set("job", jobId);
  const s = p.toString();
  return s ? `/edit?${s}` : "/edit";
}

function EditForm() {
  const router = useRouter();
  const search = useSearchParams();
  const sourceId = search.get("image");
  const jobId = search.get("job");
  const instructionId = useId();
  const methodLabelId = useId();
  const uploadId = useId();
  const instructionRef = useRef<HTMLTextAreaElement>(null);

  const [form, setForm] = useState<EditFormState>(() => loadEditForm());
  const [strokes, setStrokes] = useState<Stroke[]>([]);
  const [strokesFor, setStrokesFor] = useState<string | null>(sourceId);
  const [mode, setMode] = useState<"draw" | "view">("draw");
  const [brush, setBrush] = useState<BrushSize>("M");
  const [errors, setErrors] = useState<EditErrors>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [layout, setLayout] = useState<"side" | "overlay">("side");
  const [showMark, setShowMark] = useState(false);
  const [compareId, setCompareId] = useState<string | null>(null);
  /** 送ったときの印（結果の「印を見せる」に使う） */
  const [sentStrokes, setSentStrokes] = useState<Stroke[]>([]);
  const { translating, translate } = useTranslator();

  // 元画像が変わったら印を消す（描画中の state を前の画像に残さない）
  if (strokesFor !== sourceId) {
    setStrokesFor(sourceId);
    setStrokes([]);
    setCompareId(null);
  }

  const patch = useCallback((p: Partial<EditFormState>) => setForm((f) => ({ ...f, ...p })), []);
  useEffect(() => saveEditForm(form), [form]);

  const { data: source, error: sourceError } = useSWR<LibraryImage>(
    sourceId ? `/api/images/${encodeURIComponent(sourceId)}` : null,
    { revalidateOnFocus: false },
  );

  const goTo = useCallback(
    (imageId: string | null, nextJob: string | null, push = false) => {
      const url = editUrl(imageId, nextJob);
      if (push) router.push(url, { scroll: false });
      else router.replace(url, { scroll: false });
    },
    [router],
  );

  const { job, startIn, queueEta } = useTrackedJob(jobId, () => goTo(sourceId, null));
  const result: ImageOut | null = job?.status === "done" ? (job.images?.[0] ?? null) : null;
  const active = job?.status === "queued" || job?.status === "running";

  // 系譜（結果があれば結果の、無ければ元画像の。親を根まで辿る）
  const lineage = useLineageChain(result?.id ?? sourceId);
  const markImageId = (job as EditJob | null)?.mark_image_id ?? null;

  const width = source?.width ?? 0;
  const height = source?.height ?? 0;
  const marked = hasStrokes(strokes);
  const busy = submitting || translating != null;
  const hint = needsMarkHint(form.method, form.instruction);
  const { caps } = useModel();
  const sendPrompt = buildEditPrompt(form.method, form.instruction, caps.model_type);

  /** 履歴から選んだリクエスト: 元画像・指示・方法を戻し、その結果を出す */
  function openRequest(picked: Job) {
    const p = picked.params;
    patch({
      method: p.method === "mark" ? "mark" : "whole",
      instruction: String(p.instruction ?? ""),
      instructionJa: p.instruction_ja ? String(p.instruction_ja) : null,
      undoInstruction: null,
    });
    setErrors({});
    setNotice(null);
    setSentStrokes([]);
    setShowMark(false);
    setCompareId(null);
    goTo((picked as EditJob).source_image_id ?? null, picked.id);
  }

  /** 「＋ 新規」: 元画像と指示を空にする（前のリクエストは履歴に残る） */
  function newRequest() {
    patch({ instruction: "", instructionJa: null, undoInstruction: null });
    setErrors({});
    setNotice(null);
    setSentStrokes([]);
    goTo(null, null);
  }

  async function submit() {
    if (busy || active) return;
    const errs = validateEdit({ sourceId, method: form.method, instruction: form.instruction, marked });
    setErrors(errs);
    if (Object.keys(errs).length) {
      if (errs.instruction) instructionRef.current?.focus();
      return;
    }
    setSubmitting(true);
    setNotice(null);
    try {
      const mark = form.method === "mark" ? await strokesToPng(strokes, width, height) : null;
      const body = buildEditBody({
        sourceId: sourceId!,
        method: form.method,
        instruction: form.instruction,
        instructionJa: form.instructionJa,
        mark,
      });
      const res = await api<JobAcceptedWithWarnings>("/api/jobs/edit", { method: "POST", body });
      const accepted: Job = { ...res.job, queue: res.job.queue ?? res.queue ?? null };
      jobEvents().upsertJob(accepted);
      setSentStrokes(form.method === "mark" ? strokes : []);
      setShowMark(false);
      setCompareId(null);
      goTo(sourceId, accepted.id);
      void jobEvents().refresh().catch(() => {});
    } catch (e) {
      if (e instanceof ApiError && e.fields.length) {
        const out: EditErrors = {};
        for (const f of e.fields) {
          const loc = String(f.loc[0] ?? "");
          if (loc === "instruction") out.instruction = errorMessage("invalid");
          if (loc === "mark") out.mark = errorMessage(e.kind === "invalid" ? "empty_mark" : e.kind);
        }
        setErrors(out);
      }
      setNotice(describeError(e));
    } finally {
      setSubmitting(false);
    }
  }

  async function onTranslate(target: TranslateTarget) {
    const text = form.instruction.trim();
    if (!text) {
      setErrors((er) => ({ ...er, instruction: "訳す文を入れてください。" }));
      instructionRef.current?.focus();
      return;
    }
    setNotice(null);
    try {
      const translated = await translate(text, target);
      if (translated == null) return;
      const original = form.instruction;
      patch({ instruction: translated, undoInstruction: original, instructionJa: target === "en" ? original : null });
      setErrors((er) => ({ ...er, instruction: undefined }));
    } catch (e) {
      setNotice(describeError(e));
    }
  }

  async function onUpload(files: FileList | null) {
    const list = Array.from(files ?? []).filter(isImageFile);
    if (!list.length) return;
    setUploading(true);
    setNotice(null);
    try {
      const [img] = await uploadImages(list.slice(0, 1));
      if (img) goTo(img.id, null, true);
    } catch (e) {
      setNotice(describeError(e));
    } finally {
      setUploading(false);
    }
  }

  async function cancel() {
    if (!job) return;
    setCancelling(true);
    try {
      const res = await api<Job | { job: Job } | undefined>(`/api/jobs/${encodeURIComponent(job.id)}/cancel`, { method: "POST" });
      const j = jobFromEvent(res);
      jobEvents().upsertJob(j ?? { ...job, cancel_requested: true });
    } catch (e) {
      setNotice(describeError(e));
    } finally {
      setCancelling(false);
    }
  }

  async function removeResult() {
    if (!result) return;
    try {
      await api(`/api/images/${encodeURIComponent(result.id)}`, { method: "DELETE" });
      setDeleteOpen(false);
      goTo(sourceId, null);
    } catch (e) {
      setDeleteOpen(false);
      setNotice(describeError(e));
    }
  }

  function continueFrom(img: { id: string }) {
    setSentStrokes([]);
    goTo(img.id, null, true);
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      void submit();
    }
  }

  const startText = queueEta == null ? "" : queueEta > 0 ? `開始まで ${formatAbout(queueEta)}` : "すぐに開始";
  const showResult = !!(result && source);
  const compared = useMemo(() => {
    if (!compareId || !lineage) return null;
    return [...lineage.chain, ...lineage.children].find((i) => i.id === compareId) ?? null;
  }, [compareId, lineage]);

  return (
    <div className={styles.screen} onKeyDown={onKeyDown}>
      <form
        className={styles.panel}
        aria-label="編集の条件"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <div className={styles.panelBody}>
          <RequestHistory
            kind="edit"
            currentJobId={jobId}
            onSelect={openRequest}
            onNew={newRequest}
            onDeleted={(id) => {
              if (id === jobId) newRequest();
            }}
            disabled={submitting}
          />
          {/* 元画像 */}
          <div className={styles.block}>
            <div className={cx(styles.labelRow, styles.pcOnly)}>
              <span>元画像</span>
              <button type="button" className={styles.linkButton} onClick={() => setPickerOpen(true)}>
                ライブラリから選び直す
              </button>
            </div>
            <div className={styles.source}>
              {source ? (
                <>
                  {/* eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る */}
                  <img src={thumbUrl(source.id)} alt="" className={styles.sourceThumb} width={source.width} height={source.height} />
                  <div className={styles.sourceText}>
                    <span className={styles.sourceTitle}>{imageTitle(source)}</span>
                    <span className="muted mono">
                      {source.width} × {source.height}
                      {source.seed != null ? ` · seed ${source.seed}` : ""}
                    </span>
                  </div>
                </>
              ) : (
                <span className="muted">{sourceId && !sourceError ? "読み込み中" : "元画像がまだありません"}</span>
              )}
              <button type="button" className={cx(styles.linkButton, styles.mobileOnly)} onClick={() => setPickerOpen(true)}>
                選び直す
              </button>
            </div>
            <div className={styles.sourceTools}>
              <label htmlFor={uploadId} className={cx(styles.linkButton, uploading && styles.disabled)}>
                {uploading ? "アップロード中" : "画像をアップロード"}
              </label>
              <input
                id={uploadId}
                type="file"
                accept="image/*,.heic,.heif"
                className="visually-hidden"
                disabled={uploading}
                onChange={(e) => {
                  void onUpload(e.currentTarget.files);
                  e.currentTarget.value = "";
                }}
              />
            </div>
            {sourceError ? <p className={styles.errorText}>{describeError(sourceError)}</p> : null}
            {errors.source ? <p className={styles.errorText}>{errors.source}</p> : null}
          </div>

          {/* 編集する場所 */}
          <div className={styles.block}>
            <div className={styles.labelRow}>
              <span id={methodLabelId}>編集する場所</span>
            </div>
            <Segmented<EditMethod>
              labelledBy={methodLabelId}
              value={form.method}
              onChange={(method) => {
                patch({ method });
                setErrors((er) => ({ ...er, mark: undefined }));
              }}
              options={[
                { value: "whole", label: "全体" },
                { value: "mark", label: "印で囲んだ場所" },
              ]}
            />
            {errors.mark ? <p className={styles.errorText}>{errors.mark}</p> : null}
          </div>

          {/* 指示 */}
          <div className={styles.block}>
            <div className={styles.labelRow}>
              <label htmlFor={instructionId}>指示</label>
              <span className="muted mono">{[...form.instruction].length}</span>
            </div>
            <div className={cx(styles.promptBox, errors.instruction && styles.promptBoxInvalid)}>
              <TextArea
                ref={instructionRef}
                id={instructionId}
                rows={5}
                className={styles.prompt}
                value={form.instruction}
                readOnly={translating != null}
                invalid={!!errors.instruction}
                aria-describedby={cx(errors.instruction && `${instructionId}-error`, hint && `${instructionId}-hint`) || undefined}
                placeholder="どう変えたいかを日本語か英語で書いてください"
                onChange={(e) => {
                  const instruction = e.currentTarget.value;
                  patch(instruction.trim() ? { instruction } : { instruction, instructionJa: null, undoInstruction: null });
                  if (errors.instruction) setErrors((er) => ({ ...er, instruction: undefined }));
                }}
              />
              {/* 翻訳は文章を作れないモデル（MiniMax-H3-Image）では出さない（#92） */}
              {caps.text_generation ? (
              <div className={styles.promptTools}>
                <Button variant="ghost" size="sm" disabled={busy} onClick={() => onTranslate("en")}>
                  日本語 → 英語
                </Button>
                <Button variant="ghost" size="sm" disabled={busy} onClick={() => onTranslate("ja")}>
                  英語 → 日本語
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={busy || form.undoInstruction == null}
                  onClick={() => patch({ instruction: form.undoInstruction ?? "", undoInstruction: null, instructionJa: null })}
                >
                  戻す
                </Button>
                {translating ? <Spinner label="翻訳中" showLabel className={styles.translating} /> : null}
              </div>
              ) : null}
            </div>
            {errors.instruction ? (
              <p id={`${instructionId}-error`} className={styles.errorText}>
                {errors.instruction}
              </p>
            ) : null}
            {hint ? (
              <p id={`${instructionId}-hint`} className={styles.warn} data-testid="mark-hint">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
                  <circle cx="12" cy="12" r="9" />
                  <path d="M12 7.5v5.5M12 16.5v.01" />
                </svg>
                <span>
                  指示が印の場所を指していません。「印で囲んだ傘を…」「the circled umbrella」のように書くと効きやすくなります。
                </span>
              </p>
            ) : null}
          </div>

          {/* 送るプロンプト */}
          <div className={styles.block}>
            <div className={styles.labelRow}>
              <span>送るプロンプト</span>
              {form.method === "mark" || caps.model_type === "minimax" ? <span className="muted">定型文つき</span> : null}
            </div>
            <p className={cx("mono", styles.sendPrompt)} data-testid="send-prompt">
              {form.instruction.trim() ? (
                form.method === "mark" ? (
                  <>
                    {caps.model_type === "minimax" ? <span className={styles.suffix}>{H3_EDIT_PREFIX}</span> : null}
                    {form.instruction.trim()} <span className={styles.suffix}>{MARK_SUFFIX}</span>
                  </>
                ) : (
                  sendPrompt
                )
              ) : (
                <span className="muted">指示を入れると、ここに出ます</span>
              )}
            </p>
          </div>
        </div>

        <div className={styles.submitBar}>
          {notice ? (
            <Notice tone="err" className={styles.notice}>
              {notice}
            </Notice>
          ) : null}
          <div className={styles.estimate}>
            <span>目安 {formatAbout(EDIT_SECONDS)}</span>
            <span>{startText}</span>
          </div>
          <Button
            type="submit"
            variant="primary"
            size="lg"
            block
            disabled={submitting || active || !sourceId}
            aria-busy={submitting || undefined}
          >
            {submitting ? "送信中" : showResult ? "同じ指示でもう一度" : "編集する"}
            <span className={styles.pcOnlyInline}>
              <ButtonHint>Ctrl ↵</ButtonHint>
            </span>
          </Button>
        </div>
      </form>

      <section className={styles.stage} aria-label={showResult ? "元画像と結果" : "キャンバス"}>
        {/* 上の帯: 道具（描く）か、状態（実行中・完了） */}
        <div className={styles.toolbar}>
          {job && (active || job.status === "failed" || job.status === "cancelled") ? (
            <JobLine job={job} startIn={startIn} cancelling={cancelling} onCancel={cancel} onRetry={() => void submit()} />
          ) : showResult && result ? (
            <>
              <span role="status" className={styles.doneLine}>
                <span className={styles.dotOk} aria-hidden="true" />
                <span>完了</span>
                <span className="muted mono">
                  {formatSeconds(job?.seconds ?? result.seconds)}
                  {result.seed != null ? ` · seed ${result.seed}` : ""} · {result.width} × {result.height}
                </span>
              </span>
              <div className={styles.toolbarEnd}>
                <Segmented
                  label="見せ方"
                  value={layout}
                  onChange={setLayout}
                  options={[
                    { value: "side", label: "並べる" },
                    { value: "overlay", label: "重ねる" },
                  ]}
                />
                {markImageId || sentStrokes.length ? (
                  <Button variant="ghost" size="sm" aria-pressed={showMark} onClick={() => setShowMark((v) => !v)}>
                    印を見せる
                  </Button>
                ) : null}
              </div>
            </>
          ) : (
            <>
              <Segmented
                label="描く・見る"
                value={mode}
                onChange={setMode}
                options={[
                  { value: "draw", label: "描く" },
                  { value: "view", label: "見る" },
                ]}
              />
              <Segmented<BrushSize>
                label="線の太さ"
                value={brush}
                onChange={setBrush}
                options={BRUSH_SIZES.map((s) => ({ value: s, label: s }))}
              />
              <Button variant="ghost" size="sm" className={styles.pcOnlyFlex} disabled={!strokes.length} onClick={() => setStrokes((s) => s.slice(0, -1))}>
                消す
              </Button>
              <Button variant="ghost" size="sm" disabled={!strokes.length} onClick={() => setStrokes([])}>
                全部消す
              </Button>
            </>
          )}
        </div>

        <div className={styles.canvasArea}>
          {!sourceId ? (
            <div className={styles.emptyStage}>
              <p className={styles.emptyTitle}>元画像を選んでください</p>
              <p className="muted">ライブラリの画像か、手元の画像を編集できます。</p>
              <div className={styles.emptyActions}>
                <Button variant="primary" onClick={() => setPickerOpen(true)}>
                  ライブラリから選ぶ
                </Button>
                <label htmlFor={uploadId} className={styles.uploadButton}>
                  画像をアップロード
                </label>
              </div>
            </div>
          ) : !source ? (
            <div className={styles.emptyStage}>
              {sourceError ? <p className="muted">{describeError(sourceError)}</p> : <Spinner label="読み込み中" />}
            </div>
          ) : showResult && result ? (
            <Compare
              source={source}
              result={compared ?? result}
              layout={layout}
              strokes={showMark && !markImageId ? sentStrokes : []}
              markImageId={showMark ? markImageId : null}
            />
          ) : (
            <MarkCanvas
              key={source.id}
              src={fileUrl(source.id)}
              alt={source.prompt || "元画像"}
              width={source.width}
              height={source.height}
              strokes={strokes}
              onStroke={(s) => {
                setStrokes((all) => [...all, s]);
                setErrors((er) => ({ ...er, mark: undefined }));
              }}
              mode={form.method === "whole" ? "view" : mode}
              brush={brushWidth(brush, source.width, source.height)}
              disabled={active || form.method === "whole"}
            />
          )}
        </div>
        {source && !showResult ? (
          <p className={styles.canvasHint}>
            {form.method === "whole"
              ? "「全体」では印は使いません。指示だけで画像全体を編集します。"
              : "1 本指で描く · 2 本指で拡大と移動 · 「見る」に切り替えると描けません"}
          </p>
        ) : null}

        {showResult && result ? (
          <div className={styles.resultActions}>
            <Button variant="primary" size="sm" onClick={() => continueFrom(compared ?? result)}>
              この結果を元画像にして続ける
            </Button>
            <a className={styles.actionLink} href={`${fileUrl((compared ?? result).id)}?download=1`} download>
              PNG を保存
            </a>
            <ButtonLink size="sm" href={`/library?image=${encodeURIComponent((compared ?? result).id)}`}>
              ライブラリで開く
            </ButtonLink>
            {caps.text_generation ? (
              <ButtonLink size="sm" href={`/describe?image=${encodeURIComponent((compared ?? result).id)}`}>
                説明文を作る
              </ButtonLink>
            ) : null}
            {!compared ? (
              <Button size="sm" variant="danger" className={styles.pushRight} onClick={() => setDeleteOpen(true)}>
                この結果を削除
              </Button>
            ) : null}
          </div>
        ) : null}

        {source ? (
          <LineageStrip
            lineage={lineage ?? null}
            source={source}
            result={result}
            selected={compareId}
            onSelect={showResult ? (id) => setCompareId((c) => (c === id || id === result?.id ? null : id)) : undefined}
          />
        ) : null}
      </section>

      <LibraryPicker
        open={pickerOpen}
        onClose={() => setPickerOpen(false)}
        title="元画像を選ぶ"
        onPick={([img]) => {
          setPickerOpen(false);
          if (img) goTo(img.id, null, true);
        }}
      />
      <Dialog
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        title="この結果を削除しますか"
        actions={
          <>
            <Button onClick={() => setDeleteOpen(false)}>キャンセル</Button>
            <Button variant="danger" onClick={() => void removeResult()}>
              削除する
            </Button>
          </>
        }
      >
        <p>ライブラリからも消えます。元に戻せません。</p>
      </Dialog>
    </div>
  );
}

function JobLine({
  job,
  startIn,
  cancelling,
  onCancel,
  onRetry,
}: {
  job: Job;
  startIn: number | null;
  cancelling: boolean;
  onCancel: () => void;
  onRetry: () => void;
}) {
  const now = useNow(job.status === "running");
  if (job.status === "failed") {
    return (
      <Notice tone="err" title="編集できませんでした" className={styles.jobNotice} action={<Button size="sm" onClick={onRetry}>やり直す</Button>}>
        {errorMessage(job.error?.kind ?? "unknown")}
      </Notice>
    );
  }
  if (job.status === "cancelled") {
    return (
      <span role="status" className={styles.doneLine}>
        <span className="cap">取り消し</span>
        <span className="muted">編集を取り消しました。</span>
      </span>
    );
  }
  const elapsed = now ? elapsedSeconds(job.started_at, now) : null;
  const eta = job.queue?.eta_seconds ?? EDIT_SECONDS;
  const value = job.status === "running" && elapsed != null ? Math.min(0.9, elapsed / Math.max(eta, EDIT_SECONDS)) : 0;
  const requested = job.cancel_requested || cancelling;
  return (
    <div role="status" className={styles.jobLine}>
      <div className={styles.jobLineHead}>
        <span className="cap">{job.status === "queued" ? "待ち" : "実行中"}</span>
        <span data-testid="edit-progress">
          {job.status === "queued" ? (job.queue?.position ? `${job.queue.position} 番目` : "次に始まります") : "編集しています"}
        </span>
        <span className="muted mono">
          {job.status === "queued"
            ? startIn
              ? `開始まで ${formatAbout(startIn)}`
              : ""
            : `${elapsed != null ? `${formatClock(elapsed)} 経過 · ` : ""}目安 ${formatAbout(eta)}`}
        </span>
        <Button size="sm" className={styles.pushRight} disabled={requested} onClick={onCancel}>
          {requested ? "取り消し中" : "取り消し"}
        </Button>
      </div>
      <Progress value={value} label="編集の進み具合" valueText={job.status === "queued" ? "待ち" : "実行中"} />
    </div>
  );
}

/** 画面に出す画像の最小の形（詳細・一覧・ジョブの結果のどれでもよい） */
type Pic = Pick<ImageOut, "id" | "width" | "height" | "kind"> & { created_at?: string };

/** 系譜: 根から base までの列（古い順）と、base の子。親を GET /api/images/{id}/lineage で辿る */
type LineageChain = { chain: LibraryListItem[]; children: LibraryListItem[] };
const MAX_DEPTH = 12;

async function loadChain(id: string): Promise<LineageChain> {
  const chain: LibraryListItem[] = [];
  let children: LibraryListItem[] = [];
  let cur: string | null = id;
  for (let i = 0; cur && i < MAX_DEPTH; i++) {
    const l: Lineage = await api<Lineage>(`/api/images/${encodeURIComponent(cur)}/lineage`);
    if (i === 0) {
      chain.unshift(l.image);
      children = l.children ?? [];
    }
    if (l.parent) chain.unshift(l.parent);
    cur = l.parent?.id ?? null;
  }
  return { chain, children };
}

function useLineageChain(id: string | null): LineageChain | null {
  const { data } = useSWR<LineageChain>(id ? ["lineage-chain", id] : null, ([, i]: [string, string]) => loadChain(i), {
    revalidateOnFocus: false,
    shouldRetryOnError: false,
  });
  return data ?? null;
}

/** 元画像と結果（並べる: PC は横、モバイルは縦／重ねる: 押している間は元画像）。「全画面」で 2 枚を前後に見る（#72） */
function Compare({
  source,
  result,
  layout,
  strokes,
  markImageId,
}: {
  source: Pic;
  result: Pic;
  layout: "side" | "overlay";
  strokes: Stroke[];
  markImageId: string | null;
}) {
  const [peek, setPeek] = useState(false);
  // 全画面で見ている画像（0 = 元画像、1 = 結果）
  const [full, setFull] = useState<number | null>(null);
  const fullscreen = (
    <Fullscreen
      images={[
        { src: fileUrl(source.id), alt: "元画像", label: `元画像 · ${imageTitle(source)}` },
        { src: fileUrl(result.id), alt: "結果", label: `結果 · ${imageTitle(result)}` },
      ]}
      index={full}
      onIndex={setFull}
      onClose={() => setFull(null)}
    />
  );
  const fullButton = (index: number, name: string) => (
    <Button variant="ghost" size="sm" className={styles.captionButton} aria-label={`${name}を全画面で見る`} onClick={() => setFull(index)}>
      全画面
    </Button>
  );
  const mark = markImageId ? (
    // eslint-disable-next-line @next/next/no-img-element -- 印（透過 PNG）を元画像に重ねる
    <img src={fileUrl(markImageId)} alt="" className={styles.markOverlay} data-testid="mark-overlay" />
  ) : strokes.length ? (
    <StrokeOverlay strokes={strokes} width={source.width} height={source.height} />
  ) : null;
  if (layout === "overlay") {
    const img = peek ? source : result;
    return (
      <div className={styles.compareOne}>
        <figure className={styles.compareFigure}>
          <button
            type="button"
            className={styles.compareFrame}
            style={{ aspectRatio: `${img.width} / ${img.height}` }}
            onPointerDown={() => setPeek(true)}
            onPointerUp={() => setPeek(false)}
            onPointerLeave={() => setPeek(false)}
            onKeyDown={(e) => e.key === " " && setPeek(true)}
            onKeyUp={() => setPeek(false)}
            aria-label="押している間は元画像を見せる"
          >
            {/* eslint-disable-next-line @next/next/no-img-element -- Backend が配る画像 */}
            <img src={fileUrl(img.id)} alt={peek ? "元画像" : "結果"} className={styles.compareImg} />
            {peek ? mark : null}
          </button>
          <figcaption className={cx("muted mono", styles.caption)}>
            {peek ? `元画像 · ${imageTitle(source)}` : `結果 · ${imageTitle(result)}`} · 押している間は元画像
            {fullButton(1, "結果")}
          </figcaption>
        </figure>
        {fullscreen}
      </div>
    );
  }
  return (
    <div className={styles.compare}>
      <figure className={styles.compareFigure}>
        <div className={styles.compareFrame} style={{ aspectRatio: `${source.width} / ${source.height}` }}>
          {/* eslint-disable-next-line @next/next/no-img-element -- Backend が配る画像 */}
          <img src={fileUrl(source.id)} alt="元画像" className={styles.compareImg} />
          {mark}
        </div>
        <figcaption className={cx("muted mono", styles.caption)}>
          元画像 · {imageTitle(source)}
          {fullButton(0, "元画像")}
        </figcaption>
      </figure>
      <figure className={styles.compareFigure} data-testid="edit-result">
        <div className={cx(styles.compareFrame, styles.compareFrameOn)} style={{ aspectRatio: `${result.width} / ${result.height}` }}>
          {/* eslint-disable-next-line @next/next/no-img-element -- Backend が配る画像 */}
          <img src={fileUrl(result.id)} alt="結果" className={styles.compareImg} />
        </div>
        <figcaption className={cx("mono", styles.caption)}>
          <span>結果</span> <span className="muted">· {imageTitle(result)}</span>
          {fullButton(1, "結果")}
        </figcaption>
      </figure>
      {fullscreen}
    </div>
  );
}

/** 編集の系譜（根 → … → 元画像 → 結果 → これから）。結果があるときは押すと結果の側に出す */
function LineageStrip({
  lineage,
  source,
  result,
  selected,
  onSelect,
}: {
  lineage: LineageChain | null;
  source: Pic;
  result: Pic | null;
  selected: string | null;
  onSelect?: (id: string) => void;
}) {
  // Backend の系譜が読めなければ、元画像と結果だけで出す
  const chain: Pic[] = useMemo(() => {
    const base: Pic[] = lineage ? [...lineage.chain] : [];
    const ids = new Set(base.map((i) => i.id));
    if (!ids.has(source.id)) {
      const at = result ? base.findIndex((i) => i.id === result.id) : -1;
      if (at >= 0) base.splice(at, 0, source);
      else base.push(source);
      ids.add(source.id);
    }
    if (result && !ids.has(result.id)) base.push(result);
    return base;
  }, [lineage, source, result]);
  const current = result?.id ?? source.id;
  const labels = useMemo(() => {
    let edits = 0;
    return chain.map((img) => (img.kind === "edited" ? `編集 ${++edits}` : img.kind === "uploaded" ? "アップロード" : "生成"));
  }, [chain]);
  return (
    <div className={styles.lineage}>
      <div className={styles.lineageHead}>
        <span className="muted">編集の系譜</span>
        {onSelect ? <span className={cx("muted", styles.pcOnlyInline)}>クリックで、その画像を結果の側に出します</span> : null}
      </div>
      <ol className={styles.lineageList}>
        {chain.map((img, i) => {
          const label = labels[i];
          const now = img.id === current;
          const on = selected ? img.id === selected : now;
          const thumb = (
            // eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る
            <img src={thumbUrl(img.id)} alt="" className={styles.lineageImg} />
          );
          return (
            <li key={img.id} className={styles.lineageItem} data-testid="lineage-item">
              {onSelect ? (
                <button
                  type="button"
                  className={cx(styles.lineageThumb, on && styles.lineageOn)}
                  aria-pressed={on}
                  aria-label={`${label}${now ? "（いま）" : ""}を結果の側に出す`}
                  onClick={() => onSelect(img.id)}
                >
                  {thumb}
                </button>
              ) : (
                <span className={cx(styles.lineageThumb, now && styles.lineageOn)}>{thumb}</span>
              )}
              <span className={cx(styles.lineageLabel, now && styles.lineageLabelNow)}>
                {label}
                {now ? " · いま" : ""}
              </span>
            </li>
          );
        })}
        <li className={styles.lineageItem}>
          <span className={cx(styles.lineageThumb, styles.lineageNext)} aria-hidden="true" />
          <span className={styles.lineageLabel}>これから</span>
        </li>
      </ol>
    </div>
  );
}
