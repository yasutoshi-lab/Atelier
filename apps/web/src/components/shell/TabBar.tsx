"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import styles from "./AppShell.module.css";
import { JobsBadge } from "./JobNotifier";
import { isVideoModel, useModel } from "@/lib/model";
import { availableItems, isActive, TAB_ITEMS } from "./nav";

/** モバイルの下のタブバー（生成・編集・説明・ジョブ・ライブラリ・アカウント）。 */
export function TabBar() {
  const pathname = usePathname();
  const { caps } = useModel();
  return (
    <nav aria-label="メイン" className={styles.tabbar}>
      {availableItems(TAB_ITEMS, caps.text_generation, isVideoModel(caps)).map((item) => {
        const active = [item.href, ...item.match].some((href) => isActive(pathname, href));
        return (
          <Link
            key={item.href}
            href={item.href}
            className={styles.tab}
            aria-current={active ? "page" : undefined}
          >
            <item.Icon size={20} />
            {item.label}
            {item.href === "/jobs" ? <JobsBadge /> : null}
          </Link>
        );
      })}
    </nav>
  );
}
