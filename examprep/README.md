# ExamPrep Science — Entrance Exam Preparation Platform

A Django-based MCQ practice & mock-exam platform for science entrance exam
aspirants (Physics, Chemistry, Biology, Mathematics, General Science).

> **Scope note:** the full spec this was built from (anti-cheat, leaderboards,
> certificates, AI recommendations, PWA, REST API, full admin analytics, etc.)
> is a multi-week production build. This repo gives you a **working,
> end-to-end core**: auth, chapter-wise question bank, one-question-per-page
> timed exams with server-enforced anti-cheat and no-backtracking, scoring,
> results with subject breakdown, leaderboard, admin panel with CSV bulk
> import, and a REST API — built to be extended rather than a finished
> commercial product.

---

## 1. Folder Structure

```
examprep/
├── manage.py
├── requirements.txt
├── .env.example
├── sample_questions_import.csv          # demo file for admin CSV bulk-upload
├── examprep/                            # project settings
│   ├── settings.py
│   ├── urls.py
│   ├── wsgi.py / asgi.py
├── accounts/                            # custom User, registration, login, profile
│   ├── models.py     (User, StudentProfile)
│   ├── forms.py      (RegistrationForm, ProfileEditForm)
│   ├── views.py
│   ├── urls.py
│   ├── admin.py
│   └── templates/accounts/
├── exams/                                # the core exam engine
│   ├── models.py     (Subject, Chapter, Question, Option, Exam,
│   │                   ExamAttempt, ExamQuestion, StudentAnswer,
│   │                   Result, Leaderboard, ActivityLog)
│   ├── views.py      (dashboard, exam flow, results, leaderboard)
│   ├── api_views.py / api_urls.py / serializers.py   (DRF read API)
│   ├── admin.py      (question bank, CSV import, exam mgmt, result export)
│   ├── middleware.py (client IP tagging for anti-cheat logs)
│   ├── context_processors.py
│   ├── management/commands/
│   │   ├── seed_demo_data.py        # creates sample subjects/Qs/exam
│   │   └── generate_leaderboard.py  # rebuild weekly/monthly/all-time ranks
│   └── templates/exams/
├── core/                                 # home / about / contact
└── templates/base.html                   # shared layout, nav, dark mode
```

## 2. Database Design (Models)

```
User (custom, extends AbstractUser)
 └── StudentProfile (1:1)  — aggregate stats, bookmarked_questions (M2M -> Question)

Subject ──< Chapter ──< Question ──< Option (4 per question, one is_correct)

Exam ──M2M── Subject / Chapter        (defines question pool)
Exam ──< ExamAttempt >── User          (one attempt per student per exam, unique_together)
ExamAttempt ──< ExamQuestion >── Question   (locked, randomized order snapshot)
ExamAttempt ──< StudentAnswer >── Question/Option  (append-only; no edits)
ExamAttempt ──1:1── Result              (final score, rank, breakdown)

Leaderboard   (denormalized, rebuilt by generate_leaderboard command)
ActivityLog   (login/logout/exam events + anti-cheat violations, powers admin dashboard)
```

Key design decisions:
- **`ExamQuestion`** snapshots which questions (and in what order) a *specific
  attempt* uses, so "randomize questions" can happen per-student without
  losing the ability to enforce one-way navigation.
- **`StudentAnswer`** rows are only ever created, never updated, by
  `submit_answer_view` — this is what makes "no revisiting / no editing"
  a server-side guarantee instead of just a UI restriction.
- **`ExamAttempt.unique_together = (exam, student)`** is the single-attempt
  rule at the database level; admins lift it via the "Reset attempt" admin
  action.

## 3. How the Anti-Cheat / Exam-Integrity Logic Works

All of this is enforced **server-side** in `exams/views.py`, not just hidden
with CSS/JS (a determined user can always open dev tools, so the JS layer is
a deterrent + early-warning system, and the server is the actual gate):

- `take_exam_view` only ever renders the question at `current_question_index`.
- `submit_answer_view` rejects any request that doesn't match the current
  question, and rejects re-answering a question that already has a
  `StudentAnswer`.
- The timer is authoritative server-side (`ExamAttempt.ends_at`); the
  JS countdown is just a display — if time has expired, the server
  auto-submits regardless of what the client sends.
- `report_violation_view` is hit by JS on tab-switch, window blur, devtools
  shortcuts, fullscreen-exit, and back-button presses. After
  `MAX_TAB_SWITCH_WARNINGS` (default 3, in `settings.py`) the exam is
  auto-submitted with status `terminated`.
