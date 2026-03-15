# Buying Assistant

FastAPI backend plus a plain HTML, CSS, and JavaScript frontend for comparing product listings from free public product APIs and turning them into two explainable outputs:

- `Best Overall`
- `Best Price`

## Stack

- FastAPI for APIs and static file hosting
- Plain HTML/CSS/JS for the browser UI
- Free public product APIs behind an isolated provider adapter
- Deterministic scoring for price, offers, and trust
- Optional OpenAI-backed explanation generation with a deterministic fallback

## Project layout

- `backend/` FastAPI app, catalog providers, scoring, explanations, and in-memory storage
- `static/` frontend assets
- `tests/` Python test coverage for mock catalog and ranking logic

## Run

1. Create a virtual environment and install dependencies from `requirements.txt`.
2. Copy `.env.example` to `.env`.
3. Start the app:

```bash
uvicorn backend.main:app --reload
```

Or run it directly:

```bash
python backend/main.py
```

4. Open `http://127.0.0.1:8000`.

## Notes

- Default `CATALOG_PROVIDER_MODE=auto` uses the live free APIs first.
- Set `CATALOG_PROVIDER_MODE=mock` or enable the mock checkbox in the UI to explore the product flow without network calls.
- Live mode uses DummyJSON and Fake Store API as free product sources.
- Comparison history is kept in memory for this MVP, so it resets when the server restarts.
- You can add or clear the optional OpenAI key from the UI. It is kept in memory for the current app session and is used only for explanation text.
- OpenAI explanations are used only when an env key or UI-saved key is available. Otherwise the server returns deterministic fallback explanations.
