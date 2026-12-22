from typing import Optional

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from backend.security import decode_token
from database.models import Meeting, User
from database.session import SessionLocal

oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _user_from_token(db: Session, token: Optional[str]) -> User:
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    user_id = decode_token(token)
    user = db.get(User, user_id) if user_id else None
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
    return user


def get_current_user(token: Optional[str] = Depends(oauth2), db: Session = Depends(get_db)) -> User:
    return _user_from_token(db, token)


def get_current_user_header_or_query(
    request: Request, token: Optional[str] = Depends(oauth2), db: Session = Depends(get_db)
) -> User:
    """Used for <audio src=...> which cannot send an Authorization header: accepts ?token= as well."""
    return _user_from_token(db, token or request.query_params.get("token"))


def get_owned_meeting(db: Session, user: User, meeting_id: int) -> Meeting:
    meeting = db.get(Meeting, meeting_id)
    if not meeting or meeting.user_id != user.id:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return meeting
