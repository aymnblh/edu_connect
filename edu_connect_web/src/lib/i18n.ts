import { useCallback, useSyncExternalStore } from 'react';
import { academicsTranslations } from './locales/academics';
import { administrationTranslations } from './locales/administration';
import { campusTranslations } from './locales/campus';
import { commonTranslations } from './locales/common';
import { directorTranslations } from './locales/director';
import { directorReportsTranslations } from './locales/directorReports';
import { landingTranslations } from './locales/landing';
import { parentTranslations } from './locales/parent';
import { servicesTranslations } from './locales/services';
import type { Locale, TranslationMap, TranslationParams } from './locales/types';

export type { Locale } from './locales/types';

const localeStorageKey = 'educonnect_locale';
const supportedLocales: Locale[] = ['fr', 'ar', 'en'];

export const translations: TranslationMap = {
  ...commonTranslations,
  ...landingTranslations,
  ...directorTranslations,
  ...directorReportsTranslations,
  ...academicsTranslations,
  ...administrationTranslations,
  ...campusTranslations,
  ...parentTranslations,
  ...servicesTranslations,
};

function normalizeLocale(value: string | null | undefined): Locale {
  const normalized = value?.toLowerCase().split('-')[0];
  return supportedLocales.includes(normalized as Locale) ? (normalized as Locale) : 'fr';
}

function detectLocale(): Locale {
  if (typeof window === 'undefined') {
    return 'fr';
  }

  return normalizeLocale(
    localStorage.getItem(localeStorageKey) ||
      document.documentElement.lang ||
      navigator.language
  );
}

function applyDocumentLocale(locale: Locale) {
  if (typeof document === 'undefined') {
    return;
  }

  document.documentElement.lang = locale;
  document.documentElement.dir = locale === 'ar' ? 'rtl' : 'ltr';
}

let currentLocale: Locale = detectLocale();
if (typeof document !== 'undefined') {
  applyDocumentLocale(currentLocale);
}
const localeListeners = new Set<() => void>();
let windowStorageBound = false;

function subscribeLocale(listener: () => void) {
  localeListeners.add(listener);
  if (typeof window !== 'undefined' && !windowStorageBound) {
    windowStorageBound = true;
    window.addEventListener('storage', (event) => {
      if (event.key === localeStorageKey) {
        const next = normalizeLocale(event.newValue);
        if (next !== currentLocale) {
          currentLocale = next;
          applyDocumentLocale(next);
          localeListeners.forEach((cb) => cb());
        }
      }
    });
  }
  return () => {
    localeListeners.delete(listener);
  };
}

function getLocaleSnapshot(): Locale {
  return currentLocale;
}

function interpolate(value: string, params?: TranslationParams) {
  if (!params) {
    return value;
  }

  return Object.entries(params).reduce(
    (current, [key, replacement]) => current.replaceAll(`{${key}}`, String(replacement)),
    value
  );
}

export function t(key: string, params?: TranslationParams, locale: Locale = currentLocale): string {
  const entry = translations[key];
  if (!entry) {
    return key;
  }

  return interpolate(entry[locale] || entry.fr || key, params);
}

export function useLocale() {
  const locale = useSyncExternalStore(subscribeLocale, getLocaleSnapshot, () => 'fr' as Locale);

  const setLocale = useCallback((nextLocale: Locale) => {
    const normalizedLocale = normalizeLocale(nextLocale);
    if (typeof window !== 'undefined') {
      localStorage.setItem(localeStorageKey, normalizedLocale);
    }
    currentLocale = normalizedLocale;
    applyDocumentLocale(normalizedLocale);
    localeListeners.forEach((cb) => cb());
  }, []);

  const translate = useCallback(
    (key: string, params?: TranslationParams) => t(key, params, locale),
    [locale]
  );

  return {
    locale,
    dir: locale === 'ar' ? 'rtl' : 'ltr',
    setLocale,
    t: translate,
  };
}
