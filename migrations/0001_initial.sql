-- Initial schema for decks, cards (with FSRS scheduling state), and review logs.

CREATE TABLE decks (
    id UUID PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE cards (
    id UUID PRIMARY KEY,
    deck_id UUID NOT NULL REFERENCES decks (id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    file_path TEXT NOT NULL UNIQUE,
    tags TEXT[] NOT NULL DEFAULT '{}',
    state TEXT NOT NULL CHECK (state IN ('learning', 'review', 'relearning')),
    step SMALLINT,
    stability DOUBLE PRECISION,
    difficulty DOUBLE PRECISION,
    due_at TIMESTAMPTZ NOT NULL,
    last_review_at TIMESTAMPTZ,
    reps INTEGER NOT NULL DEFAULT 0 CHECK (reps >= 0),
    lapses INTEGER NOT NULL DEFAULT 0 CHECK (lapses >= 0),
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE review_logs (
    id UUID PRIMARY KEY,
    card_id UUID NOT NULL REFERENCES cards (id) ON DELETE CASCADE,
    rating SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 4),
    reviewed_at TIMESTAMPTZ NOT NULL,
    state_before TEXT NOT NULL CHECK (state_before IN ('learning', 'review', 'relearning')),
    stability_before DOUBLE PRECISION,
    difficulty_before DOUBLE PRECISION,
    scheduled_days INTEGER NOT NULL CHECK (scheduled_days >= 0),
    review_duration_ms INTEGER CHECK (review_duration_ms IS NULL OR review_duration_ms >= 0)
);

CREATE INDEX idx_cards_deck_due ON cards (deck_id, due_at);
CREATE INDEX idx_cards_tags_gin ON cards USING GIN (tags);
CREATE INDEX idx_cards_name ON cards (name);
CREATE INDEX idx_review_logs_card_reviewed ON review_logs (card_id, reviewed_at DESC);
