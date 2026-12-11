from django.urls import path

from .views import (
    candidate_create,
    department_create,
    interview_question_set_detail,
    job_position_create,
    resume_create,
    screening_result_detail,
    TwilioWhatsAppWebhookView,
    SendInterviewView,
    InterviewSessionDetailView,
    RecordAnswerView,
    EvaluateInterviewView,
)

urlpatterns = [
    path("departments/", department_create, name="department-create"),
    path("job-positions/", job_position_create, name="job-position-create"),
    path("candidates/", candidate_create, name="candidate-create"),
    path("resumes/", resume_create, name="resume-create"),
    path(
        "screening-results/<int:pk>/",
        screening_result_detail,
        name="screening-result-detail",
    ),
    path(
        "interview-questions/<int:pk>/",
        interview_question_set_detail,
        name="interview-question-set-detail",
    ),
     path(
        "whatsapp/webhook/",
        TwilioWhatsAppWebhookView.as_view(),
        name="whatsapp-webhook",
    ),
    # Interview (HRMS-201)
    path("interviews/send/", SendInterviewView.as_view() if hasattr(SendInterviewView, "as_view") else SendInterviewView, name="interview-send"),
    path("interviews/<int:pk>/", InterviewSessionDetailView.as_view() if hasattr(InterviewSessionDetailView, "as_view") else InterviewSessionDetailView, name="interview-detail"),
    path("interviews/<int:pk>/answer/", RecordAnswerView.as_view() if hasattr(RecordAnswerView, "as_view") else RecordAnswerView, name="interview-answer"),
    path("interviews/<int:pk>/evaluate/", EvaluateInterviewView.as_view() if hasattr(EvaluateInterviewView, "as_view") else EvaluateInterviewView, name="interview-evaluate"),
]
