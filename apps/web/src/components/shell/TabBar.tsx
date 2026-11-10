"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import styles from "./AppShell.module.css";
import { isActive, TAB_ITEMS } from "./nav";

/** モバイルの下のタブバー（生成・ジョブ・ライブラリ・アカウント）。 */
export function TabBar() {
  const pathname = usePathname();
  return (
    <nav aria-label="メイン" className={styles.tabbar}>
      {TAB_ITEMS.map((item) => {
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
          </Link>
        );
      })}
    </nav>
  );
}
