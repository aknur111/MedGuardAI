// Russian and English interface (FR-46, NFR-15). Russian is the default and the
// source text: every label is written in Russian in the code and looked up in the
// English dictionary (en.ts) when English is chosen. A missing entry shows the
// Russian text, and a unit test makes sure that every label has an entry.
//
// The choice is kept in localStorage and changes the page in place, so switching
// the language keeps what the user has typed. Names, notes and other clinical
// content stay in the language they were written in.

import { useSyncExternalStore } from "react";
import { EN } from "./en";

export type Lang = "ru" | "en";

const KEY = "medguard.lang";
const listeners = new Set<() => void>();
let current: Lang | null = null;

function read(): Lang {
  if (current) return current;
  try {
    current = window.localStorage.getItem(KEY) === "en" ? "en" : "ru";
  } catch {
    current = "ru";
  }
  return current;
}

export function currentLang(): Lang {
  return typeof window === "undefined" ? "ru" : read();
}

export function setLang(lang: Lang): void {
  current = lang;
  try {
    window.localStorage.setItem(KEY, lang);
  } catch {
    // Private mode or storage off: the choice lasts for this page only.
  }
  document.documentElement.lang = lang;
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useLang(): Lang {
  return useSyncExternalStore(subscribe, currentLang, () => "ru");
}

// "Найдено: {0} из {1}" with the values in order.
function fill(text: string, args: (string | number)[]): string {
  return args.length ? text.replace(/\{(\d+)\}/g, (all, index) => String(args[Number(index)] ?? all)) : text;
}

export function translate(lang: Lang, text: string, ...args: (string | number)[]): string {
  return fill(lang === "en" ? (EN[text] ?? text) : text, args);
}

// For code outside components (helpers called while a component renders).
export function tr(text: string, ...args: (string | number)[]): string {
  return translate(currentLang(), text, ...args);
}

// In a component: the label in the chosen language; the component re-renders on a switch.
export function useT() {
  const lang = useLang();
  return (text: string, ...args: (string | number)[]) => translate(lang, text, ...args);
}

// The locale for dates and numbers.
export function locale(lang: Lang = currentLang()): string {
  return lang === "en" ? "en-GB" : "ru-RU";
}

// The word for a count: Russian has three forms (1 день, 2 дня, 5 дней), English two.
export function plural(n: number, ru: [string, string, string], en: [string, string], lang: Lang = currentLang()): string {
  if (lang === "en") return n === 1 ? en[0] : en[1];
  const last = n % 10;
  const lastTwo = n % 100;
  if (lastTwo >= 11 && lastTwo <= 14) return ru[2];
  if (last === 1) return ru[0];
  if (last >= 2 && last <= 4) return ru[1];
  return ru[2];
}

// A table of labels (a map, a list of options, the navigation) whose Russian texts are
// translated when they are read, so the places that show them need no change.
const wrapped = new WeakMap<object, object>();
export function labels<T extends object>(value: T): T {
  const known = wrapped.get(value);
  if (known) return known as T;
  const proxy = new Proxy(value, {
    get(target, key, receiver) {
      const item = Reflect.get(target, key, receiver);
      if (typeof item === "string") return /[А-Яа-яЁё]/.test(item) ? tr(item) : item;
      if (item && typeof item === "object") return labels(item);
      return item;
    },
  });
  wrapped.set(value, proxy);
  return proxy;
}
