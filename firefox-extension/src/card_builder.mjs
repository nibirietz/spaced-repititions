/** Pure helpers for extracting context sentences and formatting card Markdown. */

const MAX_NAME_LENGTH = 120;
const MAX_CONTEXT_LENGTH = 320;

export function parseTags(rawTags) {
  const seen = new Set();
  const normalized = [];
  for (const part of String(rawTags || "").split(",")) {
    const cleaned = part.trim();
    if (cleaned && !seen.has(cleaned)) {
      seen.add(cleaned);
      normalized.push(cleaned);
    }
  }
  return normalized;
}

export function extractContextSentence(blockText, selectedText) {
  const normalizedBlock = String(blockText || "")
    .replace(/\s+/g, " ")
    .trim();
  const needle = String(selectedText || "")
    .replace(/\s+/g, " ")
    .trim();

  if (!normalizedBlock || !needle) {
    return "";
  }

  const lowerBlock = normalizedBlock.toLowerCase();
  const matchIdx = lowerBlock.indexOf(needle.toLowerCase());
  if (matchIdx === -1) {
    return "";
  }

  let start = 0;
  for (let i = matchIdx - 1; i >= 0; i -= 1) {
    if (/[.!?\n]/.test(normalizedBlock[i])) {
      start = i + 1;
      break;
    }
  }

  let end = normalizedBlock.length;
  for (let i = matchIdx + needle.length; i < normalizedBlock.length; i += 1) {
    if (/[.!?\n]/.test(normalizedBlock[i])) {
      end = i + 1;
      break;
    }
  }

  const sentence = normalizedBlock.slice(start, end).trim();
  if (sentence.toLowerCase() === needle.toLowerCase()) {
    return "";
  }
  if (sentence.length <= MAX_CONTEXT_LENGTH) {
    return sentence;
  }
  return `${sentence.slice(0, MAX_CONTEXT_LENGTH - 1).trimEnd()}…`;
}

function escapeRegExp(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function highlightTermInContext(sentence, term) {
  const matcher = new RegExp(escapeRegExp(term), "i");
  return sentence.replace(matcher, (matched) => `**${matched}**`);
}

export function buildCardPayload({
  deckId,
  selectedText,
  translation,
  tagsInput = "",
  includeContext = false,
  contextSentence = "",
  sourceTitle = "",
  sourceUrl = "",
}) {
  const term = String(selectedText || "")
    .replace(/\s+/g, " ")
    .trim();
  const translated = String(translation || "").trim();

  if (!deckId) {
    throw new Error("Выберите колоду для сохранения карточки");
  }
  if (!term) {
    throw new Error("Исходный текст не может быть пустым");
  }
  if (!translated) {
    throw new Error("Перевод не может быть пустым");
  }

  const name =
    term.length <= MAX_NAME_LENGTH
      ? term
      : `${term.slice(0, MAX_NAME_LENGTH - 1).trimEnd()}…`;

  const frontParts = [term];
  const cleanedContext = String(contextSentence || "").trim();
  if (includeContext && cleanedContext) {
    frontParts.push(`> ${highlightTermInContext(cleanedContext, term)}`);
    if (sourceUrl) {
      const safeLabel = String(sourceTitle || sourceUrl)
        .replace(/[[\]]/g, "")
        .trim();
      frontParts.push(`*Источник: [${safeLabel}](${sourceUrl})*`);
    }
  }

  return {
    deck_id: deckId,
    name,
    front: frontParts.join("\n\n"),
    back: translated,
    tags: parseTags(tagsInput),
  };
}
