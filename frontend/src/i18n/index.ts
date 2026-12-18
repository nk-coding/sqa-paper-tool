import { createI18n } from "vue-i18n";

import deAuth from "./locales/de/auth";
import deChat from "./locales/de/chat";
import deCollections from "./locales/de/collections";
import deLibrary from "./locales/de/library";
import dePdf from "./locales/de/pdf";
import deReports from "./locales/de/reports";
import deSettings from "./locales/de/settings";
import deShell from "./locales/de/shell";
import deEditor from "./locales/de/editor";
import deLatex from "./locales/de/latex";
import deAnnotations from "./locales/de/annotations";
import deTrackChanges from "./locales/de/trackChanges";
import deSources from "./locales/de/sources";
import deNotifications from "./locales/de/notifications";
import deMobile from "./locales/de/mobile";
import enAuth from "./locales/en/auth";
import enChat from "./locales/en/chat";
import enCollections from "./locales/en/collections";
import enLibrary from "./locales/en/library";
import enPdf from "./locales/en/pdf";
import enReports from "./locales/en/reports";
import enSettings from "./locales/en/settings";
import enShell from "./locales/en/shell";
import enEditor from "./locales/en/editor";
import enLatex from "./locales/en/latex";
import enAnnotations from "./locales/en/annotations";
import enTrackChanges from "./locales/en/trackChanges";
import enSources from "./locales/en/sources";
import enNotifications from "./locales/en/notifications";
import enMobile from "./locales/en/mobile";

export const SUPPORTED_LOCALES = ["de", "en"] as const;
export type AppLocale = (typeof SUPPORTED_LOCALES)[number];

export const DEFAULT_LOCALE: AppLocale = "de";

/**
 * The catalogue, one namespace per area. Each area owns `locales/{de,en}/<area>.ts`
 * and its default export becomes `<area>.*`. Both languages must have the same
 * keys (locales.test.ts).
 */
export const messages = {
    de: { shell: deShell, auth: deAuth, library: deLibrary, collections: deCollections, settings: deSettings, pdf: dePdf, chat: deChat, reports: deReports, editor: deEditor, latex: deLatex, annotations: deAnnotations, trackChanges: deTrackChanges, sources: deSources, notifications: deNotifications, mobile: deMobile },
    en: { shell: enShell, auth: enAuth, library: enLibrary, collections: enCollections, settings: enSettings, pdf: enPdf, chat: enChat, reports: enReports, editor: enEditor, latex: enLatex, annotations: enAnnotations, trackChanges: enTrackChanges, sources: enSources, notifications: enNotifications, mobile: enMobile },
};

export const NAMESPACES = Object.keys(messages.en) as (keyof typeof messages.en)[];

export const i18n = createI18n({
    legacy: false,
    locale: DEFAULT_LOCALE,
    fallbackLocale: "en",
    messages,
});
