import json
import logging

from crewai.flow import Flow, start

from core.crews.answer_evaluation_crew.crew import AnswerEvaluationCrew
from core.models import AnswerEvaluation, InterviewSession
from core.utils import parse_json_output
from .schema import InterviewEvaluationState

logger = logging.getLogger(__name__)


class InterviewEvaluationFlow(Flow[InterviewEvaluationState]):
    @start()
    async def evaluate_answers(self):
        result = await AnswerEvaluationCrew().crew().kickoff_async(
            inputs={
                "job_title": self.state.job_title,
                "job_description": self.state.job_description,
                "required_skills": self.state.required_skills,
                "screening_report": self.state.screening_report,
                "qa_pairs": self.state.qa_pairs,
            }
        )
        try:
            self.state.evaluation_output = parse_json_output(result.raw)
        except json.JSONDecodeError as exc:
            logger.error("Invalid answer evaluation JSON: %s", exc)
            self.state.evaluation_output = {"error": str(exc)}
        return self.state.evaluation_output

    def kickoff(self, session_id: int) -> AnswerEvaluation:
        session = InterviewSession.objects.select_related(
            "job_position", "screening_result"
        ).get(pk=session_id)

        qa_parts = []
        for answer in session.answers.all():
            qa_parts.append(
                f"Q{answer.order} ({answer.category}): {answer.question_text}\n"
                f"A{answer.order}: {answer.answer_text}"
            )

        self.state.session_id = session.id
        self.state.job_title = session.job_position.title
        self.state.job_description = session.job_position.description
        self.state.required_skills = ", ".join(
            session.job_position.required_skills or []
        )
        self.state.screening_report = (
            json.dumps(session.screening_result.raw_report)
            if session.screening_result
            else "{}"
        )
        self.state.qa_pairs = "\n\n".join(qa_parts)

        super().kickoff()
        return self._persist(session)

    def _persist(self, session: InterviewSession) -> AnswerEvaluation:
        report = self.state.evaluation_output or {}
        if "error" in report:
            raise ValueError(
                f"Answer evaluation failed: {report['error']}"
            )
        try:
            interview_score = max(0.0, min(100.0, float(report.get("interview_score", 0))))
        except (TypeError, ValueError):
            interview_score = 0.0

        if session.screening_result:
            final_score = round(
                0.4 * float(session.screening_result.score) + 0.6 * interview_score,
                1,
            )
        else:
            final_score = round(interview_score, 1)

        recommendation = str(report.get("recommendation", "hold")).lower()
        if recommendation not in {"hire", "hold", "reject"}:
            recommendation = "hold"

        evaluation = AnswerEvaluation.objects.create(
            session=session,
            per_answer=report.get("answers", []),
            interview_score=interview_score,
            final_score=final_score,
            strengths=report.get("strengths", []),
            concerns=report.get("concerns", []),
            final_recommendation=recommendation,
            summary=report.get("summary", ""),
            raw_report=report,
        )
        session.status = "evaluated"
        session.save(update_fields=["status"])
        return evaluation
