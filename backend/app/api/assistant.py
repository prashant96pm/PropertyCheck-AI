from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import agent, llm
from app.core.deps import get_current_user
from app.db import get_db
from app.models import Conversation, MemoryFact, Property, User

router = APIRouter(prefix="/assistant", tags=["assistant"])


class ConversationIn(BaseModel):
    property_id: str | None = None
    title: str | None = None


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class MemoryIn(BaseModel):
    fact: str = Field(min_length=2, max_length=500)
    property_id: str | None = None


def ser_conv(c: Conversation, with_messages=False) -> dict:
    out = {"id": c.id, "title": c.title, "property_id": c.property_id, "created_at": c.created_at.isoformat(), "updated_at": c.updated_at.isoformat()}
    if with_messages:
        out["messages"] = [ser_msg(m) for m in c.messages]
    return out


def ser_msg(m) -> dict:
    return {"id": m.id, "role": m.role, "content": m.content, "citations": m.citations, "tool_calls": m.tool_calls, "created_at": m.created_at.isoformat()}


def _own(db, cid, user) -> Conversation:
    c = db.get(Conversation, cid)
    if not c or c.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    return c


@router.get("/status")
def status():
    return {"engine": llm.backend_name()}


@router.get("/conversations")
def list_conversations(property_id: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Conversation).where(Conversation.user_id == user.id)
    if property_id:
        q = q.where(Conversation.property_id == property_id)
    return [ser_conv(c) for c in db.scalars(q.order_by(Conversation.updated_at.desc()).limit(100))]


@router.post("/conversations")
def create_conversation(body: ConversationIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.property_id and not db.get(Property, body.property_id):
        raise HTTPException(404, "Property not found")
    c = Conversation(user_id=user.id, property_id=body.property_id, title=body.title or "New conversation")
    db.add(c)
    db.commit()
    return ser_conv(c, True)


@router.get("/conversations/{cid}")
def get_conversation(cid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return ser_conv(_own(db, cid, user), True)


@router.delete("/conversations/{cid}")
def delete_conversation(cid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_own(db, cid, user))
    db.commit()
    return {"ok": True}


@router.post("/conversations/{cid}/messages")
def send_message(cid: str, body: MessageIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _own(db, cid, user)
    reply = agent.run_turn(db, user, c, body.content)
    db.refresh(c)
    return {"message": ser_msg(reply), "conversation": ser_conv(c)}


@router.get("/memory")
def list_memory(property_id: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(MemoryFact).where(MemoryFact.user_id == user.id)
    if property_id:
        q = q.where(MemoryFact.property_id == property_id)
    return [{"id": f.id, "fact": f.fact, "property_id": f.property_id, "created_at": f.created_at.isoformat()} for f in db.scalars(q.order_by(MemoryFact.created_at.desc()))]


@router.post("/memory")
def add_memory(body: MemoryIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.property_id and not db.get(Property, body.property_id):
        raise HTTPException(404, "Property not found")
    f = MemoryFact(user_id=user.id, property_id=body.property_id, fact=body.fact)
    db.add(f)
    db.commit()
    return {"id": f.id, "fact": f.fact, "property_id": f.property_id}


@router.delete("/memory/{fid}")
def delete_memory(fid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    f = db.get(MemoryFact, fid)
    if not f or f.user_id != user.id:
        raise HTTPException(404, "Not found")
    db.delete(f)
    db.commit()
    return {"ok": True}
