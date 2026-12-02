/**
 * Firefox MV3 background script.
 * Handles context menu, Alt+T hotkey, translation calls, and FastAPI requests.
 */

import { buildCardPayload, extractContextSentence } from "./card_builder.mjs";
import { mergeSettings, normalizeBaseUrl } from "./settings.mjs";
import { translateText } from "./translator.mjs";

const CONTEXT_MENU_ID = "sr-translate-selection";
const SETTINGS_STORAGE_KEY = "srSettings";

async function loadSettings() {
  const stored = await browser.storage.local.get(SETTINGS_STORAGE_KEY);
  return mergeSettings(stored[SETTINGS_STORAGE_KEY]);
}

async function savePartialSettings(patch) {
  const current = await loadSettings();
  const next = mergeSettings({ ...current, ...patch });
  await browser.storage.local.set({ [SETTINGS_STORAGE_KEY]: next });
  return next;
}

function registerContextMenu() {
  browser.contextMenus.removeAll().finally(() => {
    browser.contextMenus.create({
      id: CONTEXT_MENU_ID,
      title: "Перевести и добавить в Spaced Repetitions",
      contexts: ["selection"],
    });
  });
}

async function formatApiError(response) {
  try {
    const data = await response.json();
    if (typeof data?.detail === "string") {
      return data.detail;
    }
    if (Array.isArray(data?.detail)) {
      return data.detail.map((item) => item.msg || JSON.stringify(item)).join("; ");
    }
  } catch (_ignored) {
    // Non-JSON error body
  }
  return `HTTP ${response.status}`;
}

async function fetchDecks(apiBaseUrl) {
  const baseUrl = normalizeBaseUrl(apiBaseUrl);
  const response = await fetch(`${baseUrl}/api/decks`);
  if (!response.ok) {
    throw new Error(await formatApiError(response));
  }
  return await response.json();
}

async function createCard(apiBaseUrl, payload) {
  const baseUrl = normalizeBaseUrl(apiBaseUrl);
  const response = await fetch(`${baseUrl}/api/cards`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    throw new Error(await formatApiError(response));
  }
  return await response.json();
}

async function triggerInTab(tabId, selectionText = "") {
  try {
    await browser.tabs.sendMessage(tabId, {
      type: "SR_TRIGGER_TRANSLATE",
      selectionText,
    });
  } catch (_notInjectedYet) {
    await browser.scripting.executeScript({
      target: { tabId },
      files: ["src/content.js"],
    });
    await browser.tabs.sendMessage(tabId, {
      type: "SR_TRIGGER_TRANSLATE",
      selectionText,
    });
  }
}

browser.runtime.onInstalled.addListener(() => {
  registerContextMenu();
});

browser.runtime.onStartup.addListener(() => {
  registerContextMenu();
});

// Ensure menu exists after temporary add-on reloads in about:debugging
registerContextMenu();

browser.contextMenus.onClicked.addListener((info, tab) => {
  if (info.menuItemId !== CONTEXT_MENU_ID || !tab?.id) {
    return;
  }
  triggerInTab(tab.id, info.selectionText || "").catch((err) => {
    console.error("Failed to open translator popup:", err);
  });
});

browser.commands.onCommand.addListener(async (command) => {
  if (command !== "translate-selection") {
    return;
  }
  const [activeTab] = await browser.tabs.query({
    active: true,
    currentWindow: true,
  });
  if (activeTab?.id) {
    await triggerInTab(activeTab.id);
  }
});

browser.runtime.onMessage.addListener((message) => {
  if (!message || typeof message.type !== "string") {
    return undefined;
  }

  if (message.type === "SR_TRANSLATE_AND_LOAD") {
    return (async () => {
      const settings = await loadSettings();
      const contextSentence = extractContextSentence(
        message.blockText,
        message.selectedText,
      );

      const [translationResult, decksResult] = await Promise.allSettled([
        translateText(message.selectedText, {
          sourceLang: settings.sourceLang,
          targetLang: settings.targetLang,
        }),
        fetchDecks(settings.apiBaseUrl),
      ]);

      if (translationResult.status === "rejected") {
        return {
          ok: false,
          error: translationResult.reason?.message || "Не удалось выполнить перевод",
        };
      }

      const decks = decksResult.status === "fulfilled" ? decksResult.value : [];
      const decksError =
        decksResult.status === "rejected"
          ? decksResult.reason?.message ||
            `Нет связи с сервером (${settings.apiBaseUrl})`
          : null;

      return {
        ok: true,
        translation: translationResult.value,
        contextSentence,
        decks,
        decksError,
        settings,
      };
    })();
  }

  if (message.type === "SR_SAVE_CARD") {
    return (async () => {
      try {
        const settings = await loadSettings();
        const payload = buildCardPayload({
          deckId: message.deckId,
          selectedText: message.selectedText,
          translation: message.translation,
          tagsInput: message.tagsInput,
          includeContext: Boolean(message.includeContext),
          contextSentence: message.contextSentence,
          sourceTitle: message.sourceTitle,
          sourceUrl: message.sourceUrl,
        });
        const card = await createCard(settings.apiBaseUrl, payload);
        await savePartialSettings({
          defaultDeckId: message.deckId,
          includeContext: Boolean(message.includeContext),
        });
        return { ok: true, card };
      } catch (err) {
        return {
          ok: false,
          error: err?.message || "Не удалось сохранить карточку",
        };
      }
    })();
  }

  if (message.type === "SR_CHECK_CONNECTION") {
    return (async () => {
      try {
        const decks = await fetchDecks(message.apiBaseUrl);
        return { ok: true, decks };
      } catch (err) {
        return {
          ok: false,
          error: err?.message || "Сервер недоступен",
        };
      }
    })();
  }

  return undefined;
});
