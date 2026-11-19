import { describe, expect, it } from "vitest";
import { availableItems, RAIL_ITEMS, TAB_ITEMS } from "@/components/shell/nav";
import {
  AUDIO_REDO_MAX_SECONDS,
  buildAudioBody,
  buildExtendBody,
  buildVideoBody,
  extendAddedSeconds,
  extendSeconds,
  validateVideoForm,
  type VideoForm,
} from "./VideoScreen";
import { jobTitle } from "@/lib/jobs";

const base: VideoForm = {
  prompt: " a cat walks on the beach ",
  seconds: 6,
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

describe("動画の画面（#160）", () => {
  it("向きが auto なら送らず、先頭のフレームは id で送る", () => {
    const fd = buildVideoBody({ ...base, firstFrame: { id: "img-1", width: 10, height: 10 } });
    expect(fd.get("prompt")).toBe("a cat walks on the beach");
    expect(fd.get("seconds")).toBe("6");
    expect(fd.get("resolution")).toBe("480p");
    expect(fd.has("aspect")).toBe(false);
    expect(fd.has("seed")).toBe(false);
    expect(fd.get("first_frame_id")).toBe("img-1");
  });

  it("向き・シードを指定すれば送る", () => {
    const fd = buildVideoBody({ ...base, aspect: "9:16", seed: "42" });
    expect(fd.get("aspect")).toBe("9:16");
    expect(fd.get("seed")).toBe("42");
    expect(fd.has("first_frame_id")).toBe(false);
  });

  it("プロンプトが空・シードが整数でなければ止める", () => {
    expect(validateVideoForm({ ...base, prompt: "  " }).prompt).toBeTruthy();
    expect(validateVideoForm({ ...base, seed: "1.5" }).seed).toBeTruthy();
    expect(validateVideoForm(base)).toEqual({});
  });

  it("動画のモデルでは編集・説明の画面を出さない", () => {
    const rail = availableItems(RAIL_ITEMS, false, true).map((i) => i.href);
    expect(rail).toEqual(["/", "/jobs", "/library"]);
    const tabs = availableItems(TAB_ITEMS, false, true).map((i) => i.href);
    expect(tabs).not.toContain("/edit");
    // 画像のモデルはそのまま
    expect(availableItems(RAIL_ITEMS, true).map((i) => i.href)).toContain("/edit");
  });
});

describe("動画の延長（#163）", () => {
  const ext: VideoForm = { ...base, extendFrom: { id: "vid-1", duration: 9.5, width: 864, height: 480 } };

  it("元の動画・延ばす長さ・プロンプト・シードを送り、向き・解像度・先頭のフレームは送らない", () => {
    const fd = buildExtendBody({ ...ext, seed: "7", aspect: "9:16", firstFrame: { id: "img-1", width: 1, height: 1 } });
    expect(fd.get("source_id")).toBe("vid-1");
    expect(fd.get("prompt")).toBe("a cat walks on the beach");
    expect(fd.get("seconds")).toBe("6");
    expect(fd.get("seed")).toBe("7");
    for (const k of ["aspect", "resolution", "first_frame_id"]) expect(fd.has(k)).toBe(false);
  });

  it("延ばす長さは 4〜13 秒に収める（動画の長さの欄と共用）", () => {
    expect(extendSeconds(15)).toBe(13);
    expect(extendSeconds(2)).toBe(4);
    expect(buildExtendBody({ ...ext, seconds: 15 }).get("seconds")).toBe("13");
  });

  it("足される長さは 17 フレームの倍数（API の extend_frames と同じ）", () => {
    expect(extendAddedSeconds(4)).toBeCloseTo(102 / 24);
    expect(extendAddedSeconds(5)).toBeCloseTo(119 / 24);
    expect(extendAddedSeconds(13)).toBeCloseTo(306 / 24);
  });

  it("つないだ全体が 300 秒を超えるなら止める", () => {
    // 295 + 5.67（6 秒）> 300、295 + 4.96（5 秒）≦ 300（API の判定と同じ）
    const long: VideoForm = { ...ext, extendFrom: { ...ext.extendFrom!, duration: 295 }, seconds: 6 };
    expect(validateVideoForm(long).seconds).toBeTruthy();
    expect(validateVideoForm({ ...long, seconds: 5 })).toEqual({});
    // 延長でなければ長さは見ない
    expect(validateVideoForm({ ...long, extendFrom: null })).toEqual({});
  });

  it("ジョブの名前は「動画の延長 · +5 秒」", () => {
    expect(jobTitle({ kind: "video", params: { seconds: 5, extend: true }, progress: { done: 0, total: 1 } })).toBe("動画の延長 · +5 秒");
    expect(jobTitle({ kind: "video", params: { seconds: 5 }, progress: { done: 0, total: 1 } })).toBe("動画 · 5 秒");
  });
});


describe("動画の音（#165）", () => {
  it("環境音・台詞を送り、BGM は「あり」のときだけ送る", () => {
    const form: VideoForm = { ...base, sound: " エンジン音 ", music: "シンセ", dialogue: "行くぞ", speaker: "ライダー" };
    let fd = buildVideoBody(form);
    expect(fd.get("sound")).toBe("エンジン音");
    expect(fd.has("music")).toBe(false);
    expect(fd.get("dialogue")).toBe("行くぞ");
    expect(fd.get("speaker")).toBe("ライダー");
    fd = buildVideoBody({ ...form, musicOn: true });
    expect(fd.get("music")).toBe("シンセ");
    // 台詞が無ければ話す人も送らない
    fd = buildExtendBody({ ...form, dialogue: " ", extendFrom: { id: "v", duration: 5, width: 1, height: 1 } });
    expect(fd.has("dialogue") || fd.has("speaker")).toBe(false);
    expect(fd.get("sound")).toBe("エンジン音");
  });

  it("音声の作り直しは元の動画と音の欄を送り、映像の説明は省ける", () => {
    const form: VideoForm = { ...base, prompt: " ", sound: "エンジン音", seed: "3", audioFrom: { id: "vid-9", duration: 7 } };
    const fd = buildAudioBody(form);
    expect(fd.get("source_id")).toBe("vid-9");
    expect(fd.has("prompt")).toBe(false);
    expect(fd.get("sound")).toBe("エンジン音");
    expect(fd.get("seed")).toBe("3");
    expect(validateVideoForm(form)).toEqual({});
    // 作り直しでなければ映像の説明は要る
    expect(validateVideoForm({ ...form, audioFrom: null }).prompt).toBeTruthy();
    // 1 回に作れる長さ（14.4 秒）を超える動画は作り直せない
    expect(validateVideoForm({ ...form, audioFrom: { id: "v", duration: AUDIO_REDO_MAX_SECONDS + 1 } }).seconds).toBeTruthy();
  });

  it("ジョブの名前は「動画の音声の作り直し」", () => {
    expect(jobTitle({ kind: "video", params: { audio_redo: true, seconds: 7 }, progress: { done: 0, total: 1 } })).toBe(
      "動画の音声の作り直し",
    );
  });
});
