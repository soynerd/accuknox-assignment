# AccuKnox Django Trainee Assignment

A minimal, production-style Django 5.2 project solving both sections of the AccuKnox Django Trainee assessment (`Questions - Django .pdf`):

1. **Topic 1 — Django Signals:** Live, repeatable database-backed proofs answering Questions 1, 2, and 3 (synchrony, threading, and database transactions) via HTML UI, CSRF-protected JSON APIs, Django Admin, and a CLI management command.
2. **Topic 2 — Custom Classes in Python:** A validated, reusable iterable `Rectangle` class integrated into the Django project with an interactive HTML page and JSON API.

---

## Assignment Answers Summary

| Topic | Question | Answer | Evidence |
| --- | --- | --- | --- |
| Django Signals | Q1: Executed synchronously or asynchronously by default? | **Synchronously** | `SyncSignalRun.save()` blocks until `post_save` completes; monotonic timestamps prove `caller_start <= receiver_start < receiver_end <= caller_end` and elapsed time covers the receiver delay. |
| Django Signals | Q2: Run in the same thread as the caller? | **Yes, same thread** | `ThreadSignalRun` and `ThreadSignalLog` capture identical thread name, `threading.get_ident()`, and `threading.get_native_id()`. Also tested on a separate worker thread. |
| Django Signals | Q3: Run in the same database transaction as the caller by default? | **Yes, same transaction** | Inside `transaction.atomic()`, `post_save` creates `TransactionAuditLog` with `connection.in_atomic_block == True`. Raising an error rolls back **both** `TransactionRecord` and `TransactionAuditLog` together. |
| Custom Classes | `Rectangle` initialized with `length: int`, `width: int`, iterable yielding length then width | Implemented | `Rectangle(10, 5)` iterates as `{'length': 10}` then `{'width': 5}` using a fresh generator on every pass (reusable across multiple loops). |

> **Note on Q3 (Autocommit vs. `transaction.atomic()`):** By default, Django operates in autocommit mode, where each individual query is its own transaction. When the caller runs inside `transaction.atomic()` (or with `ATOMIC_REQUESTS = True`), `post_save` receivers run in that exact same transaction. To defer side effects until after commit, use `transaction.on_commit()`.
>
> **Note on `Rectangle` PDF typo:** Page 2 of `Questions - Django .pdf` prints `{'length': <VALUE_OF_LENGTH>}` followed by `{width: <VALUE_OF_WIDTH>}` (omitting quotes around `width`). This implementation yields valid Python dicts using the string key `'width'`.

---

## Technology Stack

- **Language:** Python 3.12+
- **Framework:** Django 5.2 LTS (`Django==5.2.20`)
- **Database:** SQLite (`db.sqlite3`)
- **Frontend:** Django templates + vanilla responsive CSS (no external CDN dependencies)
- **API:** Standard Django `JsonResponse` endpoints (CSRF-protected, strict input validation)

---

## Project Structure

```text
AccuKnox/
├── Questions - Django .pdf          # Original assignment document
├── manage.py
├── requirements.txt                 # Pinned dependencies (Django 5.2.20)
├── .env.example                     # Environment variable template
├── .gitignore
├── accuknox_assignment/             # Project configuration
│   ├── settings.py                  # Environment-driven settings and security headers
│   ├── urls.py                      # Root URL routing
│   ├── wsgi.py
│   └── asgi.py
├── signals_demo/                    # Topic 1: Django Signals proofs (Q1–Q3)
│   ├── models.py                    # Sync/Thread/Transaction models + CheckConstraint
│   ├── signals.py                   # post_save receivers (loaded in apps.py ready())
│   ├── services.py                  # Shared proof runners & serializers
│   ├── forms.py                     # Validated HTML forms
│   ├── views.py                     # HTML views (PRG pattern) & JSON API endpoints
│   ├── urls.py / api_urls.py
│   ├── admin.py                     # Django Admin registration (read-only logs)
│   ├── management/commands/
│   │   └── run_assignment_demos.py  # One-command CLI proof runner
│   ├── migrations/
│   └── tests.py                     # Unit, worker-thread, TransactionTestCase, API, CSRF tests
├── rectangle_demo/                  # Topic 2: Custom Rectangle class
│   ├── rectangle.py                 # Rectangle class with type/value validation & __iter__
│   ├── forms.py
│   ├── views.py
│   ├── urls.py / api_urls.py
│   └── tests.py
├── templates/                       # Clean, responsive HTML templates + 404/500 pages
└── static/css/styles.css            # Minimal neutral stylesheet
```

---

## Installation & Setup

### 1. Create and activate a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

On Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Environment configuration

