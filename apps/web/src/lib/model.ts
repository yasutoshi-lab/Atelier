// 動いているモデル種別とできること（#92。GET /api/server/status の capabilities）。
// サーバーの状態が読めるまでは Qwen-Image-2.1 とみなす（server.json の無いコンテナ起動も同じ）。

import useSWR from "swr";
import type { ModelCapabilities, ServerStatus } from "./types";

export const SERVER_STATUS_KEY = "/api/server/status";

/** Qwen-Image-2.1（既定）。API の app/service/server.py の MODEL_TYPE_CAPS["qwen"] と同じ */
export const QWEN_CAPABILITIES: ModelCapabilities = {
  model_type: "qwen",
  name: "Qwen-Image-2.1",
  served_model: "Qwen/Qwen-Image-2.1",
  text_generation: true,
  negative_prompt: true,
  adjustable_sampling: true,
  ref_style: "ordinal",
  license_name: "Qwen Research License",
  license_url: "https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo/blob/main/LICENSE",
  output: "image",
};

/** 動画のモデル（MiniMax-H3。#160）で動いているか */
export function isVideoModel(caps: ModelCapabilities): boolean {
  return caps.output === "video";
}

export function capabilitiesOf(status: ServerStatus | null | undefined): ModelCapabilities {
  return status?.capabilities ?? QWEN_CAPABILITIES;
}

/** 動いているモデルのできること（5 秒ごとに読み直す。ヘッダーと同じキーなので取得は 1 回にまとまる） */
export function useModel(): { status: ServerStatus | undefined; caps: ModelCapabilities } {
  const { data } = useSWR<ServerStatus>(SERVER_STATUS_KEY, { refreshInterval: 5000 });
  return { status: data, caps: capabilitiesOf(data) };
}

const ORDINALS = ["the first image", "the second image", "the third image", "the fourth image"];

/** プロンプトで i 番目（0 から）の参考画像を指す書き方。Qwen は the first image、MiniMax-H3-Image は <Picture 1> */
export function refName(index: number, style: ModelCapabilities["ref_style"]): string {
  if (style === "picture") return `<Picture ${index + 1}>`;
  return ORDINALS[index] ?? `image ${index + 1}`;
}
