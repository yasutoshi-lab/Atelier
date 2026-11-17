// ナビゲーションのアイコン（mocks の SVG をそのまま移した。stroke は currentColor）。

import { LOGO_COLORS, LOGO_FULL, LOGO_SMALL, pixelRadius } from "./logo-shape";

type IconProps = { size?: number };

function Svg({ size = 18, children }: IconProps & { children: React.ReactNode }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

export function GenerateIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <path d="M12 3.5l1.9 5.1 5.1 1.9-5.1 1.9L12 17.5l-1.9-5.1L5 10.5l5.1-1.9z" />
    </Svg>
  );
}

export function EditIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <path d="M4 20h4L19 9l-4-4L4 16z" />
    </Svg>
  );
}

export function DescribeIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <path d="M5 7h14M5 12h14M5 17h9" />
    </Svg>
  );
}

export function JobsIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <circle cx="12" cy="12" r="8" />
      <path d="M12 8v4l3 2" />
    </Svg>
  );
}

export function LibraryIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <rect x="4" y="4" width="7" height="7" rx="1.5" />
      <rect x="13" y="4" width="7" height="7" rx="1.5" />
      <rect x="4" y="13" width="7" height="7" rx="1.5" />
      <rect x="13" y="13" width="7" height="7" rx="1.5" />
    </Svg>
  );
}

export function AdminIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z" />
    </Svg>
  );
}

export function SettingsIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <circle cx="12" cy="12" r="3" />
      <path d="M12 3v2.5M12 18.5V21M3 12h2.5M18.5 12H21M5.6 5.6l1.8 1.8M16.6 16.6l1.8 1.8M5.6 18.4l1.8-1.8M16.6 7.4l1.8-1.8" />
    </Svg>
  );
}

export function AccountIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <circle cx="12" cy="9" r="4" />
      <path d="M4 20c1.5-4 4.5-6 8-6s6.5 2 8 6" />
    </Svg>
  );
}

/**
 * Atelier-with-Qwen のマーク（アイコン列の上端・ログイン画面）。favicon と同じ形（logo-shape.ts）。
 * 40px 未満は細かいピクセルが潰れるので、要素を減らした形にする。
 */
export function LogoMark({ size = 28 }: { size?: number }) {
  const shape = size >= 40 ? LOGO_FULL : LOGO_SMALL;
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" role="img" aria-label="Atelier-with-Qwen">
      <rect width="100" height="100" rx="22" fill={LOGO_COLORS.tile} />
      {shape.pixels.map((p) => (
        <rect
          key={`${p.x}-${p.y}`}
          x={p.x}
          y={p.y}
          width={p.size}
          height={p.size}
          rx={pixelRadius(p.size)}
          fill={p.tone === "accent" ? "var(--accent)" : "var(--ink)"}
          fillOpacity={p.opacity}
        />
      ))}
      <path
        d={shape.stroke.d}
        fill="none"
        stroke="var(--accent)"
        strokeWidth={shape.stroke.width}
        strokeLinecap="round"
      />
    </svg>
  );
}

export function RefreshIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3" />
      <path d="M19.5 4.5v4h-4" />
    </Svg>
  );
}