For local development, the app runs out of the box with `DJANGO_DEBUG=True` and generates an ephemeral `SECRET_KEY` if `DJANGO_SECRET_KEY` is unset.

For persistent sessions across reloads or non-debug environments, copy `.env.example` and export the variables in your shell:

```bash
cp .env.example .env
# Edit .env with a generated DJANGO_SECRET_KEY, then:
set -a && source .env && set +a
```

Key environment variables:

| Variable | Default | Description |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Ephemeral in `DEBUG=True`; **required** in `DEBUG=False` | Django cryptographic signing key. |
| `DJANGO_DEBUG` | `True` | Set to `False` outside local development. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated hostnames. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | *(empty)* | Optional comma-separated trusted origins for CSRF. |
| `DJANGO_SECURE_SSL_REDIRECT` | `False` | Enable only behind HTTPS. |
| `DJANGO_SECURE_COOKIES` | `False` | Sets `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE`. |
| `DJANGO_SECURE_HSTS_SECONDS` | `0` | HSTS max-age in seconds (e.g., `31536000` in production). |

### 4. Database setup

```bash
python manage.py migrate
```

Optional — create a staff superuser to inspect models in Django Admin (`/admin/`):

```bash
python manage.py createsuperuser
```

---

## Running the Application

### Start the web server

```bash
python manage.py runserver
```

Visit [http://127.0.0.1:8000/](http://127.0.0.1:8000/):

- `/` — Assignment overview dashboard
- `/signals/sync/` — Question 1 (Synchronous execution proof)
- `/signals/thread/` — Question 2 (Same thread proof)
- `/signals/transaction/` — Question 3 (Same database transaction proof)
- `/rectangle/` — Topic 2 (`Rectangle` class interactive demo)
- `/admin/` — Django Admin (staff-authenticated)

### Run all four proofs from the command line

```bash
python manage.py run_assignment_demos
```

Optional flags:

```bash
python manage.py run_assignment_demos --delay-ms 300 --length 10 --width 5
```

---

## JSON API Documentation

All `POST` API endpoints require a valid CSRF token (`X-CSRFToken` header matching the `csrftoken` cookie). Missing CSRF tokens return HTTP `403`. Invalid JSON, wrong types, missing fields, or out-of-range values return HTTP `400`. Unsupported HTTP methods return HTTP `405`.

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health/` | Liveness check (`{"status": "ok"}`). |
| `GET` | `/api/signals/sync/` | List up to 20 recent Question 1 runs. |
| `POST` | `/api/signals/sync/` | Run Question 1 proof. Body: `{"name": "Sync test", "delay_ms": 200}` (`delay_ms`: integer `50`–`3000`). Returns `201`. |
| `GET` | `/api/signals/thread/` | List up to 20 recent Question 2 runs. |
| `POST` | `/api/signals/thread/` | Run Question 2 proof. Body: `{"name": "Thread test"}`. Returns `201`. |
| `GET` | `/api/signals/transaction/` | Return live SQLite row counts for `TransactionRecord` and `TransactionAuditLog`. |
| `POST` | `/api/signals/transaction/` | Run Question 3 proof. Body: `{"label": "Tx test", "simulate_error": true}` (`simulate_error` defaults to `true`). Returns `200`. |
| `POST` | `/api/rectangle/iterate/` | Instantiate and iterate `Rectangle`. Body: `{"length": 10, "width": 5}` (positive integers). Returns `200`. |

Example `POST /api/rectangle/iterate/` response:

```json
{
  "repr": "Rectangle(length=10, width=5)",
  "length": 10,
  "width": 5,
  "items": [{"length": 10}, {"width": 5}],
  "formatted_items": ["{'length': 10}", "{'width': 5}"],
  "second_pass_items": [{"length": 10}, {"width": 5}],
  "reusable": true
}
```

---

## Testing & Validation

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py test -v 2
```

Test coverage includes:
- Question 1 monotonic timestamp ordering, elapsed duration vs. configured delay, direct ORM creation, non-retriggering updates, form validation, and SQLite `CheckConstraint`.
- Question 2 thread identity matching on both the main thread and a dedicated worker thread (`threading.Thread`).
- Question 3 real database transaction rollback and commit control via `TransactionTestCase` (not just savepoints), plus autocommit behavior outside `transaction.atomic()` and `ContextVar` cleanup.
- `Rectangle` exact output format, iteration order, multi-pass reusability, large integers, missing arguments, `bool`/`float`/`str`/`None` rejection (`TypeError`), and zero/negative rejection (`ValueError`).
- HTML views (PRG flow and inline errors), JSON API validation and HTTP status codes (`200`/`201`/`400`/`403`/`405`), CSRF enforcement, Django Admin access control, management command execution, and production `DJANGO_SECRET_KEY` enforcement.
