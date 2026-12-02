/** Pure-SVG interactive charts for the offline Statistics dashboard. */

import { escapeHtml } from "./ui.js";

function formatShortDay(isoDate) {
  const [, month, day] = isoDate.split("-");
  return `${day}.${month}`;
}

export function renderBarChart(
  container,
  points,
  {
    barColor = "var(--primary)",
    firstBarColor = null,
    unitLabel = "повторений",
    emptyText = "Пока нет данных за выбранный период.",
  } = {},
) {
  const maxVal = Math.max(0, ...points.map((p) => p.count));
  if (points.length === 0 || maxVal === 0) {
    container.innerHTML = `<p class="chart-empty">${escapeHtml(emptyText)}</p>`;
    return;
  }

  const width = 680;
  const height = 220;
  const padLeft = 40;
  const padRight = 14;
  const padTop = 18;
  const padBottom = 32;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const yMax = Math.max(maxVal, 2);
  const gridSteps = [0, Math.ceil(yMax / 2), yMax];

  const gridLines = gridSteps
    .map((step) => {
      const y = padTop + plotH - (step / yMax) * plotH;
      return `
        <line
          x1="${padLeft}" y1="${y.toFixed(1)}"
          x2="${width - padRight}" y2="${y.toFixed(1)}"
          class="chart-grid-line"
        />
        <text x="${padLeft - 8}" y="${(y + 4).toFixed(1)}" class="chart-axis-text" text-anchor="end">
          ${step}
        </text>
      `;
    })
    .join("");

  const slotW = plotW / points.length;
  const gap = Math.min(6, Math.max(1.5, slotW * 0.24));
  const barW = Math.max(2, slotW - gap);
  const labelInterval = Math.max(1, Math.ceil(points.length / 8));

  const bars = points
    .map((point, index) => {
      const barH = point.count > 0 ? Math.max(3, (point.count / yMax) * plotH) : 0;
      const x = padLeft + index * slotW + gap / 2;
      const y = padTop + plotH - barH;
      const fill = index === 0 && firstBarColor ? firstBarColor : barColor;
      const showLabel =
        index === 0 || index === points.length - 1 || index % labelInterval === 0;
      const label = showLabel
        ? `<text x="${(x + barW / 2).toFixed(1)}" y="${height - 10}" class="chart-axis-text" text-anchor="middle">${formatShortDay(point.day)}</text>`
        : "";

      return `
        <g class="chart-bar-group" data-day="${escapeHtml(point.day)}" data-count="${point.count}">
          <rect
            x="${(padLeft + index * slotW).toFixed(1)}"
            y="${padTop}"
            width="${slotW.toFixed(1)}"
            height="${plotH}"
            fill="transparent"
          />
          <rect
            class="chart-bar"
            x="${x.toFixed(1)}"
            y="${y.toFixed(1)}"
            width="${barW.toFixed(1)}"
            height="${barH.toFixed(1)}"
            rx="${Math.min(4, barW / 2).toFixed(1)}"
            fill="${fill}"
          >
            <title>${escapeHtml(formatShortDay(point.day))}: ${point.count} ${escapeHtml(unitLabel)}</title>
          </rect>
          ${label}
        </g>
      `;
    })
    .join("");

  container.innerHTML = `
    <div class="chart-hover-bar">
      <span class="chart-hover-readout">Наведите на столбец для подробностей</span>
    </div>
    <svg class="chart-svg" viewBox="0 0 ${width} ${height}" role="img" aria-label="Столбчатая диаграмма">
      ${gridLines}
      ${bars}
    </svg>
  `;

  const readout = container.querySelector(".chart-hover-readout");
  container.querySelectorAll(".chart-bar-group").forEach((group) => {
    group.addEventListener("mouseenter", () => {
      if (readout) {
        const day = formatShortDay(group.dataset.day || "");
        const count = group.dataset.count || "0";
        readout.textContent = `${day}: ${count} ${unitLabel}`;
      }
    });
  });
}

export function renderRatingBars(container, ratings) {
  const items = [
    { label: "Again", count: ratings.again, color: "var(--again)" },
    { label: "Hard", count: ratings.hard, color: "var(--hard)" },
    { label: "Good", count: ratings.good, color: "var(--good)" },
    { label: "Easy", count: ratings.easy, color: "var(--easy)" },
  ];
  const total = items.reduce((sum, item) => sum + item.count, 0);

  if (total === 0) {
    container.innerHTML =
      '<p class="chart-empty">За выбранный период оценок ещё нет.</p>';
    return;
  }

  container.innerHTML = `
    <div class="hbar-list">
      ${items
        .map((item) => {
          const pct = Math.round((item.count / total) * 100);
          return `
            <div class="hbar-row">
              <div class="hbar-row__head">
                <span class="hbar-row__label" style="color: ${item.color}">${item.label}</span>
                <span class="hbar-row__value">${item.count} (${pct}%)</span>
              </div>
              <div class="hbar-track">
                <div class="hbar-fill" style="width: ${pct}%; background: ${item.color}"></div>
              </div>
            </div>
          `;
        })
        .join("")}
    </div>
  `;
}

export function renderDonutChart(container, maturity) {
  const segments = [
    { label: "Новые", count: maturity.new, color: "#94a3b8" },
    { label: "Изучение", count: maturity.learning, color: "var(--easy)" },
    { label: "Молодые (< 21 дн)", count: maturity.young, color: "var(--primary)" },
    { label: "Зрелые (≥ 21 дн)", count: maturity.mature, color: "var(--good)" },
    { label: "Переобучение", count: maturity.relearning, color: "var(--hard)" },
  ];

  const total = segments.reduce((sum, seg) => sum + seg.count, 0);
  if (total === 0) {
    container.innerHTML = '<p class="chart-empty">Карточек пока нет.</p>';
    return;
  }

  const radius = 58;
  const circumference = 2 * Math.PI * radius;
  let accumulated = 0;

  const arcs = segments
    .filter((seg) => seg.count > 0)
    .map((seg) => {
      const length = (seg.count / total) * circumference;
      const offset = -accumulated;
      accumulated += length;
      return `
        <circle
          cx="80"
          cy="80"
          r="${radius}"
          fill="none"
          stroke="${seg.color}"
          stroke-width="22"
          stroke-dasharray="${length.toFixed(2)} ${(circumference - length).toFixed(2)}"
          stroke-dashoffset="${offset.toFixed(2)}"
          transform="rotate(-90 80 80)"
        >
          <title>${escapeHtml(seg.label)}: ${seg.count}</title>
        </circle>
      `;
    })
    .join("");

  const legend = segments
    .map((seg) => {
      const pct = Math.round((seg.count / total) * 100);
      return `
        <div class="donut-legend__row">
          <span class="donut-legend__dot" style="background: ${seg.color}"></span>
          <span class="donut-legend__label">${escapeHtml(seg.label)}</span>
          <span class="donut-legend__val">${seg.count} (${pct}%)</span>
        </div>
      `;
    })
    .join("");

  container.innerHTML = `
    <div class="donut-wrap">
      <svg class="donut-svg" viewBox="0 0 160 160" role="img" aria-label="Состояния карточек">
        <circle cx="80" cy="80" r="${radius}" fill="none" stroke="var(--surface-subtle)" stroke-width="22" />
        ${arcs}
        <text x="80" y="76" class="donut-center-value" text-anchor="middle">${total}</text>
        <text x="80" y="95" class="donut-center-label" text-anchor="middle">карточек</text>
      </svg>
      <div class="donut-legend">${legend}</div>
    </div>
  `;
}
