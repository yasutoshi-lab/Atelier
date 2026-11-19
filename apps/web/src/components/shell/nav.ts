// 画面の一覧（ui-requirements 3.1・3.2 節）。アイコン列・タブバー・ヘッダーの画面名がここを見る。
// 画面を足すときはここに 1 行足す。

import {
  AccountIcon,
  AdminIcon,
  DescribeIcon,
  EditIcon,
  GenerateIcon,
  JobsIcon,
  LibraryIcon,
  SettingsIcon,
} from "./icons";

export type NavItem = {
  href: string;
  label: string;
  Icon: (p: { size?: number }) => React.ReactElement;
  /** 文章を作れるモデル（説明文）のときだけ出す（MiniMax-H3-Image では出さない。#92） */
  textGeneration?: boolean;
  /** 画像のモデルのときだけ出す（動画のモデル MiniMax-H3 では出さない。#160） */
  imageOnly?: boolean;
};

/** PC のアイコン列（上から） */
export const RAIL_ITEMS: NavItem[] = [
  { href: "/", label: "生成", Icon: GenerateIcon },
  { href: "/edit", label: "編集", Icon: EditIcon, imageOnly: true },
  { href: "/describe", label: "説明", Icon: DescribeIcon, textGeneration: true },
  { href: "/jobs", label: "ジョブ", Icon: JobsIcon },
  { href: "/library", label: "ライブラリ", Icon: LibraryIcon },
];

/** 管理者だけ（区切り線の下） */
export const ADMIN_ITEM: NavItem = { href: "/admin", label: "管理", Icon: AdminIcon };

/** アイコン列の下端 */
export const SETTINGS_ITEM: NavItem = { href: "/settings", label: "設定", Icon: SettingsIcon };

/**
 * モバイルのタブバー。`match` のパスにいるときもそのタブを強調する
 * （設定・管理はアカウントから入る。mocks/mobile/05・06・07）。
 */
export const TAB_ITEMS: Array<NavItem & { match: string[] }> = [
  { href: "/", label: "生成", Icon: GenerateIcon, match: [] },
  { href: "/edit", label: "編集", Icon: EditIcon, match: [], imageOnly: true },
  { href: "/describe", label: "説明", Icon: DescribeIcon, match: [], textGeneration: true },
  { href: "/jobs", label: "ジョブ", Icon: JobsIcon, match: [] },
  { href: "/library", label: "ライブラリ", Icon: LibraryIcon, match: [] },
  { href: "/account", label: "アカウント", Icon: AccountIcon, match: ["/settings", "/admin"] },
];

/** 動いているモデルで使える画面だけにする（video は動画のモデルで動いているとき） */
export function availableItems<T extends NavItem>(items: readonly T[], textGeneration: boolean, video = false): T[] {
  return items.filter((i) => (textGeneration || !i.textGeneration) && (!video || !i.imageOnly));
}

/** `href` の画面にいるか。`/` は完全一致、ほかは配下も含む。 */
export function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

const TITLES: Array<[string, string]> = [
  ["/edit", "編集"],
  ["/describe", "画像の説明"],
  ["/jobs", "ジョブ"],
  ["/library", "ライブラリ"],
  ["/account", "アカウント"],
  ["/settings", "設定"],
  ["/admin", "管理"],
  ["/", "生成"],
];

/** ヘッダーに出す画面名。 */
export function titleFor(pathname: string): string {
  return TITLES.find(([href]) => isActive(pathname, href))?.[1] ?? "";
}
