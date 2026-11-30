from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.ai_client import ask_ai

router = APIRouter()


class AssistantRequest(BaseModel):
    message: str


class AssistantResponse(BaseModel):
    answer: str
    status: str


@router.post("/assistant/message", response_model=AssistantResponse)
def send_message(request: AssistantRequest):
    try:
        answer = ask_ai(request.message)

        return AssistantResponse(
            answer=answer,
            status="success"
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail="Не удалось получить ответ от ИИ-помощника"
        )
