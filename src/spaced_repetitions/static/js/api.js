/** Thin fetch wrapper for the Spaced Repetitions REST API. */

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  let body = options.body;

  if (body !== undefined && typeof body !== "string") {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }

  const response = await fetch(path, {
    method: options.method || "GET",
    headers,
    body,
  });

  if (response.status === 204) {
    return null;
  }

  const isJson = (response.headers.get("content-type") || "").includes(
    "application/json",
  );
  const payload = isJson ? await response.json() : await response.text();

  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && payload.detail
        ? formatDetail(payload.detail)
        : `HTTP ${response.status}`;
    throw new ApiError(response.status, detail);
  }

  return payload;
}

function formatDetail(detail) {
  if (typeof detail === "string") {
    return detail;
  }
  if (Array.isArray(detail)) {
    return detail.map((item) => item.msg || JSON.stringify(item)).join("; ");
  }
  return JSON.stringify(detail);
}

export const api = {
  // Decks
  listDecks: () => request("/api/decks"),
  getDeck: (deckId) => request(`/api/decks/${deckId}`),
  createDeck: (data) => request("/api/decks", { method: "POST", body: data }),
  updateDeck: (deckId, data) =>
    request(`/api/decks/${deckId}`, { method: "PATCH", body: data }),
  deleteDeck: (deckId) => request(`/api/decks/${deckId}`, { method: "DELETE" }),

  // Cards
  listCards: (filters = {}) => {
    const params = new URLSearchParams();
    for (const [key, val] of Object.entries(filters)) {
      if (val !== undefined && val !== null && String(val).trim() !== "") {
        params.set(key, String(val).trim());
      }
    }
    const qs = params.toString();
    return request(qs ? `/api/cards?${qs}` : "/api/cards");
  },
  listDeckCards: (deckId) => request(`/api/decks/${deckId}/cards`),
  getCard: (cardId) => request(`/api/cards/${cardId}`),
  createCard: (data) => request("/api/cards", { method: "POST", body: data }),
  updateCard: (cardId, data) =>
    request(`/api/cards/${cardId}`, { method: "PATCH", body: data }),
  deleteCard: (cardId) => request(`/api/cards/${cardId}`, { method: "DELETE" }),

  // FSRS Review
  getNextCard: (deckId) => request(`/api/decks/${deckId}/cards/next`),
  reviewCard: (cardId, rating, reviewDurationMs = null) =>
    request(`/api/cards/${cardId}/review`, {
      method: "POST",
      body: {
        rating,
        review_duration_ms: reviewDurationMs,
      },
    }),
  getReviewHistory: (cardId) => request(`/api/cards/${cardId}/reviews`),
  getForgettingCurve: (cardId, points = 40) =>
    request(`/api/cards/${cardId}/forgetting-curve?points=${points}`),

  // Statistics
  getStats: ({ deckId = null, days = 30, forecastDays = 14 } = {}) => {
    const params = new URLSearchParams();
    if (deckId) {
      params.set("deck_id", deckId);
    }
    params.set("days", String(days));
    params.set("forecast_days", String(forecastDays));
    return request(`/api/stats?${params.toString()}`);
  },
};
