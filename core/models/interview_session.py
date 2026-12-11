from django.db import models

from .candidate import Candidate
from .interview_question_set import InterviewQuestionSet
from .job_position import JobPosition
from .screening_result import ScreeningResult


class InterviewSession(models.Model):
    class Status(models.TextChoices):
        INVITED = "invited", "Invited"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"
        EVALUATED = "evaluated", "Evaluated"
        CANCELLED = "cancelled", "Cancelled"

    candidate = models.ForeignKey(
        Candidate, on_delete=models.CASCADE, related_name="interview_sessions"
    )
    job_position = models.ForeignKey(
        JobPosition, on_delete=models.PROTECT
    )
    question_set = models.ForeignKey(
        InterviewQuestionSet, on_delete=models.PROTECT
    )
    screening_result = models.ForeignKey(
        ScreeningResult, on_delete=models.SET_NULL, null=True, blank=True
    )
    questions = models.JSONField(default=list)
    current_index = models.PositiveIntegerField(default=0)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.INVITED
    )
    candidate_number = models.CharField(max_length=30)
    hr_number = models.CharField(max_length=30, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "interview_sessions"
        ordering = ["-created_at", "-id"]

    @property
    def total_questions(self) -> int:
        return len(self.questions)

    def __str__(self):
        return f"{self.candidate.full_name} interview - {self.status}"
