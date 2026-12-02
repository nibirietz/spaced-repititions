/**
 * Free keyless translation providers:
 * 1) Google Translate unofficial endpoint (with alternatives)
 * 2) MyMemory API fallback
 */

const GOOGLE_ENDPOINT = "https://translate.googleapis.com/translate_a/single";
const MYMEMORY_ENDPOINT = "https://api.mymemory.translated.net/get";

export function parseGoogleTranslatePayload(payload, fallbackSourceLang) {
  if (!Array.isArray(payload) || !Array.isArray(payload[0])) {
    throw new Error("Unexpected Google Translate response format");
  }

  const primary = payload[0]
    .map((segment) => (Array.isArray(segment) ? segment[0] : ""))
    .filter(Boolean)
    .join("")
    .trim();

  if (!primary) {
    throw new Error("Google Translate returned an empty translation");
  }

  const detectedSourceLang =
    typeof payload[2] === "string" && payload[2] ? payload[2] : fallbackSourceLang;

  const alternatives = new Set();
  const dictEntries = Array.isArray(payload[1]) ? payload[1] : [];
  for (const entry of dictEntries) {
    const terms = Array.isArray(entry?.[1]) ? entry[1] : [];
    for (const term of terms) {
      if (typeof term === "string") {
        const cleaned = term.trim();
        if (cleaned && cleaned.toLowerCase() !== primary.toLowerCase()) {
          alternatives.add(cleaned);
        }
      }
      if (alternatives.size >= 6) {
        break;
      }
    }
    if (alternatives.size >= 6) {
      break;
    }
  }

  return {
    translation: primary,
    alternatives: Array.from(alternatives),
    detectedSourceLang,
    provider: "Google",
  };
}

export function parseMyMemoryPayload(payload, fallbackSourceLang) {
  const primary = String(payload?.responseData?.translatedText || "").trim();
  if (!primary) {
    throw new Error("MyMemory returned an empty translation");
  }

  const alternatives = new Set();
  const matches = Array.isArray(payload?.matches) ? payload.matches : [];
  for (const match of matches) {
    const candidate = String(match?.translation || "").trim();
    if (candidate && candidate.toLowerCase() !== primary.toLowerCase()) {
      alternatives.add(candidate);
    }
    if (alternatives.size >= 5) {
      break;
    }
  }

  return {
    translation: primary,
    alternatives: Array.from(alternatives),
    detectedSourceLang: fallbackSourceLang,
    provider: "MyMemory",
  };
}

export async function translateWithGoogle(
  text,
  { sourceLang = "auto", targetLang = "ru", fetchImpl = fetch } = {},
) {
  const params = new URLSearchParams({
    client: "gtx",
    sl: sourceLang,
    tl: targetLang,
    q: text,
  });
  params.append("dt", "t");
  params.append("dt", "bd");

  const response = await fetchImpl(`${GOOGLE_ENDPOINT}?${params.toString()}`);
  if (!response.ok) {
    throw new Error(`Google Translate HTTP ${response.status}`);
  }
  const payload = await response.json();
  return parseGoogleTranslatePayload(payload, sourceLang);
}

export async function translateWithMyMemory(
  text,
  { sourceLang = "auto", targetLang = "ru", fetchImpl = fetch } = {},
) {
  const effectiveSource = sourceLang === "auto" ? "en" : sourceLang;
  const params = new URLSearchParams({
    q: text,
    langpair: `${effectiveSource}|${targetLang}`,
  });

  const response = await fetchImpl(`${MYMEMORY_ENDPOINT}?${params.toString()}`);
  if (!response.ok) {
    throw new Error(`MyMemory HTTP ${response.status}`);
  }
  const payload = await response.json();
  return parseMyMemoryPayload(payload, effectiveSource);
}

export async function translateText(
  rawText,
  { sourceLang = "auto", targetLang = "ru", fetchImpl = fetch } = {},
) {
  const cleaned = String(rawText || "")
    .trim()
    .replace(/\s+/g, " ");
  if (!cleaned) {
    throw new Error("Не выделен текст для перевода");
  }

  try {
    return await translateWithGoogle(cleaned, {
      sourceLang,
      targetLang,
      fetchImpl,
    });
  } catch (_googleError) {
    return await translateWithMyMemory(cleaned, {
      sourceLang,
      targetLang,
      fetchImpl,
    });
  }
}
