AI-assisted triage for elderly welfare reports. A coordinator (town council, neighbour, volunteer) submits an unstructured observation; Qwen extracts the resident, address, concerns and a 1-10 urgency score, and the dashboard ranks cases for human follow-up.



Never commit `.env` or paste real keys into `.env.example`.

## Safeguards

- Only free-text welfare observations are stored - no NRIC or financial details.
- AI output is normalised and clamped (score 1-10, max 5 concerns) before saving.
- Human review is required for every dispatch decision (human-in-the-loop).
- Secrets live in `.env`, which is git-ignored.

### Switch to PostgreSQL

Set `DATABASE_URL` in `.env`:

```
DATABASE_URL=postgresql://postgres:password@localhost:5432/eldercare_db
```

Then restart. Tables are created automatically via `db.create_all()`.

## Project structure

```
app.py              Flask routes: dashboard, reports, cases, settings, submit, status updates
ai.py               Qwen prompt + strict JSON parsing/validation, heuristic fallback
models.py           SQLAlchemy Report model
seed.py             Demo reports inserted when the DB is empty
templates/          base layout, dashboard, reports, cases, settings
static/css/         Bootstrap 5 theme overrides
static/js/          Modal submission, AI result rendering, status actions
```

## Routes

| Route | Purpose |
| --- | --- |
| `GET /` | Dashboard with urgency summary and recent reports |
| `GET /reports?filter=all\|critical\|urgent\|low\|active\|resolved` | Filterable report list |
| `GET /cases` | Active cases, highest urgency first |
| `GET /settings` | AI/database diagnostics |
| `POST /submit_report` | Analyse free text with Qwen, save the report |
| `POST /reports/<id>/status` | Update case status (Pending Review / Assigned / Resolved) |
| `GET /api/test_ai` | DashScope connectivity test |

## Resetting the demo

Delete `instance/eldercare.db` and restart to re-seed the sample reports.

