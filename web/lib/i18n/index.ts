import { en } from "./en";
import { zh } from "./zh";
export { en, zh };
export const preference = "atlas_locale";
export type Locale = "en" | "zh-CN";
export type Key = keyof typeof en;
type Values = Record<string, string | number>;
export type Translate = (key: Key, values?: Values) => string;

export function resolveLocale(value?: string): Locale {
  return value === "zh-CN" ? value : "en";
}

function createFormatters(locale: Locale) {
  const region = locale === "en" ? "en-AU" : locale;
  const number = new Intl.NumberFormat(region);
  const dateTime = new Intl.DateTimeFormat(region, {
    dateStyle: "medium",
    timeStyle: "short",
  });
  const plural = new Intl.PluralRules(region);
  return {
    number: number.format,
    dateTime: dateTime.format,
    plural: (n: number) => plural.select(n),
  };
}

const formats = {
  en: createFormatters("en"),
  "zh-CN": createFormatters("zh-CN"),
};
export function formatters(locale: Locale) {
  return formats[locale];
}
export function translate(
  locale: Locale,
  key: Key,
  values: Values = {},
  catalog: Partial<typeof en> = locale === "zh-CN" ? zh : en,
) {
  const message = catalog[key] || en[key];
  return message.replace(/\{(\w+)\}/g, (token, k: string) => {
    const value = values[k];
    if (typeof value === "number") return formatters(locale).number(value);
    return value ?? token;
  });
}
