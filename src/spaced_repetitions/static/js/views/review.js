/** Focused FSRS review session with hotkeys (Space, 1-4) and duration timer. */

import { api } from "../api.js";
import { renderMarkdownInto } from "../markdown.js";
import {
  escapeHtml,
  formatDueStatus,
  RATING_LABELS,
  STATE_LABELS,
  showToast,
} from "../ui.js";
import { openCardInsightsModal } from "./cards.js";

function isModalOpen() {
  const root = document.getElementById("modal-root");
  return Boolean(root && !root.hidden);
}

function isTypingTarget(target) {
  if (!target || !(target instanceof HTMLElement)) {
    return false;
  }
  const tag = target.tagName;
  return (
    tag === "INPUT" ||
    tag === "TEXTAREA" ||
    tag === "SELECT" ||
    target.isContentEditable
  );
}

export async function renderReviewView(root, { deckId }) {
  root.innerHTML = '<p class="page-subtitle">Подготовка сессии повторения...</p>';

  let deck;
  try {
    deck = await api.getDeck(deckId);
  } catch (err) {
    root.innerHTML = `
      <div class="empty-state">
        <h2 class="empty-state__title">Колода не найдена</h2>
        <p class="empty-state__desc">${escapeHtml(err.message)}</p>
        <a href="#/decks" class="btn">К колодам</a>
      </div>
    `;
    return null;
  }

  let currentCard = null;
  let isRevealed = false;
  let isSubmitting = false;
  let shownAtMs = 0;
  let reviewedCount = 0;
  let timerInterval = null;

  const stopTimer = () => {
    if (timerInterval !== null) {
      window.clearInterval(timerInterval);
      timerInterval = null;
    }
  };

  const renderCompleted = () => {
    stopTimer();
    currentCard = null;
    root.innerHTML = `
      <div class="review-shell">
        <div class="review-topbar">
          <a href="#/decks" class="btn btn--sm">← К колодам</a>
          <span class="page-subtitle">${escapeHtml(deck.name)}</span>
        </div>
        <div class="empty-state">
          <h2 class="empty-state__title">На сегодня всё повторено!</h2>
          <p class="empty-state__desc">
            ${
              reviewedCount > 0
                ? `Отличная работа! Повторено карточек за сессию: ${reviewedCount}.`
                : "В этой колоде сейчас нет карточек, готовых к повторению."
            }
          </p>
          <div class="page-actions" style="justify-content: center">
            <a href="#/decks" class="btn btn--primary">К списку колод</a>
            <a href="#/decks/${deck.id}" class="btn">Карточки колоды</a>
          </div>
        </div>
      </div>
    `;
  };

  const revealAnswer = () => {
    if (!currentCard || isRevealed) {
      return;
    }
    isRevealed = true;
    const backSection = root.querySelector("#review-back-section");
    const showBtn = root.querySelector("#show-answer-btn");
    const ratingGrid = root.querySelector("#rating-grid");
    const hint = root.querySelector("#review-hotkey-hint");

    if (backSection) {
      backSection.hidden = false;
    }
    if (showBtn) {
      showBtn.hidden = true;
    }
    if (ratingGrid) {
      ratingGrid.hidden = false;
    }
    if (hint) {
      hint.innerHTML =
        'Оцените ответ: <span class="kbd">1</span> Again · <span class="kbd">2</span> Hard · <span class="kbd">3</span> Good · <span class="kbd">4</span> Easy';
    }
  };

  const submitRating = async (rating) => {
    if (!currentCard || !isRevealed || isSubmitting) {
      return;
    }
    isSubmitting = true;
    const durationMs = Math.max(0, Math.round(performance.now() - shownAtMs));

    root.querySelectorAll(".rating-btn").forEach((btn) => {
      btn.disabled = true;
    });

    try {
      const submission = await api.reviewCard(currentCard.id, rating, durationMs);
      reviewedCount += 1;
      const dueHint = formatDueStatus(submission.card.schedule.due_at);
      showToast(`${RATING_LABELS[rating]} — ${dueHint.toLowerCase()}`, "success");
      await loadNextCard();
    } catch (err) {
      showToast(err.message || "Ошибка отправки оценки", "error");
      root.querySelectorAll(".rating-btn").forEach((btn) => {
        btn.disabled = false;
      });
    } finally {
      isSubmitting = false;
    }
  };

  const renderCard = (card) => {
    stopTimer();
    currentCard = card;
    isRevealed = false;
    shownAtMs = performance.now();

    const sched = card.schedule;
    const tagsHtml = card.tags
      .map((tag) => `<span class="tag">#${escapeHtml(tag)}</span>`)
      .join("");

    root.innerHTML = `
      <div class="review-shell">
        <div class="review-topbar">
          <a href="#/decks" class="btn btn--sm">← К колодам</a>
          <span class="page-subtitle">
            <strong>${escapeHtml(deck.name)}</strong> · Повторено: ${reviewedCount} · <span id="review-timer">0.0 с</span>
          </span>
          <div class="page-actions">
            <button id="review-curve-btn" type="button" class="btn btn--ghost btn--sm">Кривая</button>
            <a href="#/cards/${card.id}/edit" class="btn btn--ghost btn--sm">Редактировать</a>
          </div>
        </div>

        <article class="review-card">
          <div class="review-card__meta">
            <div class="card-row__title-line">
              <strong>${escapeHtml(card.name)}</strong>
              <span class="badge badge--${escapeHtml(sched.state)}">
                ${escapeHtml(STATE_LABELS[sched.state] || sched.state)}
              </span>
            </div>
            ${tagsHtml ? `<div class="tag-list">${tagsHtml}</div>` : ""}
          </div>

          <div>
            <div class="review-card__section-label">Вопрос</div>
            <div id="review-front-body" class="markdown-body"></div>
          </div>

          <div id="review-back-section" hidden>
            <hr class="review-card__divider" />
            <div class="review-card__section-label" style="margin-top: 1rem">Ответ</div>
            <div id="review-back-body" class="markdown-body"></div>
          </div>
        </article>

        <div class="review-controls">
          <button id="show-answer-btn" type="button" class="btn btn--primary" style="min-width: 240px">
            Показать ответ
          </button>

          <div id="rating-grid" class="rating-grid" hidden>
            <button type="button" class="rating-btn rating-btn--again" data-rating="1">
              <span>Again</span>
              <span class="kbd">1</span>
            </button>
            <button type="button" class="rating-btn rating-btn--hard" data-rating="2">
              <span>Hard</span>
              <span class="kbd">2</span>
            </button>
            <button type="button" class="rating-btn rating-btn--good" data-rating="3">
              <span>Good</span>
              <span class="kbd">3</span>
            </button>
            <button type="button" class="rating-btn rating-btn--easy" data-rating="4">
              <span>Easy</span>
              <span class="kbd">4</span>
            </button>
          </div>

          <p id="review-hotkey-hint" class="hotkey-hint">
            Нажмите <span class="kbd">Space</span>, чтобы показать ответ
          </p>
        </div>
      </div>
    `;

    renderMarkdownInto(root.querySelector("#review-front-body"), card.front);
    renderMarkdownInto(root.querySelector("#review-back-body"), card.back);

    root
      .querySelector("#review-curve-btn")
      .addEventListener("click", () => openCardInsightsModal(card));

    root.querySelector("#show-answer-btn").addEventListener("click", revealAnswer);

    root.querySelectorAll(".rating-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        submitRating(Number(btn.dataset.rating));
      });
    });

    const timerEl = root.querySelector("#review-timer");
    timerInterval = window.setInterval(() => {
      if (timerEl) {
        const elapsedSec = ((performance.now() - shownAtMs) / 1000).toFixed(1);
        timerEl.textContent = `${elapsedSec} с`;
      }
    }, 200);
  };

  const loadNextCard = async () => {
    try {
      const nextCard = await api.getNextCard(deckId);
      if (nextCard === null) {
        renderCompleted();
      } else {
        renderCard(nextCard);
      }
    } catch (err) {
      stopTimer();
      root.innerHTML = `
        <div class="empty-state">
          <h2 class="empty-state__title">Ошибка загрузки карточки</h2>
          <p class="empty-state__desc">${escapeHtml(err.message)}</p>
          <a href="#/decks" class="btn">К колодам</a>
        </div>
      `;
    }
  };

  const onKeyDown = (event) => {
    if (isModalOpen() || isTypingTarget(event.target) || !currentCard) {
      return;
    }
    if (event.code === "Space" && !isRevealed) {
      event.preventDefault();
      revealAnswer();
      return;
    }
    if (isRevealed && ["1", "2", "3", "4"].includes(event.key)) {
      event.preventDefault();
      submitRating(Number(event.key));
    }
  };

  document.addEventListener("keydown", onKeyDown);
  await loadNextCard();

  return () => {
    stopTimer();
    document.removeEventListener("keydown", onKeyDown);
  };
}
