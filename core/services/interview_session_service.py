from typing import Optional

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from core.models import (
    AnswerEvaluation,
    InterviewAnswer,
    InterviewQuestionSet,
    InterviewSession,
    ScreeningResult,
)


class InterviewSessionService:
    @staticmethod
    def normalize_phone(raw: str) -> str:
        normalized = str(raw or "").strip()
        if normalized.lower().startswith("whatsapp:"):
            normalized = normalized[len("whatsapp:"):].strip()
        normalized = normalized.replace(" ", "").replace("-", "")
        if normalized and not normalized.startswith("+"):
            normalized = "+" + normalized
        return normalized

    @classmethod
    def send_invite(cls, candidate, job_position, hr_number: str = "") -> tuple:
        screening = (
            ScreeningResult.objects.filter(
                candidate=candidate, job_position=job_position
            )
            .order_by("-generated_at", "-id")
            .first()
        )
        if screening is None:
            raise ValueError("Run screening first.")
        if screening.recommendation == "reject":
            raise ValueError("Rejected candidates cannot be invited to an interview.")

        question_set = (
            InterviewQuestionSet.objects.filter(
                candidate=candidate, job_position=job_position
            )
            .order_by("-generated_at", "-id")
            .first()
        )
        if question_set is None:
            raise ValueError("No interview questions found for this candidate and job.")
        if not candidate.phone or not candidate.phone.strip():
            raise ValueError("Candidate has no phone number.")
        if InterviewSession.objects.filter(
            candidate=candidate,
            status__in=["invited", "in_progress"],
        ).exists():
            raise ValueError("Candidate already has an active interview session.")

        flattened = []
        for category, items in (
            ("technical", question_set.technical_questions),
            ("behavioral", question_set.behavioral_questions),
            ("follow_up", question_set.follow_up_questions),
        ):
            flattened.extend(
                {"category": category, "text": text}
                for text in (items or [])
                if text
            )

        max_questions = getattr(settings, "INTERVIEW_MAX_QUESTIONS", None)
        if max_questions is not None:
            try:
                flattened = flattened[:max(0, int(max_questions))]
            except (TypeError, ValueError):
                pass

        session = InterviewSession.objects.create(
            candidate=candidate,
            job_position=job_position,
            screening_result=screening,
            question_set=question_set,
            questions=flattened,
            status="invited",
            candidate_number=cls.normalize_phone(candidate.phone),
            hr_number=hr_number,
        )
        invite_text = (
            f"Hi {candidate.full_name}, you've been invited to a short written "
            f"interview for {job_position.title} ({session.total_questions} "
            "questions). Reply START when you're ready."
        )
        return session, invite_text

    @staticmethod
    def cancel_invite(session: InterviewSession) -> None:
        with transaction.atomic():
            locked_session = InterviewSession.objects.select_for_update().get(
                pk=session.pk
            )
            if locked_session.status == "invited":
                locked_session.status = "cancelled"
                locked_session.save(update_fields=["status"])
            session.status = locked_session.status

    @classmethod
    def find_active_session(cls, from_number: str) -> Optional[InterviewSession]:
        normalized = cls.normalize_phone(from_number)
        if not normalized:
            return None
        return (
            InterviewSession.objects.filter(
                candidate_number=normalized,
                status__in=["invited", "in_progress"],
            )
            .order_by("-created_at", "-id")
            .first()
        )

    @staticmethod
    def format_question(session: InterviewSession) -> str:
        index = session.current_index
        question = session.questions[index]
        return (
            f"Question {index + 1} of {session.total_questions} "
            f"({question['category']}):\n{question['text']}"
        )

    @classmethod
    def record_reply(cls, session: InterviewSession, text: str) -> dict:
        with transaction.atomic():
            session = InterviewSession.objects.select_for_update().get(pk=session.pk)

            if session.status == "invited":
                if str(text or "").strip().lower() == "start":
                    session.status = "in_progress"
                    session.started_at = timezone.now()
                    session.save(update_fields=["status", "started_at"])
                    return {"reply": cls.format_question(session), "finished": False}
                return {
                    "reply": "Reply START when you're ready.",
                    "finished": False,
                }

            if session.status == "in_progress":
                cleaned = str(text or "").strip()
                if not cleaned:
                    return {"reply": cls.format_question(session), "finished": False}

                question = session.questions[session.current_index]
                InterviewAnswer.objects.create(
                    session=session,
                    order=session.current_index + 1,
                    category=question["category"],
                    question_text=question["text"],
                    answer_text=cleaned,
                )
                session.current_index += 1
                if session.current_index < session.total_questions:
                    session.save(update_fields=["current_index"])
                    return {
                        "reply": cls.format_question(session),
                        "finished": False,
                    }

                session.status = "completed"
                session.completed_at = timezone.now()
                session.save(update_fields=["current_index", "status", "completed_at"])
                return {
                    "reply": "Thank you, that's everything. HR will be in touch.",
                    "finished": True,
                }

            return {"reply": "This interview session is no longer active.", "finished": False}

    @staticmethod
    def evaluate(session: InterviewSession) -> AnswerEvaluation:
        if session.status == "evaluated":
            raise ValueError("Interview session has already been evaluated.")
        if session.status != "completed":
            raise ValueError("Interview session is not completed.")
        from core.flows.interview_evaluation.flow import InterviewEvaluationFlow

        InterviewEvaluationFlow().kickoff(session_id=session.id)
        session.refresh_from_db()
        return session.evaluation

    @staticmethod
    def format_evaluation_for_hr(evaluation: AnswerEvaluation) -> str:
        session = evaluation.session
        strengths = ", ".join(evaluation.strengths) if evaluation.strengths else "—"
        concerns = ", ".join(evaluation.concerns) if evaluation.concerns else "—"
        screening_score = (
            session.screening_result.score
            if session.screening_result
            else "—"
        )
        return (
            f"*Interview evaluated* — {session.candidate.full_name} / "
            f"{session.job_position.title}\n"
            f"Screening score: {screening_score}/100\n"
            f"Interview score: {evaluation.interview_score:.1f}/100\n"
            f"Final score: {evaluation.final_score:.1f}/100\n"
            f"Recommendation: {evaluation.get_final_recommendation_display()}\n"
            f"Strengths: {strengths}\n"
            f"Concerns: {concerns}\n"
            f"Summary: {evaluation.summary or '—'}"
        )
