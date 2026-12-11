import logging
import threading

from django.db import close_old_connections
from django.http import HttpResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from core.models import InterviewSession
from core.services import InterviewSessionService
from core.services.whatsapp import WhatsAppService, split_message

logger = logging.getLogger(__name__)


def build_twiml_reply(text: str) -> HttpResponse:
    from twilio.twiml.messaging_response import MessagingResponse

    response = MessagingResponse()
    for piece in split_message(text):
        response.message(piece)
    return HttpResponse(str(response), content_type="text/xml")


def run_pipeline_in_background(to_number: str, parsed) -> None:
    close_old_connections()
    try:
        reply_text = WhatsAppService.handle(parsed, from_number=to_number)
    except Exception:
        logger.exception("WhatsApp pipeline failed")
        reply_text = "Sorry, something went wrong while processing your message."

    try:
        WhatsAppService.send(
            to_number, reply_text
        )
    except Exception:
        logger.exception("Failed to deliver background WhatsApp reply")
    finally:
        close_old_connections()


def run_evaluation_in_background(session_id: int) -> None:
    close_old_connections()
    session = None
    try:
        session = InterviewSession.objects.select_related(
            "candidate", "job_position", "screening_result"
        ).get(pk=session_id)
        evaluation = InterviewSessionService.evaluate(session)
        if session.hr_number and WhatsAppService.can_send():
            WhatsAppService.send(
                session.hr_number,
                InterviewSessionService.format_evaluation_for_hr(evaluation),
            )
    except Exception as exc:
        logger.exception("Interview evaluation failed")
        if session and session.hr_number and WhatsAppService.can_send():
            try:
                WhatsAppService.send(
                    session.hr_number,
                    f"Evaluation failed for {session.candidate.full_name}.",
                )
            except Exception:
                logger.exception("Failed to notify HR of interview evaluation failure")
    finally:
        close_old_connections()



@method_decorator(csrf_exempt, name="dispatch")
class TwilioWhatsAppWebhookView(View):

    def get(self, request, *args, **kwargs):
        return HttpResponse("WhatsApp webhook is live. Set this URL in Twilio.")

    def post(self, request, *args, **kwargs):
        message_text = request.POST.get("Body", "")
        from_number = request.POST.get("From", "")

        candidate_session = InterviewSessionService.find_active_session(from_number)
        if candidate_session is not None:
            result = InterviewSessionService.record_reply(
                candidate_session, message_text
            )
            candidate_session.refresh_from_db()
            if result["finished"] and WhatsAppService.can_send():
                threading.Thread(
                    target=run_evaluation_in_background,
                    args=(candidate_session.id,),
                    daemon=True,
                ).start()
            return build_twiml_reply(result["reply"])

        parsed = WhatsAppService.parse(message_text)


        can_reply_later = WhatsAppService.can_send() and from_number
        if WhatsAppService.is_slow(parsed) and can_reply_later:
            threading.Thread(
                target=run_pipeline_in_background,
                args=(from_number, parsed),
                daemon=True,
            ).start()
            return build_twiml_reply(
                "⏳ Screening started. I'll send the report and interview "
                "questions here in a moment."
            )

        reply_text = WhatsAppService.handle(parsed, from_number=from_number)
        return build_twiml_reply(reply_text)