from .candidate import CandidateCreateView, candidate_create
from .department import DepartmentCreateView, department_create
from .interview_questions import (
    InterviewQuestionSetDetailView,
    interview_question_set_detail,
)
from .job_position import JobPositionCreateView, job_position_create
from .resume import ResumeCreateView, resume_create
from .screening_result import ScreeningResultDetailView, screening_result_detail
from .whatsapp import TwilioWhatsAppWebhookView
from .interview_views import (
    SendInterviewView,
    InterviewSessionDetailView,
    RecordAnswerView,
    EvaluateInterviewView,
)

