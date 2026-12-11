from django.db import models

from .interview_session import InterviewSession


class InterviewAnswer(models.Model):
    session = models.ForeignKey(
        InterviewSession, on_delete=models.CASCADE, related_name="answers"
    )
    order = models.PositiveIntegerField()
    category = models.CharField(max_length=20)
    question_text = models.TextField()
    answer_text = models.TextField()
    answered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "interview_answers"
        ordering = ["order"]
        unique_together = ("session", "order")
