import en from '../locales/en.json'
import zhTW from '../locales/zh-TW.json'

export type I18nKey = keyof typeof en

/**
 * Returns bilingual text: "中文 (English)"
 * Used throughout the researcher SPA to show both languages simultaneously.
 */
export function bi(key: I18nKey): string {
  return `${zhTW[key]} (${en[key]})`
}

/**
 * Returns zh-TW only — for aria-labels, placeholders, title attributes
 * where the bilingual format would be too verbose.
 */
export function zh(key: I18nKey): string {
  return zhTW[key]
}

/**
 * Returns English only — for machine-readable values, API parameters, etc.
 */
export function enStr(key: I18nKey): string {
  return en[key]
}
