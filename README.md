# AI-HRMS

AI-HRMS is an AI-assisted recruitment system built with Django REST Framework and CrewAI. It helps HR teams process candidates, compare resumes with job requirements, generate interview questions, conduct interviews through WhatsApp, and produce final candidate evaluations.

## Project idea

The system automates the main stages of an initial hiring workflow:

1. HR creates a job position and candidate record.
2. The candidate uploads a resume.
3. AI agents analyze the resume against the job description and required skills.
4. The candidate receives a score, strengths, missing skills, and a proceed/hold/reject recommendation.
5. For accepted candidates, the system generates technical, behavioral, and follow-up questions.
6. The interview can be sent and completed through Twilio WhatsApp.
7. Candidate answers are evaluated and combined with the screening score for a final hire/hold/reject decision.

## Features

- **Candidate and job management:** Store departments, job positions, candidates, and uploaded resumes.
- **Resume parsing:** Extract text from PDF or DOCX resume files.
- **AI resume screening:** Score candidate-job compatibility from `0` to `100` and identify strengths and missing skills.
- **Interview question generation:** Create technical, behavioral, and follow-up questions tailored to the candidate and role.
- **Interview sessions:** Track invited, active, completed, cancelled, and evaluated interviews.
- **AI answer evaluation:** Assess each answer, calculate an interview score, and produce a final combined score.
- **WhatsApp integration:** Run the pipeline, retrieve saved results, and send candidate interviews using Twilio.
- **REST API:** Create and retrieve HR records and interview results through Django REST Framework.

## How it works

The application uses separate CrewAI crews for resume screening, interview question creation, and answer evaluation. Screening uses `40%` of the final score, while the AI interview evaluation contributes `60%`.

Rejected candidates stop after resume screening. Candidates marked as proceed or hold can receive an AI-generated question set.

## Requirements

- Python 3.10+
- PostgreSQL, or SQLite for local development

## Setup

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy example.env .env
```

Fill in the values in `.env`, including the database, OpenAI, and optional Twilio credentials. Set `USE_SQLITE=True` for a quick local setup without PostgreSQL.

Initialize and start the application:

```powershell
python manage.py migrate
python manage.py runserver
```

The API will be available at `http://127.0.0.1:8000/api/`.

## Main API routes

- `/api/departments/`
- `/api/job-positions/`
- `/api/candidates/`
- `/api/resumes/`
- `/api/screening-results/<id>/`
- `/api/interview-questions/<id>/`
- `/api/interviews/send/`
- `/api/interviews/<id>/`
- `/api/interviews/<id>/answer/`
- `/api/interviews/<id>/evaluate/`
- `/api/whatsapp/webhook/`

## WhatsApp commands

```text
help
run <candidate> ; <job>
get <candidate> ; <job>
send <candidate> ; <job>
```

Candidate and job references can be IDs or names. For example:

```text
run Jane Doe ; Backend Engineer
get 1 ; 2
```

## Run the Pipeline

```powershell
python run_pipeline.py
```
