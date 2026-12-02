/** Statistics dashboard view with deck/period filters and FSRS charts. */

import { api } from "../api.js";
import { renderBarChart, renderDonutChart, renderRatingBars } from "../charts.js";
import { escapeHtml, formatDuration } from "../ui.js";

const PERIOD_OPTIONS = [14, 30, 90];

export async function renderStatsView(root) {
  root.innerHTML = '<p class="page-subtitle">Загрузка статистики...</p>';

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

  let selectedDeckId = "";
  let selectedDays = 30;

  const deckOptions = decks
    .map((deck) => `<option value="${deck.id}">${escapeHtml(deck.name)}</option>`)
    .join("");

  const periodButtons = PERIOD_OPTIONS.map(
    (days) =>
      `<button type="button" class="btn btn--sm ${days === selectedDays ? "btn--primary" : ""}" data-days="${days}">${days} дн</button>`,
  ).join("");

  root.innerHTML = `
    <section class="page-header">
      <div>
        <h1 class="page-title">Статистика</h1>
        <p class="page-subtitle">Активность повторений, прогноз нагрузки и эффективность FSRS</p>
      </div>
      <div class="stats-controls">
        <select id="stats-deck-select" class="select stats-deck-select" aria-label="Фильтр по колоде">
          <option value="">Все колоды</option>
          ${deckOptions}
        </select>
        <div class="period-group" role="group" aria-label="Период статистики">
          ${periodButtons}
        </div>
      </div>
    </section>

    <div id="stats-body"></div>
  `;

  const deckSelect = root.querySelector("#stats-deck-select");
  const statsBody = root.querySelector("#stats-body");

  const loadAndRender = async () => {
    statsBody.innerHTML = '<p class="page-subtitle">Обновление графиков...</p>';
    const forecastDays = selectedDays === 14 ? 14 : 30;

    let overview;
    try {
      overview = await api.getStats({
        deckId: selectedDeckId || null,
        days: selectedDays,
        forecastDays,
      });
    } catch (err) {
      statsBody.innerHTML = `
        <div class="empty-state">
          <h2 class="empty-state__title">Не удалось загрузить статистику</h2>
          <p class="empty-state__desc">${escapeHtml(err.message)}</p>
        </div>
      `;
      return;
    }

    const retentionLabel =
      overview.retention_rate === null
        ? "—"
        : `${(overview.retention_rate * 100).toFixed(1)}%`;

    statsBody.innerHTML = `
      <section class="kpi-grid">
        <article class="panel kpi-card">
          <span class="kpi-card__label">Серия дней (Streak)</span>
          <span class="kpi-card__value kpi-card__value--accent">${overview.current_streak_days} дн</span>
          <span class="kpi-card__hint">Сегодня повторено: ${overview.reviews_today}</span>
        </article>
        <article class="panel kpi-card">
          <span class="kpi-card__label">Повторений за ${overview.days} дн</span>
          <span class="kpi-card__value">${overview.reviews_in_period}</span>
          <span class="kpi-card__hint">К повторению сейчас: ${overview.due_now}</span>
        </article>
        <article class="panel kpi-card">
          <span class="kpi-card__label">Реальный Retention</span>
          <span class="kpi-card__value">${retentionLabel}</span>
          <span class="kpi-card__hint">Успешные ответы в режиме Review</span>
        </article>
        <article class="panel kpi-card">
          <span class="kpi-card__label">Среднее время ответа</span>
          <span class="kpi-card__value">${escapeHtml(formatDuration(overview.average_duration_ms))}</span>
          <span class="kpi-card__hint">Всего карточек: ${overview.total_cards}</span>
        </article>
      </section>

      <section class="charts-grid">
        <article class="panel chart-card chart-card--wide">
          <div class="chart-card__header">
            <h2 class="chart-card__title">Активность повторений (последние ${overview.days} дн)</h2>
          </div>
          <div id="chart-activity"></div>
        </article>

        <article class="panel chart-card chart-card--wide">
          <div class="chart-card__header">
            <h2 class="chart-card__title">Прогноз нагрузки (ближайшие ${overview.forecast_days} дн)</h2>
            <span class="page-subtitle">Первый столбец включает просроченные на сегодня</span>
          </div>
          <div id="chart-forecast"></div>
        </article>

        <article class="panel chart-card">
          <div class="chart-card__header">
            <h2 class="chart-card__title">Распределение оценок FSRS</h2>
          </div>
          <div id="chart-ratings"></div>
        </article>

        <article class="panel chart-card">
          <div class="chart-card__header">
            <h2 class="chart-card__title">Состояния карточек</h2>
          </div>
          <div id="chart-maturity"></div>
        </article>
      </section>
    `;

    renderBarChart(statsBody.querySelector("#chart-activity"), overview.daily_reviews, {
      barColor: "var(--primary)",
      unitLabel: "повторений",
      emptyText: "За выбранный период повторений пока не было.",
    });

    renderBarChart(statsBody.querySelector("#chart-forecast"), overview.forecast, {
      barColor: "var(--easy)",
      firstBarColor: "var(--hard)",
      unitLabel: "карточек",
      emptyText: "На ближайшие дни карточек к повторению не запланировано.",
    });

    renderRatingBars(statsBody.querySelector("#chart-ratings"), overview.ratings);

    renderDonutChart(statsBody.querySelector("#chart-maturity"), overview.maturity);
  };

  deckSelect.addEventListener("change", () => {
    selectedDeckId = deckSelect.value;
    loadAndRender();
  });

  root.querySelectorAll("[data-days]").forEach((btn) => {
    btn.addEventListener("click", () => {
      selectedDays = Number(btn.dataset.days);
      root.querySelectorAll("[data-days]").forEach((other) => {
        other.classList.toggle("btn--primary", other === btn);
      });
      loadAndRender();
    });
  });

  await loadAndRender();
  return null;
}
