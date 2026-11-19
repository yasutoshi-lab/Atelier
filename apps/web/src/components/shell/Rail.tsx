"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { AccountMenu } from "@/components/header/AccountMenu";
import { cx } from "@/components/ui";
import { useMe } from "@/lib/me";
import styles from "./AppShell.module.css";
import { LogoMark } from "./icons";
import { JobsBadge } from "./JobNotifier";
import { isVideoModel, useModel } from "@/lib/model";
import { ADMIN_ITEM, availableItems, isActive, RAIL_ITEMS, SETTINGS_ITEM, type NavItem } from "./nav";

function RailLink({ item, pathname, className }: { item: NavItem; pathname: string; className?: string }) {
  const active = isActive(pathname, item.href);
  return (
    <Link
      href={item.href}
      className={cx(styles.railLink, className)}
      aria-current={active ? "page" : undefined}
    >
      <item.Icon size={18} />
      {item.label}
      {item.href === "/jobs" ? <JobsBadge /> : null}
    </Link>
  );
}

/** PC の左のアイコン列。管理者には「管理」を区切り線の下に足す。 */
export function Rail() {
  const pathname = usePathname();
  const { caps } = useModel();
  const { data: me } = useMe();
  return (
    <nav aria-label="メイン" className={styles.rail}>
      <Link href="/" className={styles.logo}>
        <LogoMark />
      </Link>
      {availableItems(RAIL_ITEMS, caps.text_generation, isVideoModel(caps)).map((item) => (
        <RailLink key={item.href} item={item} pathname={pathname} />
      ))}
      {me?.user.role === "admin" ? (
        <RailLink item={ADMIN_ITEM} pathname={pathname} className={styles.railAdmin} />
      ) : null}
      <RailLink item={SETTINGS_ITEM} pathname={pathname} className={styles.railBottom} />
      <AccountMenu />
    </nav>
  );
}
