"use client";

// 動画（/。動画のモデル MiniMax-H3 で動かしているとき。#160）。
// - 入力: プロンプト・長さ（4〜15 秒）・向き・解像度・先頭のフレーム（任意）・シード。localStorage に残す
// - 送信は POST /api/jobs/video（multipart）。1 本に数分かかるので、経過と目安・取り消しを出す
// - 結果は動画（音声つき）をその場で再生し、保存できる。ライブラリにも残る
// - ?job=<id> でそのジョブの結果を出す（ジョブ画面・通知から来る）
// - 延長（#163）: 結果・ライブラリの「続きを作る」（?extend=<動画の id>）で、元の動画の続きを作る形にする。
//   送信は POST /api/jobs/video/extend。向き・解像度は元の動画に合わせ、結果は元の動画に続きをつないだ新しい動画
// - 音（#165）: 映像・環境音・BGM・台詞を別の欄で入れ、API が公式の構造化した形に組み立てて送る
//   （自由な文のままだと、モデルが文を読み上げて意味の通らない声が入った）。
//   「音声を作り直す」（?audio=<動画の id>）は、映像はそのままに音声だけを作り直す（POST /api/jobs/video/audio）

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { LibraryPicker } from "@/components/media/LibraryPicker";
import { RequestHistory } from "@/components/media/RequestHistory";
import { useTrackedJob } from "@/components/media/jobs";
import { Button, ButtonHint, cx, Notice, Progress, Segmented, Spinner, TextArea, TextInput } from "@/components/ui";
import { api } from "@/lib/api";
import { useNow } from "@/lib/clock";
import { describeError, errorMessage } from "@/lib/errors";
import { jobEvents } from "@/lib/events";
import { elapsedSeconds, fileUrl, formatAbout, formatClock, formatSeconds, thumbUrl } from "@/lib/jobs";
import { useModel } from "@/lib/model";
import type { ImageOut, Job, JobAccepted } from "@/lib/types";
import styles from "./generate.module.css";
import v from "./video.module.css";

export const VIDEO_ASPECTS = ["auto", "16:9", "9:16", "4:3", "3:4", "1:1", "21:9"] as const;
export type VideoAspect = (typeof VIDEO_ASPECTS)[number];
export const VIDEO_MIN_SECONDS = 4;
export const VIDEO_MAX_SECONDS = 15;
/** 延ばす長さ（API の EXTEND_MIN_SECONDS・EXTEND_MAX_SECONDS）と、つないだ全体の上限 */
export const EXTEND_MIN_SECONDS = 4;
export const EXTEND_MAX_SECONDS = 13;
export const EXTEND_MAX_TOTAL_SECONDS = 300;
/** 1 本の目安（RTX 4090 Laptop・480p・4.5 秒で約 260 秒。#158）。実測があればジョブの目安を使う */
const DEFAULT_VIDEO_SECONDS = 300;

export type VideoForm = {
  prompt: string;
  seconds: number;
  aspect: VideoAspect;
  resolution: "480p" | "768p";
  seed: string;
  firstFrame: { id: string; width: number; height: number } | null;
  /** 続きを作る元の動画（#163）。あれば延長の形になる */
  extendFrom: { id: string; duration: number | null; width: number; height: number } | null;
  /** 音声を作り直す元の動画（#165）。あれば音声の作り直しの形になる */
  audioFrom: { id: string; duration: number | null } | null;
  /** 環境音・効果音（空なら場面に合う音） */
  sound: string;
  /** BGM を付けるか・その内容 */
  musicOn: boolean;
  music: string;
  /** 台詞（1 行に 1 つ。空なら話さない）と話す人 */
  dialogue: string;
  speaker: string;
  currentJobId: string | null;
};

const STORE_KEY = "atelier.video.form";
const EMPTY: VideoForm = {
  prompt: "",
  seconds: 5,
  aspect: "auto",
  resolution: "480p",
  seed: "",
  firstFrame: null,
  extendFrom: null,
  audioFrom: null,
  sound: "",
  musicOn: false,
  music: "",
  dialogue: "",
  speaker: "",
  currentJobId: null,
};

function loadVideoForm(): VideoForm {
  try {
    const raw = localStorage.getItem(STORE_KEY);
    return raw ? { ...EMPTY, ...(JSON.parse(raw) as Partial<VideoForm>) } : EMPTY;
  } catch {
    return EMPTY;
  }
}

