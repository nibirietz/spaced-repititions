/** Decks overview screen with stats and deck create/edit/delete modals. */

import { api } from "../api.js";
import { closeModal, confirmModal, escapeHtml, openModal, showToast } from "../ui.js";

function openDeckFormModal(existingDeck, onSaved) {
  const isEdit = Boolean(existingDeck);
  const form = document.createElement("form");
  form.className = "editor-form";
  form.innerHTML = `
    <label class="field">
      <span class="field__label">Название колоды *</span>
      <input
        class="input"
        name="name"
        required
        placeholder="Например, Python или Английский"
        value="${escapeHtml(existingDeck ? existingDeck.name : "")}"
      />
    </label>
    <label class="field">
      <span class="field__label">Описание</span>
      <input
        class="input"
        name="description"
        placeholder="Краткое описание (необязательно)"
        value="${escapeHtml(existingDeck ? existingDeck.description : "")}"
      />
    </label>
  `;

  const footer = document.createElement("div");
  footer.className = "modal__footer";

  const cancelBtn = document.createElement("button");
  cancelBtn.type = "button";
  cancelBtn.className = "btn";
  cancelBtn.textContent = "Отмена";
  cancelBtn.addEventListener("click", closeModal);

  const submitBtn = document.createElement("button");
  submitBtn.type = "submit";
  submitBtn.className = "btn btn--primary";
  submitBtn.textContent = isEdit ? "Сохранить" : "Создать";

  footer.append(cancelBtn, submitBtn);
  form.appendChild(footer);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const formData = new FormData(form);
    const payload = {
      name: String(formData.get("name") || "").trim(),
      description: String(formData.get("description") || "").trim(),
    };
    submitBtn.disabled = true;
    try {
      if (isEdit) {
        await api.updateDeck(existingDeck.id, payload);
        showToast("Колода обновлена", "success");
      } else {
        await api.createDeck(payload);
        showToast("Колода создана", "success");
      }
      closeModal();
      await onSaved();
    } catch (err) {
      showToast(err.message || "Не удалось сохранить колоду", "error");
      submitBtn.disabled = false;
    }
  });

  openModal({
    title: isEdit ? "Редактировать колоду" : "Новая колода",
    bodyEl: form,
  });

  const nameInput = form.querySelector('input[name="name"]');
  if (nameInput) {
    nameInput.focus();
  }
}

export async function renderDecksView(root) {
  root.innerHTML = '<p class="page-subtitle">Загрузка колод...</p>';

  const reload = async () => {
    await renderDecksView(root);
  };

  let decks;
  try {
    decks = await api.listDecks();
  } catch (err) {
    root.innerHTML = `
      <div class="empty-state">
        <h2 class="empty-state__title">Ошибка загрузки</h2>
        <p class="empty-state__desc">${escapeHtml(err.message)}</p>
      </div>
    `;
    return null;
  }

  const totalDue = decks.reduce((acc, deck) => acc + deck.due_cards, 0);
  const totalCards = decks.reduce((acc, deck) => acc + deck.total_cards, 0);

  root.innerHTML = `
    <section class="page-header">
      <div>
        <h1 class="page-title">Колоды</h1>
        <p class="page-subtitle">
          Всего карточек: ${totalCards} · К повторению сейчас: <strong>${totalDue}</strong>
        </p>
      </div>
      <div class="page-actions">
        <button type="button" class="btn btn--primary" id="new-deck-btn">+ Новая колода</button>
      </div>
    </section>
    <div id="decks-container"></div>
  `;

  root
    .querySelector("#new-deck-btn")
    .addEventListener("click", () => openDeckFormModal(null, reload));

  const container = root.querySelector("#decks-container");
  if (decks.length === 0) {
    container.innerHTML = `
      <div class="empty-state">
        <h2 class="empty-state__title">Пока нет ни одной колоды</h2>
        <p class="empty-state__desc">
          Создайте первую колоду, добавьте в неё Markdown-карточки и начните повторение по FSRS.
        </p>
        <button type="button" class="btn btn--primary" id="empty-new-deck">+ Создать колоду</button>
      </div>
    `;
    container
      .querySelector("#empty-new-deck")
      .addEventListener("click", () => openDeckFormModal(null, reload));
    return null;
  }

  const grid = document.createElement("div");
  grid.className = "deck-grid";

  for (const deck of decks) {
    const card = document.createElement("article");
    card.className = "deck-card";
    card.innerHTML = `
      <div class="deck-card__head">
        <h2 class="deck-card__title">${escapeHtml(deck.name)}</h2>
      </div>
      <p class="deck-card__desc">${escapeHtml(deck.description || "Без описания")}</p>
      <div class="deck-card__stats">
        <div class="stat">
          <span class="stat__value ${deck.due_cards > 0 ? "stat__value--due" : ""}">${deck.due_cards}</span>
          <span class="stat__label">К повторению</span>
        </div>
        <div class="stat">
          <span class="stat__value">${deck.total_cards}</span>
          <span class="stat__label">Всего карточек</span>
        </div>
      </div>
      <div class="deck-card__footer">
        <a
          href="#/review/${deck.id}"
          class="btn ${deck.due_cards > 0 ? "btn--primary" : ""} btn--sm"
        >Повторять</a>
        <a href="#/decks/${deck.id}" class="btn btn--sm">Карточки</a>
        <button type="button" class="btn btn--ghost btn--sm" data-action="edit">Изменить</button>
        <button type="button" class="btn btn--ghost btn--sm" data-action="delete">Удалить</button>
      </div>
    `;

    card
      .querySelector('[data-action="edit"]')
      .addEventListener("click", () => openDeckFormModal(deck, reload));

    card.querySelector('[data-action="delete"]').addEventListener("click", async () => {
      const confirmed = await confirmModal({
        title: `Удалить колоду «${deck.name}»?`,
        message:
          "Будут удалены колода, все её карточки, история повторений и .md-файлы на диске.",
        confirmText: "Удалить",
        danger: true,
      });
      if (!confirmed) {
        return;
      }
      try {
        await api.deleteDeck(deck.id);
        showToast("Колода удалена", "success");
        await reload();
      } catch (err) {
        showToast(err.message || "Ошибка удаления колоды", "error");
      }
    });

    grid.appendChild(card);
  }

  container.appendChild(grid);
  return null;
}
