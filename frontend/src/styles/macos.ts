/**
 * macOS (Sonoma-era) design tokens — shared across pages opted into the
 * new look. Colors follow Apple's system palette; keep this the single
 * source of truth so pages stay visually consistent as more adopt it.
 */
import type { CSSProperties } from "react";

export const mac = {
  font: {
    system:
      '-apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "Helvetica Neue", Arial, sans-serif',
    mono: '"SF Mono", "Menlo", "Monaco", ui-monospace, monospace',
  },
  color: {
    label: "#1d1d1f",
    secondaryLabel: "#6e6e73",
    tertiaryLabel: "#9a9a9e",
    separator: "#d2d2d7",
    hairline: "rgba(60, 60, 67, 0.12)",

    windowBg: "#ffffff",
    sidebarBg: "rgba(246, 246, 248, 0.78)",
    deskBg: "#e4e4e9",

    accent: "#007aff",
    accentSoft: "rgba(0, 122, 255, 0.12)",
    green: "#34c759",
    greenSoft: "rgba(52, 199, 89, 0.14)",
    red: "#ff3b30",
    redSoft: "rgba(255, 59, 48, 0.12)",
    orange: "#ff9500",
    orangeSoft: "rgba(255, 149, 0, 0.14)",
    purple: "#af52de",
    purpleSoft: "rgba(175, 82, 222, 0.12)",

    trafficRed: "#ff5f57",
    trafficYellow: "#febc2e",
    trafficGreen: "#28c840",

    controlFill: "#f5f5f7",
    controlBorder: "#d1d1d6",
  },
  radius: {
    window: 14,
    card: 10,
    control: 7,
    pill: 999,
  },
  shadow: {
    window: "0 30px 60px -15px rgba(0,0,0,0.28), 0 0 0 1px rgba(0,0,0,0.04)",
    card: "0 1px 2px rgba(0,0,0,0.04)",
    popover: "0 12px 32px rgba(0,0,0,0.16), 0 0 0 1px rgba(0,0,0,0.04)",
  },
  blur: {
    WebkitBackdropFilter: "blur(20px) saturate(180%)",
    backdropFilter: "blur(20px) saturate(180%)",
  } as CSSProperties,
};

export type MacTokens = typeof mac;