function saveVideoForm(form: VideoForm) {
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify(form));
  } catch {
    // 保存できなくても入力は使える
  }
}

/** 音の欄（環境音・BGM・台詞）。BGM は「あり」のときだけ送る（送らなければ N/A） */
function setSoundFields(fd: FormData, form: VideoForm) {
  if (form.sound.trim()) fd.set("sound", form.sound.trim());
  if (form.musicOn && form.music.trim()) fd.set("music", form.music.trim());
  if (form.dialogue.trim()) {
    fd.set("dialogue", form.dialogue.trim());
    if (form.speaker.trim()) fd.set("speaker", form.speaker.trim());
  }
}

/** 送る値（multipart）。向きが auto なら送らない（先頭のフレームがあればその縦横比、無ければ 16:9） */
export function buildVideoBody(form: VideoForm): FormData {
  const fd = new FormData();
  fd.set("prompt", form.prompt.trim());
  setSoundFields(fd, form);
  fd.set("seconds", String(form.seconds));
  fd.set("resolution", form.resolution);
  if (form.aspect !== "auto") fd.set("aspect", form.aspect);
  if (form.seed.trim()) fd.set("seed", form.seed.trim());
  if (form.firstFrame) fd.set("first_frame_id", form.firstFrame.id);
  return fd;
}

/** 延長の送る値（multipart。POST /api/jobs/video/extend）。長さは延ばす分 */
export function buildExtendBody(form: VideoForm): FormData {
  const fd = new FormData();
  fd.set("source_id", form.extendFrom?.id ?? "");
  fd.set("prompt", form.prompt.trim());
  setSoundFields(fd, form);
  fd.set("seconds", String(extendSeconds(form.seconds)));
  if (form.seed.trim()) fd.set("seed", form.seed.trim());
  return fd;
}

/** 音声の作り直しの送る値（POST /api/jobs/video/audio）。映像の説明は空なら送らない（元の動画のものを使う） */
export function buildAudioBody(form: VideoForm): FormData {
  const fd = new FormData();
  fd.set("source_id", form.audioFrom?.id ?? "");
  if (form.prompt.trim()) fd.set("prompt", form.prompt.trim());
  setSoundFields(fd, form);
  if (form.seed.trim()) fd.set("seed", form.seed.trim());
  return fd;
}

/** 音声を作り直せる長さ（1 回に作れる 345 フレーム） */
export const AUDIO_REDO_MAX_SECONDS = 345 / 24;

/** 延ばす長さを 4〜13 秒に収める（動画の長さの欄と共用するので、15 秒のままのこともある） */
export function extendSeconds(seconds: number): number {
  return Math.min(Math.max(Math.round(seconds), EXTEND_MIN_SECONDS), EXTEND_MAX_SECONDS);
}

/** 実際に足される長さ（秒）。新しい部分は 17 フレームの倍数（API の extend_frames と同じ。4 秒なら 4.25 秒） */
export function extendAddedSeconds(seconds: number): number {
  const k = Math.min(Math.max(Math.round((extendSeconds(seconds) * 24) / 17), 6), 19);
  return (17 * k) / 24;
}

export function validateVideoForm(form: VideoForm): { prompt?: string; seed?: string; seconds?: string } {
  const out: { prompt?: string; seed?: string; seconds?: string } = {};
  // 音声の作り直しは、映像の説明を省ける（元の動画のものを使う）
  if (!form.prompt.trim() && !form.audioFrom) out.prompt = "映像の説明を入れてください。";
  if (form.audioFrom && (form.audioFrom.duration ?? 0) > AUDIO_REDO_MAX_SECONDS + 0.01) {
    out.seconds = `音声を作り直せるのは ${AUDIO_REDO_MAX_SECONDS.toFixed(1)} 秒までの動画です。`;
  }
  if (form.seed.trim() && !/^\d+$/.test(form.seed.trim())) out.seed = "シードは 0 以上の整数です。";
  const total = (form.extendFrom?.duration ?? 0) + extendAddedSeconds(form.seconds);
  if (form.extendFrom && total > EXTEND_MAX_TOTAL_SECONDS) {
    out.seconds = `つないだ動画は ${EXTEND_MAX_TOTAL_SECONDS} 秒までです。`;
  }
  return out;
}

function subscribeNothing() {
  return () => {};
}

