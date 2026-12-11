"use client";

import { NextIntlClientProvider } from "next-intl";
import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";

import arMessages from "../../locales/ar.json";
import enMessages from "../../locales/en.json";

export type Locale = "ar" | "en";

interface LocaleContextValue {
  locale: Locale;
  setLocale: (next: Locale) => void;
}

const LocaleContext = createContext<LocaleContextValue>({
  locale: "ar",
  setLocale: () => {},
});

const MESSAGES: Record<Locale, typeof arMessages> = {
  ar: arMessages,
  en: enMessages,
};

function readInitialLocale(): Locale {
  if (typeof document === "undefined") {
    return "ar";
  }
  const match = document.cookie.match(/(?:^|;\s*)swdias_lang=(ar|en)/);
  return match?.[1] === "en" ? "en" : "ar";
}

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>("ar");

  useEffect(() => {
    const initial = readInitialLocale();
    setLocaleState(initial);
    document.documentElement.lang = initial;
    document.documentElement.dir = initial === "ar" ? "rtl" : "ltr";
  }, []);

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
    if (typeof document !== "undefined") {
      document.cookie = `swdias_lang=${next}; path=/; max-age=31536000; samesite=lax`;
      document.documentElement.lang = next;
      document.documentElement.dir = next === "ar" ? "rtl" : "ltr";
    }
  }, []);

  return (
    <LocaleContext.Provider value={{ locale, setLocale }}>
      <NextIntlClientProvider
        locale={locale}
        messages={MESSAGES[locale]}
        timeZone="Africa/Cairo"
      >
        {children}
      </NextIntlClientProvider>
    </LocaleContext.Provider>
  );
}

export function useAppLocale(): LocaleContextValue {
  return useContext(LocaleContext);
}