- Right-click, copy/cut/paste, and common devtools shortcuts are blocked at
  the JS layer in `take_exam.html` as a deterrent.

## 4. Local Setup (Development, SQLite)

```bash
# 1. Clone/copy this project, then create a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment (optional for local dev — sensible defaults exist)
cp .env.example .env
# On Linux/macOS you can export them: `export $(cat .env | xargs)`
# Or install python-dotenv / python-decouple and load .env in settings.py

# 4. Run migrations
python manage.py makemigrations
python manage.py migrate

# 5. Create an admin/superuser
python manage.py createsuperuser

# 6. (Optional) Seed demo subjects, questions, and one exam
python manage.py seed_demo_data

# 7. Run the dev server
python manage.py runserver
```

Visit:
- `http://127.0.0.1:8000/` — public site
- `http://127.0.0.1:8000/accounts/register/` — student signup
- `http://127.0.0.1:8000/admin/` — Django admin (question bank, exam mgmt, CSV import)
- `http://127.0.0.1:8000/api/subjects/` — REST API (requires login)

To try the bulk question upload: log into `/admin/`, go to **Questions**,
click **Bulk Import (CSV)**, and upload `sample_questions_import.csv`.

To generate the leaderboard after some students have taken exams:
```bash
python manage.py generate_leaderboard
```
In production, schedule this via cron or Celery beat (e.g. every hour).

## 5. Switching to PostgreSQL

Set in your `.env` / environment:
```
DATABASE_ENGINE=postgresql
DATABASE_NAME=examprep_db
DATABASE_USER=examprep_user
DATABASE_PASSWORD=your_password
DATABASE_HOST=localhost
DATABASE_PORT=5432
```
Then create the DB/role in Postgres and re-run `migrate`.

## 6. Deployment Guide (outline)

1. **Set production env vars:** `DJANGO_DEBUG=False`,
   a strong `DJANGO_SECRET_KEY`, correct `DJANGO_ALLOWED_HOSTS`, and real
   email/Postgres credentials.
2. **Static files:** `python manage.py collectstatic`. `whitenoise` is
   included in `requirements.txt` to serve them directly from Django in
   simple deployments — add it to `MIDDLEWARE` (right after
   `SecurityMiddleware`) and set
   `STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'`.
3. **App server:** run with `gunicorn examprep.wsgi:application --bind 0.0.0.0:8000 --workers 3`.
4. **Reverse proxy:** put Nginx (or your platform's load balancer) in front
   for TLS termination and to serve `/media/` and `/static/` efficiently.
5. **Database:** use managed PostgreSQL (RDS, Cloud SQL, etc.) in production,
   not SQLite.
6. **HTTPS:** the security settings in `settings.py` auto-enable
   `SECURE_SSL_REDIRECT`, secure cookies, and HSTS once `DEBUG=False`.
7. **Background jobs:** `generate_leaderboard` and any future "AI study
   recommendation" job should run via Celery + Redis or a simple cron entry
   calling `python manage.py generate_leaderboard`.
8. **Backups:** enable automated PostgreSQL backups and back up the
   `media/` directory (profile photos) separately.

## 7. What's Implemented vs. What's a Next Step

**Implemented:** custom auth with roles, registration with profile photo,
email verification flow, forgot-password flow, subjects/chapters/questions/
options schema, admin CSV bulk import, exam creation & publishing, the full
one-question-at-a-time timed exam flow with server-side anti-cheat and
auto-submit, scoring + ranking, subject-wise result breakdown, dashboard
stats, leaderboard (weekly/monthly/all-time), bookmarking, REST read API,
dark/light mode, mobile-responsive Bootstrap 5 UI.

**Marked as next steps (not built here — flag these if you want them added):**
- PDF certificate generation for high scorers
- AI-driven weak-topic recommendations (would call an LLM or a simple
  rules engine off `Result.subject_wise_breakdown()`)
- PWA manifest/service worker for installability
- In-app notifications/announcements feed
- Excel (.xlsx) export of results (CSV export is implemented; swap in
  `openpyxl` for `.xlsx` if needed)
- Automated tests (none included yet)

## 8. Security Notes

- CSRF protection is Django's default (enabled in `MIDDLEWARE`).
- SQL injection protection comes from using the Django ORM exclusively —
  no raw SQL is used anywhere in this project.
- XSS protection relies on Django's auto-escaping templates; never use
  `|safe` on user-submitted content.
- Passwords are hashed via Django's default PBKDF2 hasher.
- Session cookies are `HttpOnly`; secure flags and HSTS auto-enable when
  `DEBUG=False`.
- Before going live, run `python manage.py check --deploy` and address
  every warning it prints.
