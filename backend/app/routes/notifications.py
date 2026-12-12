from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from .. import trips_logic as tl
from ..models import Notification
from ..security import DB, CurrentUser

router = APIRouter(prefix="/notifications", tags=["notifications"])


def out(n: Notification) -> dict:
    return {
        "id": n.id, "kind": n.kind, "title": n.title, "body": n.body,
        "trip_id": n.trip_id, "booking_id": n.booking_id, "read": n.read,
        "created_at": tl.iso_local(n.created_at),
    }


@router.get("")
def list_notifications(user: CurrentUser, db: DB, unread_only: bool = False) -> list[dict]:
    q = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        q = q.where(Notification.read.is_(False))
    return [out(n) for n in db.scalars(q.order_by(Notification.id.desc()).limit(100))]


@router.post("/{notification_id}/read")
def mark_read(notification_id: int, user: CurrentUser, db: DB) -> dict:
    n = db.get(Notification, notification_id)
    if n is None or n.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found.")
    n.read = True
    db.commit()
    return out(n)
