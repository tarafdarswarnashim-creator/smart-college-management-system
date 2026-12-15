# Smart College

A polished, responsive college operations dashboard with a Python standard-library API and SQLite storage. It includes student, faculty, course, attendance, and fee management, plus an analytics dashboard and session-based admin sign-in.

## Run locally

Requires Python 3.10 or newer; there are no third-party dependencies.

```bash
python app.py
```

Open [http://localhost:8000](http://localhost:8000) and sign in with `admin` / `admin123` for local development. Set `ADMIN_USERNAME` and `ADMIN_PASSWORD` before starting to use custom local credentials. The local database is created at `college.db` (override with `DATABASE_PATH`).

## Deploy on Render

This repository includes a Render Blueprint in `render.yaml`. Create a new Blueprint from this repository and set `ADMIN_USERNAME` and a strong, unique `ADMIN_PASSWORD` in the Render dashboard before exposing the service. Production startup intentionally fails if the password is missing. Set `DATABASE_PATH=/var/data/college.db`; the Blueprint attaches a persistent disk at `/var/data`.

The database contains fictional demonstration records on first launch. Replace them with institution-approved data only after reviewing access, retention, backup, and privacy requirements. This starter is not a substitute for a compliance or security review.

## Included

- Responsive admin dashboard with operational summaries and attendance visualisation.
- Searchable, create/update/delete workflows for students, faculty, courses, attendance, and fee records.
- SQLite persistence, parameterized SQL, input validation, and session-based authentication.
- Protected API endpoints under `/api/`; unauthenticated data requests are rejected.

## API

Sign in with `POST /api/login` using JSON `{ "username": "...", "password": "..." }`. The server sets an HTTP-only session cookie. Use `POST /api/logout` to end the session.

`GET /api/session` reports whether a session is active. Protected routes include `GET /api/dashboard` and `GET|POST /api/{students,faculty,courses,attendance,payments}`. Individual records support `GET|PATCH|DELETE /api/{resource}/{id}`. JSON validation errors return an explanatory `4xx`; unexpected server failures are logged and return `500`.

## Tests

```bash
python -m unittest discover -s tests -v
```
