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

function formatDayOffset(days) {
  if (days < 1) {
    return `${Math.round(days * 24)} ч`;
  }
  return `${days.toFixed(days >= 10 ? 0 : 1)} дн`;
}

export function renderForgettingCurve(container, curve) {
  const rText =
    curve.current_retrievability === null
      ? "—"
      : `${(curve.current_retrievability * 100).toFixed(1)}%`;
  const sText = curve.stability === null ? "—" : `${curve.stability.toFixed(1)} дн`;
  const dText = curve.difficulty === null ? "—" : `${curve.difficulty.toFixed(1)} / 10`;

  const metricsHtml = `
    <div class="dsr-grid">
      <div class="dsr-pill">
        <span class="dsr-pill__label">Вероятность сейчас (R)</span>
        <span class="dsr-pill__value dsr-pill__value--accent">${escapeHtml(rText)}</span>
      </div>
      <div class="dsr-pill">
        <span class="dsr-pill__label">Стабильность (S)</span>
        <span class="dsr-pill__value">${escapeHtml(sText)}</span>
      </div>
      <div class="dsr-pill">
        <span class="dsr-pill__label">Сложность (D)</span>
        <span class="dsr-pill__value">${escapeHtml(dText)}</span>
      </div>
    </div>
  `;

  if (!curve.points || curve.points.length < 2 || curve.horizon_days <= 0) {
    container.innerHTML = `
      ${metricsHtml}
      <p class="chart-empty">
        Кривая забывания появится после первого повторения карточки.
      </p>
    `;
    return;
  }

  const width = 600;
  const height = 220;
  const padLeft = 44;
  const padRight = 18;
  const padTop = 20;
  const padBottom = 32;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const minPointR = Math.min(...curve.points.map((pt) => pt.retrievability));
  const yMin = Math.min(0.5, Math.max(0, Math.floor((minPointR - 0.08) * 10) / 10));
  const ySpan = 1 - yMin;

  const xOf = (dayOffset) =>
    padLeft + Math.min(1, Math.max(0, dayOffset / curve.horizon_days)) * plotW;
  const yOf = (recall) =>
    padTop + ((1 - Math.min(1, Math.max(yMin, recall))) / ySpan) * plotH;

  const coords = curve.points.map((pt) => ({
    x: xOf(pt.day_offset),
    y: yOf(pt.retrievability),
    dayOffset: pt.day_offset,
    recall: pt.retrievability,
  }));

  const linePoints = coords
    .map((pt) => `${pt.x.toFixed(1)},${pt.y.toFixed(1)}`)
    .join(" ");
  const baselineY = (padTop + plotH).toFixed(1);
  const areaPoints = `${coords[0].x.toFixed(1)},${baselineY} ${linePoints} ${coords[coords.length - 1].x.toFixed(1)},${baselineY}`;

  const yTicks = [yMin, (yMin + 1) / 2, 1];
  const gridHtml = yTicks
    .map((tick) => {
      const y = yOf(tick).toFixed(1);
      return `
        <line x1="${padLeft}" y1="${y}" x2="${width - padRight}" y2="${y}" class="chart-grid-line" />
        <text x="${padLeft - 8}" y="${(Number(y) + 4).toFixed(1)}" class="chart-axis-text" text-anchor="end">
          ${Math.round(tick * 100)}%
        </text>
      `;
    })
    .join("");

  const xTicks = [0, 0.25, 0.5, 0.75, 1];
  const xLabelsHtml = xTicks
    .map((ratio) => {
      const dayVal = ratio * curve.horizon_days;
      const x = xOf(dayVal).toFixed(1);
      return `<text x="${x}" y="${height - 10}" class="chart-axis-text" text-anchor="middle">${escapeHtml(formatDayOffset(dayVal))}</text>`;
    })
    .join("");

  const targetY = yOf(curve.desired_retention).toFixed(1);
  const targetPct = Math.round(curve.desired_retention * 100);
  const targetLineHtml = `
    <line
      x1="${padLeft}" y1="${targetY}"
      x2="${width - padRight}" y2="${targetY}"
      class="curve-target-line"
    />
    <text x="${width - padRight - 2}" y="${(Number(targetY) - 5).toFixed(1)}" class="curve-target-label" text-anchor="end">
      Цель ${targetPct}%
    </text>
  `;

  let dueMarkerHtml = "";
  if (curve.due_offset_days !== null) {
    const dueX = xOf(curve.due_offset_days).toFixed(1);
    const dueY = yOf(curve.desired_retention).toFixed(1);
    dueMarkerHtml = `
      <line x1="${dueX}" y1="${padTop}" x2="${dueX}" y2="${baselineY}" class="curve-due-line" />
      <circle cx="${dueX}" cy="${dueY}" r="4.5" class="curve-due-dot">
        <title>Повтор: +${escapeHtml(formatDayOffset(curve.due_offset_days))}</title>
      </circle>
    `;
  }

  let nowMarkerHtml = "";
  if (curve.elapsed_days !== null && curve.current_retrievability !== null) {
    const nowX = xOf(curve.elapsed_days).toFixed(1);
    const nowY = yOf(curve.current_retrievability).toFixed(1);
    nowMarkerHtml = `
      <line x1="${nowX}" y1="${padTop}" x2="${nowX}" y2="${baselineY}" class="curve-now-line" />
      <circle cx="${nowX}" cy="${nowY}" r="5.5" class="curve-now-dot">
        <title>Сейчас: ${(curve.current_retrievability * 100).toFixed(1)}%</title>
      </circle>
    `;
  }

  const slotW = plotW / coords.length;
  const hitZones = coords
    .map(
      (pt) => `
        <rect
          class="curve-hit"
          x="${(pt.x - slotW / 2).toFixed(1)}"
          y="${padTop}"
          width="${slotW.toFixed(1)}"
          height="${plotH}"
          fill="transparent"
          data-day="${pt.dayOffset}"
          data-recall="${(pt.recall * 100).toFixed(1)}"
        />
      `,
    )
    .join("");

  container.innerHTML = `
    ${metricsHtml}
    <div class="curve-legend-row">
      <div class="curve-legend">
        <span><i class="curve-swatch curve-swatch--now"></i>Сейчас</span>
        <span><i class="curve-swatch curve-swatch--due"></i>Следующий повтор</span>
        <span><i class="curve-swatch curve-swatch--target"></i>Цель (${targetPct}%)</span>
      </div>
      <span class="chart-hover-readout" id="curve-readout">Наведите на график</span>
    </div>
    <svg class="chart-svg" viewBox="0 0 ${width} ${height}" role="img" aria-label="Кривая забывания FSRS">
      ${gridHtml}
      ${xLabelsHtml}
      <polygon points="${areaPoints}" class="curve-area" />
      <polyline points="${linePoints}" class="curve-line" />
      ${targetLineHtml}
      ${dueMarkerHtml}
      ${nowMarkerHtml}
      ${hitZones}
    </svg>
  `;

  const readout = container.querySelector("#curve-readout");
  container.querySelectorAll(".curve-hit").forEach((zone) => {
    zone.addEventListener("mouseenter", () => {
      if (readout) {
        const dayOffset = Number(zone.dataset.day || 0);
        const recallPct = zone.dataset.recall || "0";
        readout.textContent = `+${formatDayOffset(dayOffset)} · R = ${recallPct}%`;
      }
    });
  });
}
