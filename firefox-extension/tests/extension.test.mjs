import assert from "node:assert/strict";
import test from "node:test";

import {
  buildCardPayload,
  extractContextSentence,
  parseTags,
} from "../src/card_builder.mjs";
import { mergeSettings, normalizeBaseUrl } from "../src/settings.mjs";
import {
  parseGoogleTranslatePayload,
  parseMyMemoryPayload,
  translateText,
} from "../src/translator.mjs";

test("parseGoogleTranslatePayload extracts translation, language, and alternatives", () => {
  const sample = [
    [["эфемерный", "ephemeral", null, null, 10]],
    [["adjective", ["мимолетный", "кратковременный", "эфемерный"]]],
    "en",
  ];

  const parsed = parseGoogleTranslatePayload(sample, "auto");
  assert.equal(parsed.translation, "эфемерный");
  assert.equal(parsed.detectedSourceLang, "en");
  assert.equal(parsed.provider, "Google");
  assert.deepEqual(parsed.alternatives, ["мимолетный", "кратковременный"]);
});

test("parseMyMemoryPayload extracts primary and unique alternatives", () => {
  const sample = {
    responseData: { translatedText: "устойчивость" },
    matches: [
      { translation: "устойчивость" },
      { translation: "жизнестойкость" },
      { translation: "упругость" },
    ],
  };

  const parsed = parseMyMemoryPayload(sample, "en");
  assert.equal(parsed.translation, "устойчивость");
  assert.equal(parsed.provider, "MyMemory");
  assert.deepEqual(parsed.alternatives, ["жизнестойкость", "упругость"]);
});

test("translateText falls back to MyMemory when Google fails", async () => {
  const calls = [];
  const fakeFetch = async (url) => {
    calls.push(url);
    if (url.includes("translate.googleapis.com")) {
      return { ok: false, status: 429 };
    }
    return {
      ok: true,
      status: 200,
      json: async () => ({
        responseData: { translatedText: "привет" },
        matches: [{ translation: "здравствуйте" }],
      }),
    };
  };

  const result = await translateText("  hello  ", {
    sourceLang: "auto",
    targetLang: "ru",
    fetchImpl: fakeFetch,
  });

  assert.equal(calls.length, 2);
  assert.equal(result.translation, "привет");
  assert.equal(result.provider, "MyMemory");
  assert.deepEqual(result.alternatives, ["здравствуйте"]);
});

test("extractContextSentence isolates enclosing sentence and ignores standalone word", () => {
  const block =
    "First sentence. The beauty of cherry blossoms is ephemeral in spring! Next sentence.";
  assert.equal(
    extractContextSentence(block, "ephemeral"),
    "The beauty of cherry blossoms is ephemeral in spring!",
  );
  assert.equal(extractContextSentence("ephemeral", "ephemeral"), "");
});

test("buildCardPayload formats Markdown with context and deduplicated tags", () => {
  const payload = buildCardPayload({
    deckId: "deck-123",
    selectedText: "ephemeral",
    translation: "мимолетный",
    tagsInput: " firefox, en, firefox , ",
    includeContext: true,
    contextSentence: "Fame is often ephemeral in the digital age.",
    sourceTitle: "Example [Article]",
    sourceUrl: "https://example.com/post",
  });

  assert.equal(payload.deck_id, "deck-123");
  assert.equal(payload.name, "ephemeral");
  assert.equal(payload.back, "мимолетный");
  assert.deepEqual(payload.tags, ["firefox", "en"]);
  assert.match(payload.front, /^ephemeral\n\n> Fame is often \*\*ephemeral\*\*/);
  assert.match(
    payload.front,
    /\*Источник: \[Example Article\]\(https:\/\/example\.com\/post\)\*$/,
  );
});

test("buildCardPayload omits context when unchecked and validates required fields", () => {
  const payload = buildCardPayload({
    deckId: "deck-123",
    selectedText: "resilient",
    translation: "устойчивый",
    includeContext: false,
    contextSentence: "A resilient system recovers quickly.",
  });
  assert.equal(payload.front, "resilient");
  assert.deepEqual(parseTags("a, b, a"), ["a", "b"]);

  assert.throws(
    () =>
      buildCardPayload({
        deckId: "",
        selectedText: "word",
        translation: "слово",
      }),
    /Выберите колоду/,
  );
});

test("settings helpers normalize URL and merge defaults", () => {
  assert.equal(normalizeBaseUrl(" http://127.0.0.1:8001/// "), "http://127.0.0.1:8001");
  const merged = mergeSettings({
    apiBaseUrl: "http://localhost:8001/",
    includeContext: false,
  });
  assert.equal(merged.apiBaseUrl, "http://localhost:8001");
  assert.equal(merged.targetLang, "ru");
  assert.equal(merged.includeContext, false);
});
