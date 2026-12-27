# LearnAlytics: Student Learning and Performance Analytics Platform

**Name:** Yedida Mounika  **Roll number:** `2311CS010703`

| Item | Link |
|---|---|
| Deployed application | `https://learnalytics-jtyf.onrender.com` |
| Demonstration video | `https://youtu.be/ob9TF8tggB4` |
| GitHub repository | `https://github.com/Mounika-Yedida/learnalytics` |

## Test logins (password `Demo@1234`, fictional data)

| Role | Email |
|---|---|
| Admin | admin@demo.edu |
| Instructor | instructor@demo.edu (also meera@demo.edu) |
| Student | student@demo.edu (also diya@, kabir@, isha@, rohan@demo.edu) |

## Technology and architecture

- Frontend: React (`frontend/src`), responsive CSS
- Backend: Python with Flask (`backend`), JSON API
- Database: PostgreSQL (`backend/schema.sql`)
- AI: Google Gemini API, called only from the server (`backend/ai.py`)

The browser runs the React app, which calls `/api` on Flask. Flask checks the session, role and course access, then reads or writes PostgreSQL. Flask also serves the built frontend from `static/`, so one service hosts everything.

| File | Contents |
|---|---|
| `backend/common.py` | Authentication, roles, course access, validation |
| `backend/routes_admin.py` | Login, users, courses, enrolment |
| `backend/routes_content.py` | Materials, question bank, AI generation, assessments |
| `backend/routes_learning.py` | Attempts, dashboards, reports |
| `backend/routes_account.py` | Sign-up, Google sign-in, password reset, profile |
| `backend/site.py` | Home page tags, `robots.txt`, `sitemap.xml` |
| `backend/ai.py` | Gemini question generation and validation |
| `backend/grading.py` | Grading, topic analysis, recommendations |

### Database design

`users` (role) → `courses` (instructor) ↔ `users` through `enrollments`. A course has `materials`, `questions` and `assessments`. `assessment_questions` links questions to assessments. `attempts` (unique per assessment and student) has `attempt_answers`.

## Run locally

Needs Python 3.10+ and a PostgreSQL database (a free Neon database works).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
# edit .env: DATABASE_URL, SECRET_KEY, GEMINI_API_KEY
python -m backend.init_db        # creates tables and demo data
python run.py                    # open http://127.0.0.1:5000
```

The built frontend is included. After changing React code, run `npm install` and `npm run build` (Node.js 20+).

## Deploy (Render and Neon)

1. Create a Neon project and copy its connection string.
2. Create a Gemini API key in Google AI Studio.
3. In Render choose **New → Blueprint** and select this repository (`render.yaml`).
4. Enter `DATABASE_URL` and `GEMINI_API_KEY`. Tables and demo data are created on first start.

## Tests

The tests **erase** the database they are given, so use a separate empty one.

```bash
pip install pytest
TEST_DATABASE_URL="postgresql://.../learnalytics_test" pytest
# Windows PowerShell: $env:TEST_DATABASE_URL="postgresql://..."; pytest
```

## Business rules

| Rule | How it is enforced |
|---|---|
| Only enrolled courses | `course_for()` on every course request |
| Timer survives refresh | `attempts.deadline` is stored; the server sends the seconds left |
| No duplicate submissions | `UNIQUE (assessment_id, student_id)` and a row lock on submit |
| Hidden correct answers | Not sent by the API until results are released |
| AI questions need approval | Saved as `draft`; publishing rejects unapproved questions; edits reset approval |
| Real statistics | Calculated by SQL from stored answers |
| Below 50% in a topic | Recommendation with that topic's materials |

## Requirement checklist

- [x] Authentication and three roles
- [x] Admin management of students, instructors and courses
- [x] Course and learning material management (text, link, PDF/TXT/MD)
- [x] AI questions by topic, difficulty or material
- [x] Instructor review, editing and approval
- [x] Timed MCQ assessments with passing marks
- [x] Automatic grading and results
- [x] Dashboards, topic-wise analysis, recommendations
- [x] Search, filtering, CSV reports
- [x] Responsive design
- [x] Demonstration data
- [x] AI generation checked with a real API key on the deployed site
- [x] Student self sign-up and editable personal profile
- [X] Deployed URL and video added above

## Assumptions

- Each course has one instructor and each question has four options with one correct answer.
- One attempt per student per assessment.
- Results are shown immediately, or when the instructor releases them (chosen per assessment). Releasing closes the assessment.
- A published assessment and its questions cannot be edited.
- Topic scores combine all of a student's submissions in that course. Students see released results only.
- Unanswered questions score zero. A 5 second allowance covers network delay at time-up.

## Known limitations

- Google sign-in and password reset email work only after their keys are configured on the server (see `SETUP_GUIDE.md`).
- Self sign-up creates student accounts only and does not verify the email address; the admin enrols students. See `SETUP_GUIDE.md` for Google sign-in, password reset and search indexing.
- Login and AI rate limits are held in memory and reset on restart.
- A password reset ends existing sessions; a password changed by the admin does not.
- Lists are not paginated.
- Uploaded files are stored in the database (3 MB limit). Scanned PDFs yield no text.
- Free hosting sleeps when idle, so the first request can be slow. Free AI quota is limited.

## AI usage declaration

The application code, tests and this README were generated and updated with Claude (Anthropic). I ran the application locally, deployed it on Render and tested AI question generation on the deployed site. The deployed application uses the Google Gemini API to draft questions, which an instructor must approve.