from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import SupportUser
from app.models import SupportTicket
from app.schemas import TicketOut, TicketReply
from app.security import decrypt_text, encrypt_text
from app.services import audit


router = APIRouter(prefix="/support", tags=["support"])


@router.get("/tickets", response_model=list[TicketOut])
def list_tickets(user: SupportUser, db: Session = Depends(get_db)):
    rows = db.scalars(
        select(SupportTicket).order_by(SupportTicket.created_at.desc())
    ).all()
    return [
        TicketOut(
            id=row.id,
            user_id=row.user_id,
            type=row.type,
            title=row.title,
            message=decrypt_text(row.encrypted_message),
            reply=decrypt_text(row.encrypted_reply),
            status=row.status,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post("/tickets/{ticket_id}/reply", response_model=TicketOut)
def reply(
    ticket_id: int,
    payload: TicketReply,
    user: SupportUser,
    db: Session = Depends(get_db),
):
    ticket = db.get(SupportTicket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    ticket.encrypted_reply = encrypt_text(payload.reply)
    ticket.status = payload.status
    ticket.assigned_to = user.id
    audit(
        db,
        actor=user,
        action="SUPPORT_REPLIED_TICKET",
        target_type="ticket",
        target_id=ticket.id,
    )
    db.commit()
    return TicketOut(
        id=ticket.id,
        user_id=ticket.user_id,
        type=ticket.type,
        title=ticket.title,
        message=decrypt_text(ticket.encrypted_message),
        reply=payload.reply,
        status=ticket.status,
        created_at=ticket.created_at,
    )
