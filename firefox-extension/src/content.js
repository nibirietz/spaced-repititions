/**
 * Content script injected into web pages.
 * Captures selection + surrounding block text and renders an isolated Shadow DOM popup.
 */

(() => {
  if (window.__srExtensionInitialized) {
    return;
  }
  window.__srExtensionInitialized = true;

  const HOST_ID = "sr-quick-translate-host";
  let activeHost = null;
  let activeCleanup = null;

  const POPUP_STYLES = `
    :host {
      all: initial;
      position: fixed;
      z-index: 2147483647;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }

    * {
      box-sizing: border-box;
    }

    .card {
      --bg: #ffffff;
      --subtle: #f3f5fa;
      --border: #d8deea;
      --text: #161a23;
      --muted: #5b6476;
      --primary: #4f46e5;
      --primary-hover: #4338ca;
      --danger: #dc2626;
      --success: #059669;
      width: 360px;
      max-width: calc(100vw - 24px);
      background: var(--bg);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 14px;
      box-shadow: 0 18px 42px rgba(15, 23, 42, 0.22);
      padding: 14px 16px;
      font-size: 14px;
      line-height: 1.45;
    }

    @media (prefers-color-scheme: dark) {
      .card {
        --bg: #161b24;
        --subtle: #1e2533;
        --border: #2e384d;
        --text: #eef1f8;
        --muted: #9aa5b8;
        --primary: #6366f1;
        --primary-hover: #818cf8;
        --danger: #f87171;
        --success: #10b981;
        box-shadow: 0 20px 48px rgba(0, 0, 0, 0.55);
      }
    }

    .header {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 10px;
    }

    .title-wrap {
      display: flex;
      flex-direction: column;
      gap: 3px;
      min-width: 0;
    }

    .word {
      font-weight: 700;
      font-size: 15px;
      word-break: break-word;
    }

    .meta {
      font-size: 11px;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }

    .close-btn {
      border: none;
      background: transparent;
      color: var(--muted);
      cursor: pointer;
      width: 26px;
      height: 26px;
      border-radius: 6px;
      font-size: 15px;
      line-height: 1;
      flex-shrink: 0;
    }

    .close-btn:hover {
      background: var(--subtle);
      color: var(--text);
    }

    .field {
      display: flex;
      flex-direction: column;
      gap: 4px;
      margin-bottom: 10px;
    }

    .label {
      font-size: 12px;
      font-weight: 600;
      color: var(--muted);
    }

    .input,
    .select,
    .textarea {
      width: 100%;
      padding: 7px 9px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--text);
      font: inherit;
      font-size: 13.5px;
    }

    .textarea {
      min-height: 58px;
      resize: vertical;
    }

    .input:focus,
    .select:focus,
    .textarea:focus {
      outline: none;
      border-color: var(--primary);
    }

    .chips {
      display: flex;
      flex-wrap: wrap;
      gap: 5px;
      margin-bottom: 10px;
    }

    .chip {
      border: 1px solid var(--border);
      background: var(--subtle);
      color: var(--text);
      border-radius: 999px;
      padding: 2px 9px;
      font-size: 12px;
      cursor: pointer;
    }

    .chip:hover {
      border-color: var(--primary);
    }

    .row-2 {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
    }

    .checkbox-row {
      display: flex;
      align-items: flex-start;
      gap: 7px;
      margin-bottom: 10px;
      font-size: 12.5px;
      color: var(--muted);
      cursor: pointer;
    }

    .context-preview {
      margin: 4px 0 0;
      padding: 5px 8px;
      border-left: 2px solid var(--primary);
      background: var(--subtle);
      border-radius: 0 6px 6px 0;
      font-size: 12px;
      color: var(--muted);
      max-height: 60px;
      overflow: hidden;
    }

    .status {
      font-size: 12.5px;
      margin-bottom: 8px;
    }

    .status--error {
      color: var(--danger);
    }

    .status--success {
      color: var(--success);
      font-weight: 600;
    }

    .footer {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-top: 6px;
    }

    .hint {
      font-size: 11px;
      color: var(--muted);
    }

    .btn {
      border: none;
      border-radius: 8px;
      padding: 7px 14px;
      font: inherit;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }

    .btn--primary {
      background: var(--primary);
      color: #ffffff;
    }

    .btn--primary:hover:not(:disabled) {
      background: var(--primary-hover);
    }

    .btn:disabled {
      opacity: 0.55;
      cursor: not-allowed;
    }
  `;

  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function closePopup() {
    if (activeCleanup) {
      activeCleanup();
      activeCleanup = null;
    }
    if (activeHost) {
      activeHost.remove();
      activeHost = null;
    }
  }

  function findEnclosingBlockText(node) {
    let el = node && node.nodeType === Node.ELEMENT_NODE ? node : node?.parentElement;
    const blockTags = new Set([
      "P",
      "LI",
      "TD",
      "TH",
      "BLOCKQUOTE",
      "DIV",
      "ARTICLE",
      "SECTION",
      "H1",
      "H2",
      "H3",
      "H4",
      "H5",
      "H6",
    ]);
    while (el && el !== document.body && !blockTags.has(el.tagName)) {
      el = el.parentElement;
    }
    return el ? el.textContent || "" : "";
  }

  function captureSelection(fallbackText) {
    const selection = window.getSelection();
    const text = (selection ? selection.toString() : "") || fallbackText || "";
    const trimmed = text.trim().replace(/\s+/g, " ");

    let rect = { left: 24, bottom: 24, top: 24, width: 0 };
    let blockText = "";

    if (selection && selection.rangeCount > 0) {
      const range = selection.getRangeAt(0);
      const clientRect = range.getBoundingClientRect();
      if (clientRect && (clientRect.width > 0 || clientRect.height > 0)) {
        rect = clientRect;
      }
      blockText = findEnclosingBlockText(range.commonAncestorContainer);
    }

    return { selectedText: trimmed, blockText, rect };
  }

  function positionHost(host, rect) {
    const popupWidth = 360;
    const approxHeight = 320;
    const margin = 12;

    let left = rect.left;
    if (left + popupWidth > window.innerWidth - margin) {
      left = window.innerWidth - popupWidth - margin;
    }
    left = Math.max(margin, left);

    let top = rect.bottom + 8;
    if (top + approxHeight > window.innerHeight - margin) {
      top = Math.max(margin, rect.top - approxHeight - 8);
    }

    host.style.left = `${Math.round(left)}px`;
    host.style.top = `${Math.round(top)}px`;
  }

  function createPopupShell(rect) {
    closePopup();
    const host = document.createElement("div");
    host.id = HOST_ID;
    const shadow = host.attachShadow({ mode: "open" });

    const styleEl = document.createElement("style");
    styleEl.textContent = POPUP_STYLES;
    const cardEl = document.createElement("div");
    cardEl.className = "card";
    shadow.append(styleEl, cardEl);

    document.documentElement.appendChild(host);
    positionHost(host, rect);
    activeHost = host;

    const onKeyDown = (event) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        closePopup();
      }
    };
    const onMouseDown = (event) => {
      if (event.target !== host && !host.contains(event.target)) {
        closePopup();
      }
    };

    document.addEventListener("keydown", onKeyDown, true);
    document.addEventListener("mousedown", onMouseDown, true);
    activeCleanup = () => {
      document.removeEventListener("keydown", onKeyDown, true);
      document.removeEventListener("mousedown", onMouseDown, true);
    };

    return cardEl;
  }

  async function openTranslatorPopup(fallbackText) {
    const { selectedText, blockText, rect } = captureSelection(fallbackText);
    if (!selectedText) {
      return;
    }

    const cardEl = createPopupShell(rect);
    cardEl.innerHTML = `
      <div class="header">
        <div class="title-wrap">
          <span class="word">${escapeHtml(selectedText)}</span>
          <span class="meta">Переводим...</span>
        </div>
        <button type="button" class="close-btn" aria-label="Закрыть">✕</button>
      </div>
      <div class="status">Запрашиваем перевод и список колод...</div>
    `;
    cardEl.querySelector(".close-btn").addEventListener("click", closePopup);

    const response = await browser.runtime.sendMessage({
      type: "SR_TRANSLATE_AND_LOAD",
      selectedText,
      blockText,
    });

    if (!activeHost) {
      return;
    }

    if (!response?.ok) {
      cardEl.innerHTML = `
        <div class="header">
          <div class="title-wrap">
            <span class="word">${escapeHtml(selectedText)}</span>
            <span class="meta">Ошибка перевода</span>
          </div>
          <button type="button" class="close-btn" aria-label="Закрыть">✕</button>
        </div>
        <div class="status status--error">${escapeHtml(response?.error || "Неизвестная ошибка")}</div>
      `;
      cardEl.querySelector(".close-btn").addEventListener("click", closePopup);
      return;
    }

    const { translation, contextSentence, decks, decksError, settings } = response;
    const langLabel = `${translation.detectedSourceLang} → ${settings.targetLang} · ${translation.provider}`;
    const hasDecks = Array.isArray(decks) && decks.length > 0;
    const preferredDeckId =
      decks.find((d) => d.id === settings.defaultDeckId)?.id ||
      (hasDecks ? decks[0].id : "");

    const deckOptionsHtml = hasDecks
      ? decks
          .map(
            (deck) =>
              `<option value="${escapeHtml(deck.id)}" ${deck.id === preferredDeckId ? "selected" : ""}>${escapeHtml(deck.name)}</option>`,
          )
          .join("")
      : '<option value="">Нет доступных колод</option>';

    const chipsHtml =
      translation.alternatives.length > 0
        ? `<div class="chips">${translation.alternatives
            .map(
              (alt) =>
                `<button type="button" class="chip" data-alt="${escapeHtml(alt)}">${escapeHtml(alt)}</button>`,
            )
            .join("")}</div>`
        : "";

    const contextHtml = contextSentence
      ? `
        <label class="checkbox-row">
          <input id="sr-ctx" type="checkbox" ${settings.includeContext ? "checked" : ""} />
          <span>
            Добавить контекстное предложение
            <div class="context-preview">${escapeHtml(contextSentence)}</div>
          </span>
        </label>
      `
      : "";

    cardEl.innerHTML = `
      <div class="header">
        <div class="title-wrap">
          <span class="word">${escapeHtml(selectedText)}</span>
          <span class="meta">${escapeHtml(langLabel)}</span>
        </div>
        <button type="button" class="close-btn" aria-label="Закрыть">✕</button>
      </div>

      <label class="field">
        <span class="label">Перевод (обратная сторона)</span>
        <textarea id="sr-translation" class="textarea"></textarea>
      </label>

      ${chipsHtml}

      <div class="row-2">
        <label class="field">
          <span class="label">Колода</span>
          <select id="sr-deck" class="select" ${hasDecks ? "" : "disabled"}>
            ${deckOptionsHtml}
          </select>
        </label>
        <label class="field">
          <span class="label">Теги</span>
          <input id="sr-tags" class="input" value="${escapeHtml(settings.defaultTags)}" />
        </label>
      </div>

      ${contextHtml}

      <div id="sr-status" class="status ${decksError ? "status--error" : ""}">
        ${decksError ? `Сервер недоступен: ${escapeHtml(decksError)}` : ""}
      </div>

      <div class="footer">
        <span class="hint">Enter — сохранить · Esc — закрыть</span>
        <button id="sr-save" type="button" class="btn btn--primary" ${hasDecks ? "" : "disabled"}>
          Сохранить
        </button>
      </div>
    `;

    const closeBtn = cardEl.querySelector(".close-btn");
    const translationEl = cardEl.querySelector("#sr-translation");
    const deckEl = cardEl.querySelector("#sr-deck");
    const tagsEl = cardEl.querySelector("#sr-tags");
    const ctxEl = cardEl.querySelector("#sr-ctx");
    const statusEl = cardEl.querySelector("#sr-status");
    const saveBtn = cardEl.querySelector("#sr-save");

    translationEl.value = translation.translation;
    closeBtn.addEventListener("click", closePopup);

    cardEl.querySelectorAll(".chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        translationEl.value = chip.dataset.alt || "";
        translationEl.focus();
      });
    });

    const handleSave = async () => {
      if (saveBtn.disabled) {
        return;
      }
      saveBtn.disabled = true;
      statusEl.className = "status";
      statusEl.textContent = "Сохраняем карточку...";

      const result = await browser.runtime.sendMessage({
        type: "SR_SAVE_CARD",
        deckId: deckEl.value,
        selectedText,
        translation: translationEl.value,
        tagsInput: tagsEl.value,
        includeContext: Boolean(ctxEl?.checked),
        contextSentence,
        sourceTitle: document.title,
        sourceUrl: window.location.href,
      });

      if (result?.ok) {
        statusEl.className = "status status--success";
        statusEl.textContent = "Карточка сохранена!";
        window.setTimeout(closePopup, 750);
      } else {
        statusEl.className = "status status--error";
        statusEl.textContent = result?.error || "Ошибка сохранения";
        saveBtn.disabled = false;
      }
    };

    saveBtn.addEventListener("click", handleSave);
    translationEl.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        handleSave();
      }
    });

    translationEl.focus();
    translationEl.select();
  }

  browser.runtime.onMessage.addListener((message) => {
    if (message?.type === "SR_TRIGGER_TRANSLATE") {
      openTranslatorPopup(message.selectionText || "");
    }
  });
})();
