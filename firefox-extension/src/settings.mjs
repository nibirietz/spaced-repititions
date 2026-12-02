/** Default extension settings and normalization helpers. */

export const DEFAULT_SETTINGS = Object.freeze({
  apiBaseUrl: "http://127.0.0.1:8000",
  defaultDeckId: "",
  sourceLang: "auto",
  targetLang: "ru",
  defaultTags: "firefox",
  includeContext: true,
});

export function normalizeBaseUrl(rawUrl) {
  const trimmed = String(rawUrl || "").trim();
  if (!trimmed) {
    return DEFAULT_SETTINGS.apiBaseUrl;
  }
  return trimmed.replace(/\/+$/, "");
}

export function mergeSettings(stored) {
  const safe = stored && typeof stored === "object" ? stored : {};
  return {
    apiBaseUrl: normalizeBaseUrl(safe.apiBaseUrl ?? DEFAULT_SETTINGS.apiBaseUrl),
    defaultDeckId: String(safe.defaultDeckId ?? DEFAULT_SETTINGS.defaultDeckId),
    sourceLang: String(safe.sourceLang || DEFAULT_SETTINGS.sourceLang).trim(),
    targetLang: String(safe.targetLang || DEFAULT_SETTINGS.targetLang).trim(),
    defaultTags: String(safe.defaultTags ?? DEFAULT_SETTINGS.defaultTags),
    includeContext:
      typeof safe.includeContext === "boolean"
        ? safe.includeContext
        : DEFAULT_SETTINGS.includeContext,
  };
}
