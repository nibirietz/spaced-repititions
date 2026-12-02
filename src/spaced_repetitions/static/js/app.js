/** Frontend entry point and hash-based SPA router. */

import { initTheme } from "./ui.js";
import { renderCardsView } from "./views/cards.js";
import { renderDecksView } from "./views/decks.js";
import { renderEditorView } from "./views/editor.js";
import { renderReviewView } from "./views/review.js";
import { renderStatsView } from "./views/stats.js";

let currentCleanup = null;

function setActiveNav(section) {
  document.querySelectorAll("[data-nav]").forEach((el) => {
    el.classList.toggle("nav__link--active", el.dataset.nav === section);
  });
}

function parseRoute() {
  const rawHash = window.location.hash || "#/decks";
  const cleaned = rawHash.startsWith("#") ? rawHash.slice(1) : rawHash;
  const [pathPart, queryPart] = cleaned.split("?");
  const segments = pathPart.split("/").filter(Boolean);
  const query = new URLSearchParams(queryPart || "");
  return { segments, query };
}

async function route() {
  if (currentCleanup) {
    currentCleanup();
    currentCleanup = null;
  }

  const root = document.getElementById("app");
  if (!root) {
    return;
  }

  const { segments, query } = parseRoute();

  // #/review/:deckId
  if (segments[0] === "review" && segments[1]) {
    setActiveNav("decks");
    currentCleanup = await renderReviewView(root, { deckId: segments[1] });
    return;
  }

  // #/decks/:deckId
  if (segments[0] === "decks" && segments[1]) {
    setActiveNav("cards");
    currentCleanup = await renderCardsView(root, { deckId: segments[1] });
    return;
  }

  // #/cards/new
  if (segments[0] === "cards" && segments[1] === "new") {
    setActiveNav("cards");
    currentCleanup = await renderEditorView(root, {
      preselectedDeckId: query.get("deck"),
    });
    return;
  }

  // #/cards/:cardId/edit
  if (segments[0] === "cards" && segments[1] && segments[2] === "edit") {
    setActiveNav("cards");
    currentCleanup = await renderEditorView(root, { cardId: segments[1] });
    return;
  }

  // #/cards
  if (segments[0] === "cards") {
    setActiveNav("cards");
    currentCleanup = await renderCardsView(root);
    return;
  }

  // #/stats
  if (segments[0] === "stats") {
    setActiveNav("stats");
    currentCleanup = await renderStatsView(root);
    return;
  }

  // Default: #/decks
  setActiveNav("decks");
  currentCleanup = await renderDecksView(root);
}

initTheme();
window.addEventListener("hashchange", route);
route();
