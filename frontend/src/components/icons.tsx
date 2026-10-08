/** Minimal inline line-icon set — avoids an icon-library dependency. */
import type { CSSProperties } from "react";

type IconProps = { size?: number; style?: CSSProperties };

function Svg({ size = 18, style, children }: IconProps & { children: React.ReactNode }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.7}
      strokeLinecap="round"
      strokeLinejoin="round"
      style={style}
    >
      {children}
    </svg>
  );
}

export function IconHome(p: IconProps) {
  return (
    <Svg {...p}>
      <path d="M3 11.5 12 4l9 7.5" />
      <path d="M5.5 10v9a1 1 0 0 0 1 1H9.5v-6h5v6h3a1 1 0 0 0 1-1v-9" />
    </Svg>
  );
}

export function IconFolder(p: IconProps) {
  return (
    <Svg {...p}>
      <path d="M3.5 7.5a1 1 0 0 1 1-1h4.2l1.4 1.8h9a1 1 0 0 1 1 1v8.2a1 1 0 0 1-1 1h-14.6a1 1 0 0 1-1-1z" />
    </Svg>
  );
}

export function IconUsers(p: IconProps) {
  return (
    <Svg {...p}>
      <circle cx="9" cy="8" r="3" />
      <path d="M3 19c0-3 2.7-5 6-5s6 2 6 5" />
      <path d="M16 4.3a3 3 0 0 1 0 5.8" />
      <path d="M15.5 14.3c2.6.4 4.5 2.1 4.5 4.7" />
    </Svg>
  );
}

export function IconBook(p: IconProps) {
  return (
    <Svg {...p}>
      <path d="M4 5.5A1.5 1.5 0 0 1 5.5 4H12v16H5.5A1.5 1.5 0 0 1 4 18.5z" />
      <path d="M20 5.5A1.5 1.5 0 0 0 18.5 4H12v16h6.5a1.5 1.5 0 0 0 1.5-1.5z" />
    </Svg>
  );
}

export function IconDoc(p: IconProps) {
  return (
    <Svg {...p}>
      <path d="M7 3.5h7l3.5 3.5v13a1 1 0 0 1-1 1h-9.5a1 1 0 0 1-1-1v-15.5a1 1 0 0 1 1-1z" />
      <path d="M14 3.5V7h3.5" />
      <path d="M8.8 12h6.4M8.8 15h6.4" />
    </Svg>
  );
}

export function IconGear(p: IconProps) {
  return (
    <Svg {...p}>
      <circle cx="12" cy="12" r="3.2" />
      <path d="M12 3.5v2.3M12 18.2v2.3M4.7 6.4l1.8 1.5M17.5 16.1l1.8 1.5M3.5 12h2.3M18.2 12h2.3M4.7 17.6l1.8-1.5M17.5 7.9l1.8-1.5" />
    </Svg>
  );
}

export function IconChevronLeft(p: IconProps) {
  return (
    <Svg {...p}>
      <path d="M15 5 8 12l7 7" />
    </Svg>
  );
}