export function VideoScreen() {
  const mounted = useSyncExternalStore(subscribeNothing, () => true, () => false);
  if (!mounted) {
    return (
      <div className={styles.screen} aria-busy="true">
        <Spinner label="読み込み中" />
      </div>
    );
  }
  return <VideoFormView />;
}

function VideoFormView() {
  const router = useRouter();
  const search = useSearchParams();
  const promptId = useId();
  const soundId = useId();
  const musicId = useId();
  const musicLabel = useId();
  const dialogueId = useId();
  const speakerId = useId();
  const secondsId = useId();
  const seedId = useId();
  const aspectLabel = useId();
  const resLabel = useId();
  const promptRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [form, setForm] = useState<VideoForm>(() => {
    const saved = loadVideoForm();
    const jobParam = search.get("job");
    return jobParam ? { ...saved, currentJobId: jobParam } : saved;
  });
  const [errors, setErrors] = useState<{ prompt?: string; seed?: string; seconds?: string }>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [picking, setPicking] = useState(false);
  const patch = useCallback((p: Partial<VideoForm>) => setForm((f) => ({ ...f, ...p })), []);
  useEffect(() => saveVideoForm(form), [form]);

  const { status: server, caps } = useModel();
  const { job, startIn, queueEta } = useTrackedJob(form.currentJobId, () => patch({ currentJobId: null }));

  // ?job= を読んだら URL から外す
  const jobParam = search.get("job");
  useEffect(() => {
    if (jobParam) router.replace("/", { scroll: false });
  }, [jobParam, router]);

  // ?extend=<動画の id>（ライブラリの「続きを作る」）なら、その動画の続きを作る形にする
  const extendParam = search.get("extend");
  useEffect(() => {
    if (!extendParam) return;
    let alive = true;
    router.replace("/", { scroll: false });
    api<ImageOut>(`/api/images/${encodeURIComponent(extendParam)}`)
      .then((img) => {
        if (alive) startExtend(img);
      })
      .catch((e) => {
        if (alive) setNotice(describeError(e));
      });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- URL の値が変わったときだけ
  }, [extendParam, router]);

  // ?audio=<動画の id>（ライブラリの「音声を作り直す」）
  const audioParam = search.get("audio");
  useEffect(() => {
    if (!audioParam) return;
    let alive = true;
    router.replace("/", { scroll: false });
    api<ImageOut>(`/api/images/${encodeURIComponent(audioParam)}`)
      .then((img) => {
        if (alive) startAudio(img);
      })
      .catch((e) => {
        if (alive) setNotice(describeError(e));
      });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- URL の値が変わったときだけ
  }, [audioParam, router]);

  /** 動画の音声だけを作り直す形にする。映像の説明は空にし（元の動画のものを使う）、音の欄を入れてもらう */
  function startAudio(img: ImageOut) {
    if (img.kind !== "video") return;
    patch({
      audioFrom: { id: img.id, duration: img.duration ?? null },
      extendFrom: null,
      prompt: "",
      currentJobId: null,
    });
    setErrors({});
    setNotice(null);
  }

  /** できた動画（またはライブラリの動画）の続きを作る形にする。プロンプトは続きの内容に書き換えてもらう */
  function startExtend(img: ImageOut) {
    if (img.kind !== "video") return;
    patch({
      audioFrom: null,
      extendFrom: { id: img.id, duration: img.duration ?? null, width: img.width, height: img.height },
      seconds: extendSeconds(form.seconds),
      currentJobId: null,
    });
    setErrors({});
    setNotice(null);
    promptRef.current?.focus();
  }

  async function addFirstFrame(file: File) {
    setUploading(true);
    setNotice(null);
    try {
      const fd = new FormData();
      fd.append("images[]", file);
      const res = await api<{ images: ImageOut[] }>("/api/images/upload", { method: "POST", body: fd });
      const img = res.images[0];
      if (img) patch({ firstFrame: { id: img.id, width: img.width, height: img.height } });
    } catch (e) {
      setNotice(describeError(e));
    } finally {
      setUploading(false);
    }
  }

  async function submit() {
    if (submitting) return;
    const errs = validateVideoForm(form);
    setErrors(errs);
    if (errs.prompt) {
      promptRef.current?.focus();
      return;
    }
    if (errs.seed || errs.seconds) return;
    setSubmitting(true);
    setNotice(null);
    try {
      const res = form.audioFrom
        ? await api<JobAccepted>("/api/jobs/video/audio", { method: "POST", body: buildAudioBody(form) })
        : form.extendFrom
          ? await api<JobAccepted>("/api/jobs/video/extend", { method: "POST", body: buildExtendBody(form) })
          : await api<JobAccepted>("/api/jobs/video", { method: "POST", body: buildVideoBody(form) });
      const created: Job = { ...res.job, queue: res.job.queue ?? res.queue ?? null };
      jobEvents().upsertJob(created);
      patch({ currentJobId: created.id });
      void jobEvents().refresh().catch(() => {});
    } catch (e) {
      setNotice(describeError(e));
    } finally {
      setSubmitting(false);
    }
  }

  async function cancel() {
    if (!job) return;
    setCancelling(true);
    try {
      await api(`/api/jobs/${encodeURIComponent(job.id)}/cancel`, { method: "POST" });
      jobEvents().upsertJob({ ...job, cancel_requested: true });
      void jobEvents().refresh().catch(() => {});
    } catch (e) {
      setNotice(describeError(e));
    } finally {
      setCancelling(false);
    }
  }

  async function retry() {
    if (!job) return;
    setSubmitting(true);
    try {
      const res = await api<JobAccepted>(`/api/jobs/${encodeURIComponent(job.id)}/retry`, { method: "POST" });
      jobEvents().upsertJob(res.job);
      patch({ currentJobId: res.job.id });
    } catch (e) {
      setNotice(describeError(e));
    } finally {
      setSubmitting(false);
    }
  }

  /** 履歴から選んだリクエストの条件を欄に戻す */
  function openRequest(j: Job) {
    const p = j.params;
    const first = j.ref_image_ids?.[0];
    const source = p.extend ? j.source_image_id : null;
    const audioSource = p.audio_redo ? j.source_image_id : null;
    // 構造化より前のジョブは、送ったプロンプトを映像の欄に戻す
    const vp = (p.video_prompt ?? null) as Partial<Record<"visual" | "sound" | "music" | "dialogue" | "speaker", string>> | null;
    patch({
      prompt: String(vp ? (vp.visual ?? "") : (p.prompt ?? "")),
      sound: vp?.sound ?? "",
      musicOn: !!vp?.music,
      music: vp?.music ?? "",
      dialogue: vp?.dialogue ?? "",
      speaker: vp?.speaker ?? "",
      seconds: Number(p.seconds) || EMPTY.seconds,
      aspect: (VIDEO_ASPECTS as readonly string[]).includes(String(p.aspect)) ? (p.aspect as VideoAspect) : "auto",
      resolution: p.resolution === "768p" ? "768p" : "480p",
      seed: p.seed != null ? String(p.seed) : "",
      firstFrame: first && !source ? { id: first, width: 0, height: 0 } : null,
      extendFrom: source ? { id: source, duration: null, width: 0, height: 0 } : null,
      audioFrom: audioSource ? { id: audioSource, duration: null } : null,
      currentJobId: j.id,
    });
    setErrors({});
    setNotice(null);
  }

  function newRequest() {
    setForm({ ...EMPTY });
    setErrors({});
    setNotice(null);
    promptRef.current?.focus();
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      void submit();
    }
  }

  const aspectOptions = VIDEO_ASPECTS.map((a) => ({
    value: a,
    label: a === "auto" ? (form.firstFrame ? "画像に合わせる" : "16:9（自動）") : a,
  }));
  const startText =
    queueEta == null ? "" : queueEta > 0 ? `開始まで ${formatAbout(queueEta)}` : "すぐに始まります";
  const extending = form.extendFrom;
  const redoing = form.audioFrom;
  const addSeconds = extendSeconds(form.seconds);
  const sourceSeconds = extending?.duration ?? null;

  return (
    <div className={styles.screen} onKeyDown={onKeyDown}>
      <form
        className={styles.panel}
        aria-label="動画の条件"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <div className={styles.panelBody}>
          <RequestHistory
            kind="video"
            currentJobId={form.currentJobId}
            onSelect={openRequest}
            onNew={newRequest}
            onDeleted={(id) => {
              if (id === form.currentJobId) newRequest();
            }}
            disabled={submitting}
          />
          {redoing ? (
            <div>
              <div className={styles.labelRow}>
                <span>音声を作り直す動画</span>
              </div>
              <div className={v.firstFrame}>
                {/* eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る */}
                <img src={thumbUrl(redoing.id)} alt="音声を作り直す動画" className={v.firstFrameImg} />
                {redoing.duration ? <span className="muted mono">{redoing.duration.toFixed(1)} 秒</span> : null}
                <Button size="sm" variant="ghost" onClick={() => patch({ audioFrom: null })}>
                  やめる
                </Button>
              </div>
              {errors.seconds ? (
                <p className={styles.errorText}>{errors.seconds}</p>
              ) : (
                <p className={styles.hint}>
                  映像はそのままに、下の「環境音・効果音」「BGM」「台詞」から音声だけを作り直し、新しい動画として残します（元の動画も残ります）。
                  映像も一度作り直すので、細部がわずかに変わることがあります
                </p>
              )}
            </div>
          ) : null}
          {extending ? (
            <div>
              <div className={styles.labelRow}>
                <span>続きを作る動画</span>
              </div>
              <div className={v.firstFrame}>
                {/* eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る */}
                <img src={thumbUrl(extending.id)} alt="続きを作る動画" className={v.firstFrameImg} />
                {sourceSeconds ? <span className="muted mono">{sourceSeconds.toFixed(1)} 秒</span> : null}
                <Button size="sm" variant="ghost" onClick={() => patch({ extendFrom: null })}>
                  やめる
                </Button>
              </div>
              <p className={styles.hint}>
                この動画の続きを作り、後ろにつないだ新しい動画にします（元の動画はそのまま残ります）。向きと解像度は元の動画に合わせます
              </p>
            </div>
          ) : null}
          <div>
            <div className={styles.labelRow}>
              <label htmlFor={promptId}>
                {redoing ? "映像の説明（任意）" : extending ? "続きの映像" : "映像"}
              </label>
              <span className="muted mono">{[...form.prompt].length}</span>
            </div>
            <div className={cx(styles.promptBox, errors.prompt && styles.promptBoxInvalid)}>
              <TextArea
                ref={promptRef}
                id={promptId}
                rows={redoing ? 3 : 5}
                className={styles.prompt}
                value={form.prompt}
                invalid={!!errors.prompt}
                aria-describedby={errors.prompt ? `${promptId}-error` : `${promptId}-hint`}
                placeholder={
                  redoing
                    ? "空なら、元の動画を作ったときの説明を使います"
                    : extending
                      ? "続きで起きること（被写体・動き・カメラ）を書いてください"
                      : "作りたい映像（被写体・場所・動き・カメラ）を書いてください"
                }
                onChange={(e) => {
                  patch({ prompt: e.currentTarget.value });
                  if (errors.prompt) setErrors((er) => ({ ...er, prompt: undefined }));
                }}
              />
            </div>
            {errors.prompt ? (
              <p id={`${promptId}-error`} className={styles.errorText}>
                {errors.prompt}
              </p>
            ) : (
              <p id={`${promptId}-hint`} className={styles.hint}>
                {redoing
                  ? "音と映像の対応（例: カーブでエンジン音が高くなる）を合わせたいときに書きます"
                  : extending
                    ? "元の動画の映像の説明をそのまま続けて書くと、同じ場面が続きます。展開を変えたいときは、続きで起きることを書いてください"
                    : "日本語でかまいません。音は下の欄に分けて書きます（映像の欄に書くと、文を読み上げる声が入ることがあります）"}
              </p>
            )}
          </div>

          <div>
            <div className={styles.labelRow}>
              <label htmlFor={soundId}>環境音・効果音</label>
            </div>
            <TextArea
              id={soundId}
              rows={2}
              value={form.sound}
              placeholder="例: 高回転のバイクのエンジン音、風を切る音、濡れた路面を走るタイヤの音"
              onChange={(e) => patch({ sound: e.currentTarget.value })}
            />
            <p className={styles.hint}>空なら、場面に合う音になります</p>
          </div>

          <div>
            <div className={styles.labelRow}>
              <span id={musicLabel}>BGM</span>
            </div>
            <Segmented
              labelledBy={musicLabel}
              options={[
                { value: "off", label: "なし" },
                { value: "on", label: "あり" },
              ]}
              value={form.musicOn ? "on" : "off"}
              onChange={(m) => patch({ musicOn: m === "on" })}
            />
            {form.musicOn ? (
              <TextInput
                id={musicId}
                aria-label="BGM の内容"
                className={v.musicInput}
                value={form.music}
                placeholder="例: 速いテンポのシンセウェーブ"
                onChange={(e) => patch({ music: e.currentTarget.value })}
              />
            ) : null}
          </div>

          <details className={v.dialogue} open={!!form.dialogue || undefined}>
            <summary>台詞（任意）</summary>
            <div className={v.dialogueBody}>
              <label htmlFor={dialogueId}>台詞（1 行に 1 つ）</label>
              <TextArea
                id={dialogueId}
                rows={2}
                value={form.dialogue}
                placeholder="例: 行くぞ！"
                onChange={(e) => patch({ dialogue: e.currentTarget.value })}
              />
              <label htmlFor={speakerId}>話す人</label>
              <TextInput
                id={speakerId}
                value={form.speaker}
                placeholder="例: 低い声のライダー"
                onChange={(e) => patch({ speaker: e.currentTarget.value })}
              />
              <p className={styles.hint}>空なら、誰も話しません</p>
            </div>
          </details>

          {extending || redoing ? null : (
          <div>
            <div className={styles.labelRow}>
              <span>先頭のフレーム（任意）</span>
            </div>
            {form.firstFrame ? (
              <div className={v.firstFrame}>
                {/* eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る */}
                <img src={thumbUrl(form.firstFrame.id)} alt="先頭のフレーム" className={v.firstFrameImg} />
                <Button size="sm" variant="ghost" onClick={() => patch({ firstFrame: null })}>
                  外す
                </Button>
              </div>
            ) : (
              <div className={v.firstFrameActions}>
                <Button size="sm" disabled={uploading} onClick={() => fileRef.current?.click()}>
                  {uploading ? "アップロード中" : "画像を選ぶ"}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setPicking(true)}>
                  ライブラリから
                </Button>
                <input
                  ref={fileRef}
                  type="file"
                  accept="image/*"
                  hidden
                  onChange={(e) => {
                    const f = e.currentTarget.files?.[0];
                    e.currentTarget.value = "";
                    if (f) void addFirstFrame(f);
                  }}
                />
              </div>
            )}
            <p className={styles.hint}>画像から動き出す動画になります。動画の縦横比に合わせて中央を切り抜きます</p>
          </div>
          )}

          <div className={v.options}>
            {redoing ? null : (
            <div>
              <div className={styles.labelRow}>
                <label htmlFor={secondsId}>{extending ? "延ばす長さ" : "長さ"}</label>
                <span className="mono">{extending ? `+${addSeconds}` : form.seconds} 秒</span>
              </div>
              <input
                id={secondsId}
                type="range"
                min={extending ? EXTEND_MIN_SECONDS : VIDEO_MIN_SECONDS}
                max={extending ? EXTEND_MAX_SECONDS : VIDEO_MAX_SECONDS}
                step={1}
                value={extending ? addSeconds : form.seconds}
                className={v.range}
                aria-invalid={errors.seconds ? true : undefined}
                onChange={(e) => {
                  patch({ seconds: Number(e.currentTarget.value) });
                  if (errors.seconds) setErrors((er) => ({ ...er, seconds: undefined }));
                }}
              />
              {errors.seconds ? (
                <p className={styles.errorText}>{errors.seconds}</p>
              ) : (
                <p className={styles.hint}>
                  {extending
                    ? `4〜13 秒。つないだ全体は 300 秒まで${sourceSeconds ? `（${sourceSeconds.toFixed(1)} 秒 → 約 ${(sourceSeconds + extendAddedSeconds(addSeconds)).toFixed(0)} 秒）` : ""}。VRAM 16 GB の GPU では、480p で約 6 秒まで`
                    : "4〜15 秒。長いほど時間と VRAM を多く使います（VRAM 16 GB の GPU では、480p で約 7 秒まで）"}
                </p>
              )}
            </div>
            )}
            {extending || redoing ? null : (
            <>
            <div>
              <div className={styles.labelRow}>
                <span id={aspectLabel}>向き</span>
              </div>
              <Segmented
                labelledBy={aspectLabel}
                options={aspectOptions}
                value={form.aspect}
                onChange={(aspect) => patch({ aspect })}
                fit
                className={v.wrap}
              />
            </div>
            <div>
              <div className={styles.labelRow}>
                <span id={resLabel}>解像度</span>
              </div>
              <Segmented
                labelledBy={resLabel}
                options={[
                  { value: "480p", label: "480p" },
                  { value: "768p", label: "768p" },
                ]}
                value={form.resolution}
                onChange={(resolution) => patch({ resolution })}
              />
              <p className={styles.hint}>
                {form.resolution === "768p"
                  ? "VRAM の大きい GPU 向けです。16 GB の GPU では足りません"
                  : "VRAM 16 GB の GPU で動く大きさです（16:9 で 864×480。長さは約 7 秒まで）"}
              </p>
            </div>
            </>
            )}
            <div>
              <div className={styles.labelRow}>
                <label htmlFor={seedId}>シード</label>
              </div>
              <TextInput
                id={seedId}
                mono
                inputMode="numeric"
                placeholder="ランダム"
                value={form.seed}
                invalid={!!errors.seed}
                onChange={(e) => patch({ seed: e.currentTarget.value })}
              />
              {errors.seed ? <p className={styles.errorText}>{errors.seed}</p> : null}
            </div>
          </div>
        </div>

        <div className={styles.submitBar}>
          {notice ? (
            <Notice tone="err" className={styles.notice}>
              {notice}
            </Notice>
          ) : null}
          {server?.state === "stopped" ? (
            <p className={cx(styles.hint, styles.warnText)}>生成サーバーが止まっています。</p>
          ) : null}
          <div className={styles.estimate}>
            <span>
              {redoing
                ? "音声の作り直し"
                : extending
                  ? `続き +${addSeconds} 秒`
                  : `${form.seconds} 秒 · ${form.resolution}`}{" "}
              · {caps.name}
            </span>
            <span>{startText}</span>
          </div>
          <Button type="submit" variant="primary" size="lg" block disabled={submitting} aria-busy={submitting || undefined}>
            {submitting ? "送信中" : redoing ? "音声を作り直す" : extending ? "続きを作る" : "動画を作る"}
            <span className={styles.pcOnlyInline}>
              <ButtonHint>Ctrl ↵</ButtonHint>
            </span>
          </Button>
        </div>
      </form>

      <section aria-label="結果" className={styles.results}>
        {job ? (
          <VideoStatus job={job} startIn={startIn} cancelling={cancelling} onCancel={cancel} onRetry={retry} />
        ) : null}
        <div className={styles.stage}>
          {job?.status === "done" && job.images?.[0] ? (
            <VideoResult job={job} image={job.images[0]} onExtend={startExtend} onRedoAudio={startAudio} />
          ) : job ? (
            <div className={cx("img-placeholder", v.placeholder, job.status === "running" && "shimmer")}>
              <span className="muted mono">{job.status === "running" ? "作成中" : job.status === "queued" ? "待機" : "—"}</span>
            </div>
          ) : (
            <div className={styles.emptyStage}>
              <p className={styles.emptyTitle}>ここに動画が出ます</p>
              <p className="muted">
                {extending
                  ? "続きのプロンプトを入れて「続きを作る」を押してください。元の動画に続きをつないだ動画が、ライブラリにも新しく残ります。"
                  : "プロンプトを入れて「動画を作る」を押してください。1 本に数分かかります。できた動画はライブラリにも残ります。"}
              </p>
            </div>
          )}
        </div>
      </section>

      <LibraryPicker
        open={picking}
        onClose={() => setPicking(false)}
        title="先頭のフレームを選ぶ"
        onPick={(images) => {
          const img = images[0];
          if (img) patch({ firstFrame: { id: img.id, width: img.width, height: img.height } });
          setPicking(false);
        }}
      />
    </div>
  );
}

