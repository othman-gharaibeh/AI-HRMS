import json
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from core.models import (
    AnswerEvaluation,
    Candidate,
    Department,
    InterviewAnswer,
    InterviewQuestionSet,
    InterviewSession,
    JobPosition,
    Resume,
    ScreeningResult,
)
from core.services.interview_session_service import InterviewSessionService
from core.services.pipeline_service import PipelineService
from core.services.whatsapp import WhatsAppService


class WhatsAppWebhookTests(TestCase):
    def test_help_message_returns_twiML(self):
        response = self.client.post(
            "/api/whatsapp/webhook/",
            {"Body": "help", "From": "whatsapp:+10000000000"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/xml")
        self.assertIn(b"<Response><Message>AI-HRMS bot", response.content)


class InterviewSessionTests(TestCase):
    def setUp(self):
        self.department = Department.objects.create(
            name="Engineering", description="Engineering team"
        )
        self.job = JobPosition.objects.create(
            department=self.department,
            title="Backend Engineer",
            description="Build APIs",
            required_skills=["Python", "Django"],
        )
        self.candidate = Candidate.objects.create(
            full_name="Jane Doe",
            email="jane@example.com",
            phone="962791234567",
        )
        self.screening = ScreeningResult.objects.create(
            candidate=self.candidate,
            job_position=self.job,
            score=80,
            strengths=["Python"],
            missing_skills=["Django"],
            recommendation="proceed",
            summary="Strong candidate",
            raw_report={"score": 80, "recommendation": "proceed"},
        )
        self.question_set = InterviewQuestionSet.objects.create(
            candidate=self.candidate,
            job_position=self.job,
            screening_result=self.screening,
            technical_questions=["Explain Django ORM."],
            behavioral_questions=["Describe a team challenge."],
            follow_up_questions=["How did you test the solution?"],
        )

    def test_normalize_phone_and_active_lookup(self):
        self.assertEqual(
            InterviewSessionService.normalize_phone("whatsapp:+962 791-234567"),
            "+962791234567",
        )
        session, _ = InterviewSessionService.send_invite(
            self.candidate, self.job, hr_number="whatsapp:+962700000000"
        )
        found = InterviewSessionService.find_active_session(
            "whatsapp:+962791234567"
        )
        self.assertEqual(found.id, session.id)

    def test_send_invite_guardrails(self):
        self.screening.recommendation = "hold"
        self.screening.save(update_fields=["recommendation"])
        self.question_set.delete()
        with self.assertRaisesMessage(ValueError, "No interview questions"):
            InterviewSessionService.send_invite(self.candidate, self.job)

        rejected = ScreeningResult.objects.create(
            candidate=self.candidate,
            job_position=self.job,
            score=20,
            recommendation="reject",
        )
        with self.assertRaisesMessage(
            ValueError,
            "Rejected candidates cannot be invited",
        ):
            InterviewSessionService.send_invite(self.candidate, self.job)

    def test_start_empty_and_sequential_answers(self):
        session, invite = InterviewSessionService.send_invite(
            self.candidate, self.job
        )
        self.assertIn("3 questions", invite)

        result = InterviewSessionService.record_reply(session, "hello")
        self.assertFalse(result["finished"])
        self.assertEqual(result["reply"], "Reply START when you're ready.")

        result = InterviewSessionService.record_reply(session, " START ")
        self.assertFalse(result["finished"])
        self.assertIn("Question 1 of 3", result["reply"])

        result = InterviewSessionService.record_reply(session, "")
        self.assertFalse(result["finished"])
        self.assertIn("Question 1 of 3", result["reply"])

        result = InterviewSessionService.record_reply(session, "Use Django ORM.")
        self.assertIn("Question 2 of 3", result["reply"])
        result = InterviewSessionService.record_reply(session, "I coordinated a team.")
        self.assertIn("Question 3 of 3", result["reply"])
        result = InterviewSessionService.record_reply(session, "I wrote unit tests.")
        self.assertTrue(result["finished"])

        session.refresh_from_db()
        self.assertEqual(session.status, "completed")
        self.assertEqual(session.current_index, 3)
        self.assertEqual(InterviewAnswer.objects.filter(session=session).count(), 3)
        session.status = "invited"
        session.save(update_fields=["status"])
        with self.assertRaisesMessage(
            ValueError, "Interview session is not completed."
        ):
            InterviewSessionService.evaluate(session)

    def test_evaluated_session_reports_already_evaluated(self):
        session, _ = InterviewSessionService.send_invite(self.candidate, self.job)
        session.status = "evaluated"
        session.save(update_fields=["status"])

        with self.assertRaisesMessage(
            ValueError, "Interview session has already been evaluated."
        ):
            InterviewSessionService.evaluate(session)

    def test_rest_send_detail_answer_evaluate(self):
        client = APIClient()
        with patch(
            "core.views.interview_views.WhatsAppService.can_send",
            return_value=False,
        ):
            response = client.post(
                "/api/interviews/send/",
                {
                    "candidate_id": self.candidate.id,
                    "job_position_id": self.job.id,
                },
                format="json",
            )
        self.assertEqual(response.status_code, 201)
        session_id = response.data["session"]["id"]

        detail = client.get(f"/api/interviews/{session_id}/")
        self.assertEqual(detail.status_code, 200)

        answer = client.post(
            f"/api/interviews/{session_id}/answer/",
            {"text": "START"},
            format="json",
        )
        self.assertEqual(answer.status_code, 200)
        self.assertFalse(answer.data["finished"])

        session = InterviewSession.objects.get(pk=session_id)
        session.status = "completed"
        session.save(update_fields=["status"])
        with patch.object(
            InterviewSessionService,
            "evaluate",
        ) as evaluate:
            from core.models import AnswerEvaluation

            evaluation = AnswerEvaluation.objects.create(
                session=session,
                per_answer=[],
                interview_score=70,
                final_score=74,
                strengths=["Python"],
                concerns=[],
                final_recommendation="hold",
                summary="Good enough.",
            )
            evaluate.return_value = evaluation
            response = client.post(
                f"/api/interviews/{session_id}/evaluate/",
                {},
                format="json",
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["final_score"], 74.0)

    def test_rest_failed_invite_cancels_session_and_keeps_warning(self):
        client = APIClient()
        with patch(
            "core.views.interview_views.WhatsAppService.can_send",
            return_value=True,
        ), patch(
            "core.views.interview_views.WhatsAppService.send",
            side_effect=RuntimeError("Twilio unavailable"),
        ):
            response = client.post(
                "/api/interviews/send/",
                {
                    "candidate_id": self.candidate.id,
                    "job_position_id": self.job.id,
                },
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        self.assertIn("Invite not delivered", response.data["warning"])
        self.assertEqual(response.data["session"]["status"], "cancelled")
        self.assertEqual(
            InterviewSession.objects.get(pk=response.data["session"]["id"]).status,
            "cancelled",
        )

    def test_whatsapp_send_and_rejection_format(self):
        parsed = WhatsAppService.parse(
            "send Jane Doe ; Backend Engineer"
        )
        self.assertEqual(parsed.action, "send")
        with patch.object(
            InterviewSessionService,
            "send_invite",
            return_value=(InterviewSession(
                candidate=self.candidate,
                job_position=self.job,
                question_set=self.question_set,
                questions=[{"category": "technical", "text": "Question"}],
                candidate_number="+962791234567",
            ), "Invite"),
        ), patch.object(WhatsAppService, "can_send", return_value=True), patch.object(
            WhatsAppService, "send"
        ) as send:
            reply = WhatsAppService.handle(
                parsed, from_number="whatsapp:+962700000000"
            )
            self.assertIn("Interview sent", reply)
            send.assert_called_once()

        text = WhatsAppService.format_results(
            self.candidate,
            self.job,
            self.screening,
            None,
        )
        self.assertIn(
            "No interview questions: the candidate was rejected at screening.",
            text,
        )

    def test_whatsapp_failed_invite_cancels_session(self):
        with patch.object(WhatsAppService, "can_send", return_value=True), patch.object(
            WhatsAppService, "send", side_effect=RuntimeError("Twilio unavailable")
        ):
            reply = WhatsAppService.handle(
                WhatsAppService.parse("send Jane Doe ; Backend Engineer")
            )

        self.assertIn("Invite not delivered", reply)
        session = InterviewSession.objects.get(candidate=self.candidate)
        self.assertEqual(session.status, "cancelled")
        replacement, _ = InterviewSessionService.send_invite(
            self.candidate, self.job
        )
        self.assertEqual(replacement.status, "invited")

    def test_evaluation_weighting_and_rejection_routing(self):
        session, _ = InterviewSessionService.send_invite(
            self.candidate, self.job
        )
        session.status = "completed"
        session.save(update_fields=["status"])

        from core.flows.interview_evaluation.flow import InterviewEvaluationFlow

        flow = InterviewEvaluationFlow()
        flow.state.evaluation_output = {
            "answers": [{"order": 1, "score": 8, "comment": "Strong"}],
            "interview_score": 70,
            "strengths": ["Python"],
            "concerns": ["Django depth"],
            "recommendation": "hold",
            "summary": "A solid candidate.",
        }
        evaluation = flow._persist(session)
        self.assertEqual(evaluation.interview_score, 70.0)
        self.assertEqual(evaluation.final_score, 74.0)

        from core.flows.hr_pipeline.flow import HRPipelineFlow

        hr_flow = HRPipelineFlow()
        hr_flow.state.screening_output = {"recommendation": "reject"}
        self.assertEqual(hr_flow.route_by_recommendation(), "reject")
        hr_flow.handle_reject()
        self.assertIsNone(hr_flow.state.final_output["interview_questions"])

    def test_invalid_evaluation_output_is_not_persisted(self):
        session, _ = InterviewSessionService.send_invite(
            self.candidate, self.job
        )
        session.status = "completed"
        session.save(update_fields=["status"])

        from core.flows.interview_evaluation.flow import InterviewEvaluationFlow

        flow = InterviewEvaluationFlow()
        flow.state.evaluation_output = {
            "error": "Invalid JSON returned by answer evaluation agent"
        }
        with self.assertRaisesMessage(
            ValueError, "Answer evaluation failed: Invalid JSON"
        ):
            flow._persist(session)

        self.assertFalse(AnswerEvaluation.objects.filter(session=session).exists())
        session.refresh_from_db()
        self.assertEqual(session.status, "completed")

    def test_pipeline_run_uses_latest_resume_and_persists_results(self):
        old_resume = Resume.objects.create(
            candidate=self.candidate, file="old-resume.pdf"
        )
        new_resume = Resume.objects.create(
            candidate=self.candidate, file="new-resume.pdf"
        )
        Resume.objects.filter(pk=old_resume.pk).update(
            uploaded_at="2024-01-01T00:00:00Z"
        )
        Resume.objects.filter(pk=new_resume.pk).update(
            uploaded_at="2025-01-01T00:00:00Z"
        )

        class FakeAgentCrew:
            def __init__(self, raw):
                self.raw = raw

            def crew(self):
                return self

            async def kickoff_async(self, inputs):
                return SimpleNamespace(raw=self.raw)

        screening_output = {
            "score": 71,
            "strengths": ["Python"],
            "missing_skills": ["Django"],
            "recommendation": "proceed",
            "summary": "Strong candidate.",
        }
        questions_output = {
            "technical_questions": ["Explain Django ORM."],
            "behavioral_questions": ["Describe a team challenge."],
            "follow_up_questions": ["How did you test it?"],
        }

        with patch(
            "core.flows.hr_pipeline.flow.ResumeParser.extract_text",
            return_value="Latest resume text",
        ) as extract_text, patch(
            "core.flows.hr_pipeline.flow.ResumeScreeningCrew",
            return_value=FakeAgentCrew(json.dumps(screening_output)),
        ), patch(
            "core.flows.hr_pipeline.flow.InterviewQuestionCrew",
            return_value=FakeAgentCrew(json.dumps(questions_output)),
        ):
            screening, question_set = PipelineService.run(self.candidate, self.job)

        extract_text.assert_called_once()
        self.assertEqual(extract_text.call_args.args[0].name, "new-resume.pdf")
        self.assertIsNotNone(screening.pk)
        self.assertEqual(screening.score, 71)
        self.assertEqual(screening.recommendation, "proceed")
        self.assertEqual(question_set.technical_questions, ["Explain Django ORM."])
