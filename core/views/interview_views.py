import logging

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from core.models import Candidate, InterviewSession, JobPosition
from core.serializers import (
    AnswerEvaluationSerializer,
    InterviewSessionSerializer,
    RecordAnswerSerializer,
    SendInterviewSerializer,
)
from core.services import InterviewSessionService
from core.services.whatsapp import WhatsAppService

logger = logging.getLogger(__name__)


@api_view(["POST"])
def send_interview(request):
    serializer = SendInterviewSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    try:
        candidate = get_object_or_404(
            Candidate, pk=serializer.validated_data["candidate_id"]
        )
        job_position = get_object_or_404(
            JobPosition, pk=serializer.validated_data["job_position_id"]
        )
        session, invite_text = InterviewSessionService.send_invite(
            candidate, job_position
        )
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as exc:
        logger.exception("Failed to send interview")
        return Response(
            {"error": "Unexpected server error.", "detail": str(exc)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    response = {"invite_text": invite_text}
    if WhatsAppService.can_send():
        try:
            WhatsAppService.send(
                "whatsapp:" + session.candidate_number,
                invite_text,
            )
        except Exception as exc:
            InterviewSessionService.cancel_invite(session)
            response["warning"] = f"Invite not delivered: {exc}"
    response["session"] = InterviewSessionSerializer(session).data
    return Response(response, status=status.HTTP_201_CREATED)


@api_view(["GET"])
def interview_session_detail(request, pk):
    session = get_object_or_404(InterviewSession, pk=pk)
    return Response(InterviewSessionSerializer(session).data)


@api_view(["POST"])
def record_answer(request, pk):
    session = get_object_or_404(InterviewSession, pk=pk)
    serializer = RecordAnswerSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    try:
        result = InterviewSessionService.record_reply(
            session, serializer.validated_data["text"]
        )
        session.refresh_from_db()
        return Response(
            {
                "reply": result["reply"],
                "finished": result["finished"],
                "status": session.status,
            }
        )
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as exc:
        logger.exception("Failed to record interview answer")
        return Response(
            {"error": "Unexpected server error.", "detail": str(exc)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["POST"])
def evaluate_interview(request, pk):
    session = get_object_or_404(InterviewSession, pk=pk)
    try:
        evaluation = InterviewSessionService.evaluate(session)
        return Response(
            AnswerEvaluationSerializer(evaluation).data,
            status=status.HTTP_201_CREATED,
        )
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as exc:
        logger.exception("Failed to evaluate interview")
        return Response(
            {"error": "Unexpected server error.", "detail": str(exc)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


SendInterviewView = send_interview
InterviewSessionDetailView = interview_session_detail
RecordAnswerView = record_answer
EvaluateInterviewView = evaluate_interview