function VideoStatus({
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
  const running = job.status === "running";
  const now = useNow(running || job.status === "queued");
  const cancelRequested = job.cancel_requested || cancelling;
  if (job.status === "failed") {
    return (
      <div className={styles.statusBox}>
        <Notice tone="err" title="動画を作れませんでした" action={<Button size="sm" onClick={onRetry}>やり直す</Button>}>
          {job.error?.kind === "vram"
            ? "VRAM が足りませんでした。動画を短くするか、480p にしてください。VRAM 16 GB の GPU では、480p で約 7 秒までが目安です（768p は足りません）。"
            : errorMessage(job.error?.kind ?? "unknown")}
        </Notice>
      </div>
    );
  }
  if (job.status === "queued") {
    return (
      <div role="status" className={styles.status}>
        <div className={styles.statusLine}>
          <span className="cap">待ち</span>
          <span className={styles.statusMain}>{job.queue?.position ? `${job.queue.position} 番目` : "次に始まります"}</span>
          {startIn ? <span className="muted mono">開始まで {formatAbout(startIn)}</span> : null}
          <Button size="sm" className={styles.statusAction} onClick={onCancel} disabled={cancelling}>
            取り消し
          </Button>
        </div>
      </div>
    );
  }
  if (running) {
    const elapsed = now ? elapsedSeconds(job.started_at, now) : null;
    const eta = job.queue?.eta_seconds && elapsed != null ? job.queue.eta_seconds + elapsed : DEFAULT_VIDEO_SECONDS;
    const remaining = elapsed != null ? Math.max(0, eta - elapsed) : null;
    // 進み具合は vLLM から取れないので、経過と目安から伸ばす（9 割で止める）
    const value = elapsed != null && eta > 0 ? Math.min(elapsed / eta, 0.9) : 0;
    return (
      <div role="status" className={styles.status}>
        <div className={styles.statusLine}>
          <span className="cap">作成中</span>
          <span className={styles.statusMain} data-testid="job-progress">
            {job.params.audio_redo
              ? "音声の作り直し"
              : job.params.extend
                ? `${String(job.params.seconds ?? "")} 秒の続き`
                : `${String(job.params.seconds ?? "")} 秒の動画`}
          </span>
          <span className="muted mono">
            {elapsed != null ? `${formatClock(elapsed)} 経過 · ` : ""}残り {remaining != null ? `約 ${formatClock(remaining)}` : "—"}
          </span>
          <Button size="sm" className={styles.statusAction} onClick={onCancel} disabled={cancelRequested}>
            {cancelRequested ? "取り消し中" : "取り消し"}
          </Button>
        </div>
        <Progress value={value} label="動画を作っています" valueText={elapsed != null ? formatClock(elapsed) : "—"} />
        <p className={styles.statusNote}>取り消すと、作っている途中でも止めます。</p>
      </div>
    );
  }
  return (
    <div role="status" className={styles.status}>
      <div className={styles.statusLine}>
        <span className="cap">{job.status === "done" ? "完了" : "取り消し"}</span>
        {job.seconds != null ? <span className="muted mono">{formatSeconds(job.seconds)}</span> : null}
      </div>
    </div>
  );
}

function VideoResult({
  job,
  image,
  onExtend,
  onRedoAudio,
}: {
  job: Job;
  image: ImageOut;
  onExtend: (img: ImageOut) => void;
  onRedoAudio: (img: ImageOut) => void;
}) {
  const prompt = String(job.params.prompt ?? "");
  const lastFrame = job.result?.extend_method === "last_frame";
  return (
    <figure className={v.result} data-testid="result-video">
      {lastFrame ? (
        <Notice tone="warn" className={v.resultNotice}>
          生成サーバーに元の動画の続きの情報が無かったため（再起動のあとなど）、元の動画の最後のフレームから作ってつなぎました。つなぎ目で動きや音が途切れることがあります。
        </Notice>
      ) : null}
      <video
        src={fileUrl(image.id)}
        poster={thumbUrl(image.id)}
        controls
        playsInline
        preload="metadata"
        className={v.video}
        style={image.width && image.height ? { aspectRatio: `${image.width} / ${image.height}` } : undefined}
        aria-label={prompt || "作った動画"}
      />
      <figcaption className={cx("muted mono", styles.caption)}>
        {image.width}×{image.height}
        {image.duration ? ` · ${image.duration.toFixed(1)} 秒` : ""}
        {image.seed != null ? ` · seed ${image.seed}` : ""} ·{" "}
        <a href={`${fileUrl(image.id)}?download=1`}>保存</a> ·{" "}
        <a href={`${fileUrl(image.id)}?download=1&audio=0`}>音声なしで保存</a> · <Link href="/library">ライブラリ</Link>
      </figcaption>
      <div className={v.resultActions}>
        <Button size="sm" onClick={() => onExtend(image)}>
          続きを作る
        </Button>
        {(image.duration ?? 0) <= AUDIO_REDO_MAX_SECONDS + 0.01 ? (
          <Button size="sm" onClick={() => onRedoAudio(image)}>
            音声を作り直す
          </Button>
        ) : null}
      </div>
    </figure>
  );
}
