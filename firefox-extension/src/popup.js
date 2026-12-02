/** Extension toolbar popup for configuring server URL, deck, languages, and tags. */

import { mergeSettings, normalizeBaseUrl } from "./settings.mjs";

const SETTINGS_STORAGE_KEY = "srSettings";

const form = document.getElementById("settings-form");
const apiUrlInput = document.getElementById("api-url");
const checkBtn = document.getElementById("check-btn");
const connStatus = document.getElementById("connection-status");
const deckSelect = document.getElementById("default-deck");
const sourceLangInput = document.getElementById("source-lang");
const targetLangInput = document.getElementById("target-lang");
const defaultTagsInput = document.getElementById("default-tags");
const includeContextInput = document.getElementById("include-context");
const saveStatus = document.getElementById("save-status");

function populateDecks(decks, selectedId) {
  deckSelect.innerHTML = "";
  if (!Array.isArray(decks) || decks.length === 0) {
    const emptyOpt = document.createElement("option");
    emptyOpt.value = "";
    emptyOpt.textContent = "Колоды не найдены — создайте их на сайте";
    deckSelect.appendChild(emptyOpt);
    return;
  }

  for (const deck of decks) {
    const opt = document.createElement("option");
    opt.value = deck.id;
    opt.textContent = `${deck.name} (${deck.total_cards})`;
    if (deck.id === selectedId) {
      opt.selected = true;
    }
    deckSelect.appendChild(opt);
  }
}

async function checkConnection(selectedDeckId) {
  connStatus.className = "status";
  connStatus.textContent = "Проверяем подключение...";
  checkBtn.disabled = true;

  try {
    const result = await browser.runtime.sendMessage({
      type: "SR_CHECK_CONNECTION",
      apiBaseUrl: apiUrlInput.value,
    });
    if (result?.ok) {
      connStatus.className = "status status--ok";
      connStatus.textContent = `Подключено · колод: ${result.decks.length}`;
      populateDecks(result.decks, selectedDeckId);
    } else {
      connStatus.className = "status status--error";
      connStatus.textContent = result?.error || "Нет ответа от сервера";
      populateDecks([], "");
    }
  } finally {
    checkBtn.disabled = false;
  }
}

async function init() {
  const stored = await browser.storage.local.get(SETTINGS_STORAGE_KEY);
  const settings = mergeSettings(stored[SETTINGS_STORAGE_KEY]);

  apiUrlInput.value = settings.apiBaseUrl;
  sourceLangInput.value = settings.sourceLang;
  targetLangInput.value = settings.targetLang;
  defaultTagsInput.value = settings.defaultTags;
  includeContextInput.checked = settings.includeContext;

  await checkConnection(settings.defaultDeckId);
}

checkBtn.addEventListener("click", () => {
  checkConnection(deckSelect.value);
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const nextSettings = mergeSettings({
    apiBaseUrl: normalizeBaseUrl(apiUrlInput.value),
    defaultDeckId: deckSelect.value,
    sourceLang: sourceLangInput.value,
    targetLang: targetLangInput.value,
    defaultTags: defaultTagsInput.value,
    includeContext: includeContextInput.checked,
  });

  await browser.storage.local.set({ [SETTINGS_STORAGE_KEY]: nextSettings });
  apiUrlInput.value = nextSettings.apiBaseUrl;
  saveStatus.className = "status status--ok";
  saveStatus.textContent = "Настройки сохранены";
  window.setTimeout(() => {
    saveStatus.textContent = "";
  }, 2000);
});

init();
