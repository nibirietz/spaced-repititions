/** Split-view Markdown + highlight.js + KaTeX card editor. */

import { api } from "../api.js";
import { renderMarkdownInto } from "../markdown.js";
import { escapeHtml, showToast } from "../ui.js";

function parseTagsInput(raw) {
  return raw
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean);
}

export async function renderEditorView(
  root,
  { cardId = null, preselectedDeckId = null } = {},
) {
  const isEdit = Boolean(cardId);
  root.innerHTML = '<p class="page-subtitle">Загрузка редактора...</p>';

  let decks;
  let existing = null;
  try {
    decks = await api.listDecks();
    if (isEdit) {
      existing = await api.getCard(cardId);
    }
  } catch (err) {
    root.innerHTML = `
      <div class="empty-state">
        <h2 class="empty-state__title">Не удалось открыть редактор</h2>
        <p class="empty-state__desc">${escapeHtml(err.message)}</p>
        <a href="#/decks" class="btn">К колодам</a>
      </div>
    `;
    return null;
  }

  if (decks.length === 0) {
    root.innerHTML = `
      <div class="empty-state">
        <h2 class="empty-state__title">Сначала создайте колоду</h2>
        <p class="empty-state__desc">
          Каждая карточка принадлежит колоде. Перейдите в раздел «Колоды», чтобы создать первую.
        </p>
        <a href="#/decks" class="btn btn--primary">Перейти к колодам</a>
      </div>
    `;
    return null;
  }

  const selectedDeckId = existing?.deck_id || preselectedDeckId || decks[0].id;

  const deckOptions = decks
    .map(
      (deck) =>
        `<option value="${deck.id}" ${deck.id === selectedDeckId ? "selected" : ""}>${escapeHtml(deck.name)}</option>`,
    )
    .join("");

  const backHref = selectedDeckId ? `#/decks/${selectedDeckId}` : "#/cards";

  root.innerHTML = `
    <section class="page-header">
      <div>
        <h1 class="page-title">${isEdit ? "Редактировать карточку" : "Новая карточка"}</h1>
        <p class="page-subtitle">
          Поддерживается Markdown, блоки кода <code>\`\`\`python</code> и формулы LaTeX <code>$a^2 + b^2 = c^2$</code> / <code>$$...$$</code>
        </p>
      </div>
      <div class="page-actions">
        <a href="${backHref}" class="btn">Назад</a>
      </div>
    </section>

    <form id="card-editor-form" class="panel editor-form">
      <div class="editor-meta">
        <label class="field">
          <span class="field__label">Колода *</span>
          <select id="editor-deck" class="select" required>${deckOptions}</select>
        </label>
        <label class="field">
          <span class="field__label">Название карточки *</span>
          <input
            id="editor-name"
            class="input"
            required
            placeholder="Например, Декораторы в Python"
            value="${escapeHtml(existing ? existing.name : "")}"
          />
        </label>
        <label class="field">
          <span class="field__label">Теги (через запятую)</span>
          <input
            id="editor-tags"
            class="input"
            placeholder="python, functions, core"
            value="${escapeHtml(existing ? existing.tags.join(", ") : "")}"
          />
        </label>
      </div>

      <div class="editor-section">
        <span class="field__label">Лицевая сторона (Вопрос — Front)</span>
        <div class="editor-split">
          <textarea
            id="editor-front"
            class="textarea"
            placeholder="Напишите вопрос в Markdown..."
          ></textarea>
          <div id="preview-front" class="preview-box markdown-body"></div>
        </div>
      </div>

      <div class="editor-section">
        <span class="field__label">Обратная сторона (Ответ — Back)</span>
        <div class="editor-split">
          <textarea
            id="editor-back"
            class="textarea"
            placeholder="Напишите ответ в Markdown..."
          ></textarea>
          <div id="preview-back" class="preview-box markdown-body"></div>
        </div>
      </div>

      <div class="page-actions" style="justify-content: flex-end">
        <a href="${backHref}" class="btn">Отмена</a>
        <button id="editor-submit" type="submit" class="btn btn--primary">
          ${isEdit ? "Сохранить изменения" : "Создать карточку"}
        </button>
      </div>
    </form>
  `;

  const form = root.querySelector("#card-editor-form");
  const deckSelect = root.querySelector("#editor-deck");
  const nameInput = root.querySelector("#editor-name");
  const tagsInput = root.querySelector("#editor-tags");
  const frontInput = root.querySelector("#editor-front");
  const backInput = root.querySelector("#editor-back");
  const frontPreview = root.querySelector("#preview-front");
  const backPreview = root.querySelector("#preview-back");
  const submitBtn = root.querySelector("#editor-submit");

  frontInput.value = existing ? existing.front : "";
  backInput.value = existing ? existing.back : "";

  const updateFrontPreview = () => renderMarkdownInto(frontPreview, frontInput.value);
  const updateBackPreview = () => renderMarkdownInto(backPreview, backInput.value);

  frontInput.addEventListener("input", updateFrontPreview);
  backInput.addEventListener("input", updateBackPreview);
  updateFrontPreview();
  updateBackPreview();

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const payload = {
      deck_id: deckSelect.value,
      name: nameInput.value.trim(),
      front: frontInput.value,
      back: backInput.value,
      tags: parseTagsInput(tagsInput.value),
    };

    submitBtn.disabled = true;
    try {
      if (isEdit) {
        await api.updateCard(cardId, payload);
        showToast("Карточка сохранена", "success");
      } else {
        await api.createCard(payload);
        showToast("Карточка создана", "success");
      }
      window.location.hash = `#/decks/${payload.deck_id}`;
    } catch (err) {
      showToast(err.message || "Не удалось сохранить карточку", "error");
      submitBtn.disabled = false;
    }
  });

  nameInput.focus();
  return null;
}
