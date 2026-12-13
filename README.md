# ElderCare Connect

AI-assisted triage for elderly welfare reports. A coordinator (town council, neighbour, volunteer) submits an unstructured observation; Qwen extracts the resident, address, concerns and a 1-10 urgency score, and the dashboard ranks cases for human follow-up.

Built with Flask, SQLAlchemy, Bootstrap 5 and the DashScope (`qwen-plus`) API.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows (bash: source .venv/Scripts/activate)
pip install -r requirements.txt

copy .env.example .env        # then paste your DASHSCOPE_API_KEY
python app.py
```

Open http://localhost:5000. The app seeds demo cases on first run, and works without an API key by falling back to a local heuristic extractor (clearly labelled "Demo mode" in the UI).

### Enable Qwen

1. Sign in to the [Model Studio console](https://modelstudio.alibabacloud.com/) with the **primary Alibaba Cloud account** (RAM users and some reseller accounts cannot activate the service) and select the region where you created the key, e.g. **Singapore**.
2. Complete account verification if prompted, then accept the service agreement to activate Model Studio. If no agreement appears, the service is already activated.
3. On the API Key page, create a key in the **Default workspace** with **All** permissions. The full key is shown only once.
4. Set the key and the matching regional endpoint in `.env`:

   ```
   DASHSCOPE_API_KEY=sk-...
   # Singapore / international
   DASHSCOPE_BASE_URL=https://dashscope-intl.aliyuncs.com/api/v1
   ```

   For China mainland keys, use `https://dashscope.aliyuncs.com/api/v1` or leave `DASHSCOPE_BASE_URL` unset.
5. Restart the app. Sidebar status flips to "Qwen AI connected"; Settings shows the endpoint and has a connection test.

| Error | Meaning | Fix |
| --- | --- | --- |
| 401 Invalid API-key | Key and endpoint are from different regions, or the key is wrong | Match `DASHSCOPE_BASE_URL` to the key's region |
| 403 Access to model denied | Model Studio is not activated, or the key's workspace lacks model access | Activate Model Studio with the primary account and use a Default-workspace key |
| 429 | Rate/free quota exhausted | Wait, reduce usage, or top up billing |

Never commit `.env` or paste real keys into `.env.example`.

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

## Known limitations / next steps

- No authentication or per-org scoping yet - add Flask-Login before multi-tenant use.
- No CSRF protection on the JSON status endpoint (demo scope); add Flask-WTF/CSRF for production.
- No maps/geocoding; addresses are stored as free text.
- Add pagination and audit logs once report volume grows.
