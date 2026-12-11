from django.db import models

from .interview_session import InterviewSession


class AnswerEvaluation(models.Model):
    class Recommendation(models.TextChoices):
        HIRE = "hire", "Hire"
        HOLD = "hold", "Hold"
        REJECT = "reject", "Reject"

    session = models.OneToOneField(
        InterviewSession, on_delete=models.CASCADE, related_name="evaluation"
    )
    per_answer = models.JSONField(default=list)
    interview_score = models.FloatField()
    final_score = models.FloatField()
    strengths = models.JSONField(default=list)
    concerns = models.JSONField(default=list)
    final_recommendation = models.CharField(
        max_length=10, choices=Recommendation.choices
    )
    summary = models.TextField(blank=True)
    raw_report = models.JSONField(default=dict)
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "answer_evaluations"
