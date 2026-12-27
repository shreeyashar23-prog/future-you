import json
import logging
from pathlib import Path
from typing import Literal

import anthropic
from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent
from .demo import demo_reply
from .engine import Choice, Profile, compare, project

STATIC = Path(__file__).parent / "static"
log = logging.getLogger("uvicorn.error")

app = FastAPI(title="Future You")
client = agent.make_client()


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    profile: Profile
    message: str = Field(min_length=1, max_length=1000)
    history: list[Turn] = Field(default=[], max_length=40)


class CompareRequest(BaseModel):
    profile: Profile
    choice: Choice


@app.get("/api/status")
def status():
    return {"live": client is not None, "example": Profile().model_dump()}


@app.post("/api/project")
def project_route(profile: Profile):
    return project(profile)


@app.post("/api/compare")
def compare_route(request: CompareRequest):
    return compare(request.profile, request.choice)


@app.post("/api/chat")
async def chat(request: ChatRequest):
    return StreamingResponse(_events(request), media_type="text/event-stream")


async def _events(request: ChatRequest):
    try:
        if client is None:
            text, result = demo_reply(request.profile, request.message)
            if result:
                yield _sse({"type": "choice", "result": result})
            yield _sse({"type": "text", "text": text})
        else:
            history = [turn.model_dump() for turn in request.history]
            history.append({"role": "user", "content": request.message})
            async for event in agent.reply(client, request.profile, history):
                yield _sse(event)
    except anthropic.AuthenticationError:
        yield _sse({"type": "error", "text": "The AI key was rejected. Check it, then restart the app."})
    except anthropic.RateLimitError:
        yield _sse({"type": "error", "text": "The AI service is rate limiting this key. Try again in a minute."})
    except anthropic.APIStatusError as error:
        log.warning("Claude API error %s: %s", error.status_code, error.message)
        yield _sse({"type": "error", "text": "The AI service returned an error. The terminal has the details."})
    except anthropic.APIConnectionError:
        yield _sse({"type": "error", "text": "Couldn't reach the AI service. Check your connection and try again."})
    except Exception:
        log.exception("Chat failed")
        yield _sse({"type": "error", "text": "Something went wrong. The terminal has the details."})
    yield _sse({"type": "done"})


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
