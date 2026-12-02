/** Theme manager, toasts, modals, and formatting utilities. */

const THEME_KEY = "sr-theme";

export const STATE_LABELS = {
  learning: "Изучение",
  review: "Повторение",
  relearning: "Переобучение",
};

export const RATING_LABELS = {
  1: "Again",
  2: "Hard",
  3: "Good",
  4: "Easy",
};

export function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function formatDateTime(isoString) {
  if (!isoString) {
    return "—";
  }
  const date = new Date(isoString);
  return new Intl.DateTimeFormat("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

export function formatDueStatus(isoString) {
  const due = new Date(isoString);
  const diffMs = due.getTime() - Date.now();
  if (diffMs <= 0) {
    return "К повторению сейчас";
  }
  const minutes = Math.round(diffMs / 60000);
  if (minutes < 60) {
    return `Через ${minutes} мин`;
  }
  const hours = Math.round(minutes / 60);
  if (hours < 48) {
    return `Через ${hours} ч`;
  }
  const days = Math.round(hours / 24);
  return `Через ${days} дн`;
}

export function formatDuration(ms) {
  if (ms === null || ms === undefined) {
    return "—";
  }
  const seconds = (ms / 1000).toFixed(1);
  return `${seconds} с`;
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  const iconEl = document.getElementById("theme-icon");
  if (iconEl) {
    iconEl.textContent = theme === "dark" ? "☀️" : "🌙";
  }
  const lightCss = document.getElementById("hljs-light");
  const darkCss = document.getElementById("hljs-dark");
  if (lightCss && darkCss) {
    lightCss.disabled = theme === "dark";
    darkCss.disabled = theme !== "dark";
  }
}

export function initTheme() {
  const saved = localStorage.getItem(THEME_KEY);
  const prefersDark = window.matchMedia?.("(prefers-color-scheme: dark)").matches;
  const initial = saved || (prefersDark ? "dark" : "light");
  applyTheme(initial);

  const toggleBtn = document.getElementById("theme-toggle");
  if (toggleBtn) {
    toggleBtn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") || "light";
      const next = current === "dark" ? "light" : "dark";
      localStorage.setItem(THEME_KEY, next);
      applyTheme(next);
    });
  }
}

export function showToast(message, variant = "default") {
  const root = document.getElementById("toast-root");
  if (!root) {
    return;
  }
  const toast = document.createElement("div");
  toast.className = `toast ${variant !== "default" ? `toast--${variant}` : ""}`;
  toast.textContent = message;
  root.appendChild(toast);

  window.setTimeout(() => {
    toast.remove();
  }, 3500);
}

let activeModalCleanup = null;

export function closeModal() {
  const root = document.getElementById("modal-root");
  if (!root) {
    return;
  }
  root.hidden = true;
  root.innerHTML = "";
  if (activeModalCleanup) {
    activeModalCleanup();
    activeModalCleanup = null;
  }
}

export function openModal({ title, bodyEl, footerEl }) {
  closeModal();
  const root = document.getElementById("modal-root");
  if (!root) {
    return;
  }

  const dialog = document.createElement("div");
  dialog.className = "modal";
  dialog.setAttribute("role", "dialog");
  dialog.setAttribute("aria-modal", "true");

  const header = document.createElement("div");
  header.className = "modal__header";
  header.innerHTML = `<h2 class="modal__title">${escapeHtml(title)}</h2>`;

  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "btn btn--ghost btn--icon";
  closeBtn.textContent = "✕";
  closeBtn.setAttribute("aria-label", "Закрыть");
  closeBtn.addEventListener("click", closeModal);
  header.appendChild(closeBtn);

  dialog.appendChild(header);
  dialog.appendChild(bodyEl);
  if (footerEl) {
    dialog.appendChild(footerEl);
  }

  root.innerHTML = "";
  root.appendChild(dialog);
  root.hidden = false;

  const onKeyDown = (event) => {
    if (event.key === "Escape") {
      closeModal();
    }
  };
  const onBackdrop = (event) => {
    if (event.target === root) {
      closeModal();
    }
  };

  document.addEventListener("keydown", onKeyDown);
  root.addEventListener("click", onBackdrop);
  activeModalCleanup = () => {
    document.removeEventListener("keydown", onKeyDown);
    root.removeEventListener("click", onBackdrop);
  };
}

export function confirmModal({
  title,
  message,
  confirmText = "Подтвердить",
  danger = false,
}) {
  return new Promise((resolve) => {
    const body = document.createElement("p");
    body.style.margin = "0";
    body.textContent = message;

    const footer = document.createElement("div");
    footer.className = "modal__footer";

    const cancelBtn = document.createElement("button");
    cancelBtn.type = "button";
    cancelBtn.className = "btn";
    cancelBtn.textContent = "Отмена";
    cancelBtn.addEventListener("click", () => {
      closeModal();
      resolve(false);
    });

    const okBtn = document.createElement("button");
    okBtn.type = "button";
    okBtn.className = `btn ${danger ? "btn--danger" : "btn--primary"}`;
    okBtn.textContent = confirmText;
    okBtn.addEventListener("click", () => {
      closeModal();
      resolve(true);
    });

    footer.append(cancelBtn, okBtn);
    openModal({ title, bodyEl: body, footerEl: footer });
  });
}
