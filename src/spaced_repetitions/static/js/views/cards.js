/** Cards list, filtering (name, deck, tag), and review history modal. */

import { api } from "../api.js";
import { renderForgettingCurve } from "../charts.js";
import {
  confirmModal,
  escapeHtml,
  formatDateTime,
  formatDueStatus,
  formatDuration,
  openModal,
  RATING_LABELS,
  STATE_LABELS,
  showToast,
} from "../ui.js";

export async function openCardInsightsModal(card) {
  const container = document.createElement("div");
  container.className = "insights-modal-body";
  container.innerHTML = '<p class="page-subtitle">Загрузка кривой и истории...</p>';
  openModal({
    title: `Кривая и история: ${card.name}`,
    bodyEl: container,
  });

  try {
    const [curve, logs] = await Promise.all([
      api.getForgettingCurve(card.id),
      api.getReviewHistory(card.id),
    ]);

    container.innerHTML = `
      <section class="insights-section">
        <div id="modal-curve-root"></div>
      </section>
      <section class="insights-section">
        <h3 class="insights-subtitle">История повторений (${logs.length})</h3>
        <div id="modal-history-root"></div>
      </section>
    `;

    renderForgettingCurve(container.querySelector("#modal-curve-root"), curve);

    const historyRoot = container.querySelector("#modal-history-root");
    if (logs.length === 0) {
      historyRoot.innerHTML =
        '<p class="page-subtitle">Эта карточка ещё ни разу не повторялась.</p>';
      return;
    }

    const rows = logs
      .map(
        (log) => `
          <tr>
            <td>${escapeHtml(formatDateTime(log.reviewed_at))}</td>
            <td><strong>${escapeHtml(RATING_LABELS[log.rating] || log.rating)}</strong></td>
            <td>${escapeHtml(STATE_LABELS[log.state_before] || log.state_before)}</td>
            <td>${log.scheduled_days} дн</td>
            <td>${escapeHtml(formatDuration(log.review_duration_ms))}</td>
          </tr>
        `,
      )
      .join("");

    historyRoot.innerHTML = `
      <table class="history-table">
        <thead>
          <tr>
            <th>Дата</th>
            <th>Оценка</th>
            <th>Было состояние</th>
            <th>Интервал</th>
            <th>Время</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    `;
  } catch (err) {
    container.innerHTML = `<p class="page-subtitle">Ошибка: ${escapeHtml(err.message)}</p>`;
  }
}

