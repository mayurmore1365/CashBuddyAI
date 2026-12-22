from datetime import date
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.ai.assistant import generate_ai_reply
from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import utcnow
from app.ml.forecasting_engine import generate_cashflow_forecast
from app.models.intelligence import ChatMessage, ChatSession, Notification
from app.models.user import User
from app.schemas.intelligence import (
    ChatMessageOut,
    ChatRequest,
    ChatSessionOut,
    NotificationOut,
    SimulationRequest,
)
from app.services.financial_intelligence import (
    calculate_financial_health_score,
    calculate_safe_to_spend,
    generate_personalized_insights,
    get_dashboard_charts,
    get_dashboard_summary,
    run_what_if_simulation,
)
from app.services.notification_service import evaluate_user_alerts
from app.services.report_service import build_report_data, generate_csv_export, generate_pdf_export

router = APIRouter(tags=["Dashboard, Intelligence, AI & Reports"])


# --- DASHBOARD ---
@router.get("/dashboard/summary")
def dashboard_summary(
    year: Optional[int] = Query(default=None, ge=2020, le=2100),
    month: Optional[int] = Query(default=None, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_dashboard_summary(db, current_user.id, year=year, month=month)


@router.get("/dashboard/charts")
def dashboard_charts(
    months: int = Query(default=6, ge=3, le=12),
    year: Optional[int] = Query(default=None, ge=2020, le=2100),
    month: Optional[int] = Query(default=None, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_dashboard_charts(db, current_user.id, months=months, year=year, month=month)


@router.get("/dashboard/insights")
def dashboard_insights(
    year: Optional[int] = Query(default=None, ge=2020, le=2100),
    month: Optional[int] = Query(default=None, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return {"insights": generate_personalized_insights(db, current_user.id, year=year, month=month)}


# --- FINANCIAL INTELLIGENCE ---
@router.get("/forecast")
def get_forecast(
    horizon_days: int = Query(default=30, description="7, 30, or 90 days"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return generate_cashflow_forecast(db, current_user.id, horizon_days=horizon_days)


@router.get("/safe-to-spend")
def get_safe_to_spend(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return calculate_safe_to_spend(db, current_user.id)


@router.get("/financial-health")
def get_financial_health(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return calculate_financial_health_score(db, current_user.id, persist=True)


@router.post("/simulation")
def simulate_scenario(
    payload: SimulationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return run_what_if_simulation(db, current_user.id, payload)


# --- AI ASSISTANT ---
@router.get("/ai/status")
def ai_status():
    return {
        "provider": settings.AI_PROVIDER,
        "external_llm_configured": settings.ai_configured,
        "model": settings.GEMINI_MODEL if settings.AI_PROVIDER == "gemini" else settings.OPENAI_COMPAT_MODEL,
        "note": (
            "External LLM connected and grounded in verified backend calculations."
            if settings.ai_configured
            else "External LLM API key is not configured. Using CashBuddy's deterministic data-grounded query engine."
        ),
    }


@router.get("/ai/sessions", response_model=List[ChatSessionOut])
def list_chat_sessions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(ChatSession)
        .filter(ChatSession.user_id == current_user.id, ChatSession.is_archived.is_(False))
        .order_by(ChatSession.updated_at.desc())
        .limit(30)
        .all()
    )


@router.get("/ai/history", response_model=List[ChatMessageOut])
def get_chat_history(
    session_id: Optional[UUID] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if session_id:
        session = db.query(ChatSession).filter(ChatSession.id == session_id, ChatSession.user_id == current_user.id).first()
        if not session:
            raise HTTPException(status_code=404, detail="Chat session not found.")
    else:
        session = (
            db.query(ChatSession)
            .filter(ChatSession.user_id == current_user.id)
            .order_by(ChatSession.updated_at.desc())
            .first()
        )
        if not session:
            return []
    return (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id, ChatMessage.user_id == current_user.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )


@router.post("/ai/chat")
async def chat_with_assistant(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.session_id:
        session = db.query(ChatSession).filter(ChatSession.id == payload.session_id, ChatSession.user_id == current_user.id).first()
        if not session:
            raise HTTPException(status_code=404, detail="Chat session not found.")
    else:
        session = ChatSession(
            user_id=current_user.id,
            title=payload.message.strip()[:70],
        )
        db.add(session)
        db.flush()

    prev_msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id, ChatMessage.user_id == current_user.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(6)
        .all()
    )
    history_payload = [{"role": m.role, "content": m.content} for m in reversed(prev_msgs)]

    user_msg = ChatMessage(
        session_id=session.id,
        user_id=current_user.id,
        role="user",
        content=payload.message.strip(),
    )
    db.add(user_msg)
    db.flush()

    reply_text, provider_used, grounded = await generate_ai_reply(
        db, current_user.id, payload.message.strip(), chat_history=history_payload
    )

    ai_msg = ChatMessage(
        session_id=session.id,
        user_id=current_user.id,
        role="assistant",
        content=reply_text,
        provider=provider_used,
        grounded_facts_json=grounded["summary"],
    )
    session.updated_at = utcnow()
    db.add(ai_msg)
    db.commit()
    db.refresh(ai_msg)

    return {
        "session_id": str(session.id),
        "message": ChatMessageOut.model_validate(ai_msg).model_dump(mode="json"),
        "provider": provider_used,
    }


@router.delete("/ai/sessions/{session_id}", status_code=204)
def delete_chat_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = db.query(ChatSession).filter(ChatSession.id == session_id, ChatSession.user_id == current_user.id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    db.delete(session)
    db.commit()


# --- REPORTS ---
@router.get("/reports/monthly")
def get_report(
    period: str = Query(default="monthly", pattern=r"^(weekly|monthly|quarterly|yearly|custom)$"),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return build_report_data(db, current_user.id, period=period, start_date=start_date, end_date=end_date)


@router.get("/reports/export/csv")
def export_report_csv(
    period: str = Query(default="monthly", pattern=r"^(weekly|monthly|quarterly|yearly|custom)$"),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    csv_data = generate_csv_export(db, current_user.id, period=period, start_date=start_date, end_date=end_date)
    return Response(
        content=csv_data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="cashbuddy-{period}-report.csv"'},
    )


@router.get("/reports/export/pdf")
def export_report_pdf(
    period: str = Query(default="monthly", pattern=r"^(weekly|monthly|quarterly|yearly|custom)$"),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pdf_bytes = generate_pdf_export(db, current_user.id, current_user.full_name, period=period, start_date=start_date, end_date=end_date)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="cashbuddy-{period}-report.pdf"'},
    )


# --- NOTIFICATIONS ---
@router.get("/notifications")
def list_notifications(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    evaluate_user_alerts(db, current_user.id)
    items = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(60)
        .all()
    )
    unread = sum(1 for i in items if not i.is_read)
    return {
        "unread_count": unread,
        "items": [NotificationOut.model_validate(i).model_dump(mode="json") for i in items],
    }


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    n = db.query(Notification).filter(Notification.id == notif_id, Notification.user_id == current_user.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    n.read_at = utcnow()
    db.commit()
    return {"message": "Marked as read."}


@router.post("/notifications/read-all")
def mark_all_notifications_read(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.user_id == current_user.id, Notification.is_read.is_(False)).update(
        {"is_read": True, "read_at": utcnow()}
    )
    db.commit()
    return {"message": "All notifications marked as read."}


@router.delete("/notifications/{notif_id}", status_code=204)
def delete_notification(
    notif_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    n = db.query(Notification).filter(Notification.id == notif_id, Notification.user_id == current_user.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    db.delete(n)
    db.commit()


# --- CONNECTED ACCOUNTS MODULE INFO ---
@router.get("/connected-accounts/status")
def connected_accounts_status():
    return {
        "supported_now": ["Manual Entry", "CSV Statement Import", "XLSX Statement Import", "Text-based PDF Import"],
        "account_aggregator": {
            "status": "coming_soon",
            "label": "Coming Soon – Requires eligible regulated ecosystem participation and integration partners.",
            "never_requested": ["UPI PIN", "ATM PIN", "Net Banking Password", "Bank OTP", "Card PIN"],
        },
        "integrations": {
            "email_provider": settings.EMAIL_PROVIDER,
            "email_configured": settings.email_configured,
            "ai_provider": settings.AI_PROVIDER,
            "ai_configured": settings.ai_configured,
        },
    }