export async function renderCardsView(root, { deckId = null } = {}) {
  root.innerHTML = '<p class="page-subtitle">Загрузка карточек...</p>';

  let decks;
  let currentDeck = null;
  try {
    decks = await api.listDecks();
    if (deckId) {
      currentDeck = decks.find((d) => d.id === deckId) || (await api.getDeck(deckId));
    }
  } catch (err) {
    root.innerHTML = `
      <div class="empty-state">
        <h2 class="empty-state__title">Не удалось загрузить данные</h2>
        <p class="empty-state__desc">${escapeHtml(err.message)}</p>
        <a href="#/decks" class="btn">К колодам</a>
      </div>
    `;
    return null;
  }

  const deckNamesById = new Map(decks.map((d) => [d.id, d.name]));
  const deckOptions = decks
    .map(
      (d) =>
        `<option value="${d.id}" ${d.id === deckId ? "selected" : ""}>${escapeHtml(d.name)}</option>`,
    )
    .join("");

  const newCardHref = deckId ? `#/cards/new?deck=${deckId}` : "#/cards/new";

  root.innerHTML = `
    <section class="page-header">
      <div>
        <h1 class="page-title">${currentDeck ? escapeHtml(currentDeck.name) : "Все карточки"}</h1>
        <p class="page-subtitle">
          ${currentDeck ? escapeHtml(currentDeck.description || "Карточки выбранной колоды") : "Поиск и фильтрация по всем колодам"}
        </p>
      </div>
      <div class="page-actions">
        ${currentDeck ? `<a href="#/review/${currentDeck.id}" class="btn btn--primary">Повторять</a>` : ""}
        <a href="${newCardHref}" class="btn ${currentDeck ? "" : "btn--primary"}">+ Новая карточка</a>
      </div>
    </section>

    <section class="panel filter-bar">
      <label class="field">
        <span class="field__label">Поиск по названию</span>
        <input id="filter-name" class="input" placeholder="Часть названия..." />
      </label>
      <label class="field">
        <span class="field__label">Колода</span>
        <select id="filter-deck" class="select">
          <option value="">Все колоды</option>
          ${deckOptions}
        </select>
      </label>
      <label class="field">
        <span class="field__label">Тег</span>
        <input id="filter-tag" class="input" placeholder="Точный тег..." />
      </label>
    </section>

    <div id="cards-list-container"></div>
  `;

  const nameInput = root.querySelector("#filter-name");
  const deckSelect = root.querySelector("#filter-deck");
  const tagInput = root.querySelector("#filter-tag");
  const listContainer = root.querySelector("#cards-list-container");

  let debounceTimer = null;

  const loadCards = async () => {
    const filters = {
      name: nameInput.value,
      deck_id: deckSelect.value,
      tag: tagInput.value,
    };

    try {
      const cards = await api.listCards(filters);
      renderList(cards);
    } catch (err) {
      listContainer.innerHTML = `
        <div class="empty-state">
          <h2 class="empty-state__title">Ошибка фильтрации</h2>
          <p class="empty-state__desc">${escapeHtml(err.message)}</p>
        </div>
      `;
    }
  };

  const renderList = (cards) => {
    if (cards.length === 0) {
      listContainer.innerHTML = `
        <div class="empty-state">
          <h2 class="empty-state__title">Карточки не найдены</h2>
          <p class="empty-state__desc">
            Попробуйте изменить фильтры или создайте новую карточку.
          </p>
          <a href="${newCardHref}" class="btn btn--primary">+ Создать карточку</a>
        </div>
      `;
      return;
    }

    const listEl = document.createElement("div");
    listEl.className = "card-list";

    for (const card of cards) {
      const sched = card.schedule;
      const deckLabel = deckNamesById.get(card.deck_id) || "Колода";
      const tagsHtml = card.tags
        .map((tag) => `<span class="tag">#${escapeHtml(tag)}</span>`)
        .join("");

      const row = document.createElement("article");
      row.className = "card-row";
      row.innerHTML = `
        <div class="card-row__info">
          <div class="card-row__title-line">
            <span class="card-row__name">${escapeHtml(card.name)}</span>
            <span class="badge badge--${escapeHtml(sched.state)}">
              ${escapeHtml(STATE_LABELS[sched.state] || sched.state)}
            </span>
          </div>
          <div class="card-row__meta">
            <span>Колода: <strong>${escapeHtml(deckLabel)}</strong></span>
            <span>${escapeHtml(formatDueStatus(sched.due_at))}</span>
            <span>Повторений: ${sched.reps} · Провалов: ${sched.lapses}</span>
          </div>
          ${tagsHtml ? `<div class="tag-list">${tagsHtml}</div>` : ""}
        </div>
        <div class="card-row__actions">
          <a href="#/cards/${card.id}/edit" class="btn btn--sm">Редактировать</a>
          <button type="button" class="btn btn--ghost btn--sm" data-action="history">Кривая / История</button>
          <button type="button" class="btn btn--ghost btn--sm" data-action="delete">Удалить</button>
        </div>
      `;

      row
        .querySelector('[data-action="history"]')
        .addEventListener("click", () => openCardInsightsModal(card));

      row
        .querySelector('[data-action="delete"]')
        .addEventListener("click", async () => {
          const ok = await confirmModal({
            title: `Удалить карточку «${card.name}»?`,
            message:
              "Карточка, её история повторений и .md-файл на диске будут удалены безвозвратно.",
            confirmText: "Удалить",
            danger: true,
          });
          if (!ok) {
            return;
          }
          try {
            await api.deleteCard(card.id);
            showToast("Карточка удалена", "success");
            await loadCards();
          } catch (err) {
            showToast(err.message || "Ошибка удаления карточки", "error");
          }
        });

      listEl.appendChild(row);
    }

    listContainer.innerHTML = "";
    listContainer.appendChild(listEl);
  };

  const scheduleLoad = () => {
    window.clearTimeout(debounceTimer);
    debounceTimer = window.setTimeout(loadCards, 200);
  };

  nameInput.addEventListener("input", scheduleLoad);
  tagInput.addEventListener("input", scheduleLoad);
  deckSelect.addEventListener("change", loadCards);

  await loadCards();
  return () => {
    window.clearTimeout(debounceTimer);
  };
}
