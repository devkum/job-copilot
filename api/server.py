"""
api/server.py: the small web server between the screens and the Python code.

The screens run in your browser and can't open the database themselves. They ask this server at addresses that
start with /api, and it answers with plain data. Two kinds of request:
  GET    "show me something". Never changes anything
  POST   "do something", such as approving a fact
All other addresses give the browser the screens themselves, from the folder web/dist.
"""

from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import config
from ai.client import AIError
from api import career_routes, general_routes, job_routes
from career.answers import add_starter_questions
from career.files import FileProblem
from db import database
from jobs.matching import keep_old_matches
from jobs.sources import SiteProblem

THIS_PC = {"localhost", "127.0.0.1"}


@asynccontextmanager
async def on_start(_app):
    """Runs once, when the app starts."""
    database.connect()
    add_starter_questions()
    keep_old_matches()
    yield


app = FastAPI(title="Job Copilot", lifespan=on_start)


@app.middleware("http")
async def only_this_app(request: Request, answer):
    """
    Other websites open in your browser could try to reach this server too. So it only answers when it is
    called by its own name, and only its own screens may change something.
    """
    origin = request.headers.get("origin")
    named_right = request.url.hostname in THIS_PC
    from_here = origin is None or urlsplit(origin).netloc == request.headers.get("host")
    if not named_right or (request.method != "GET" and not from_here):
        return JSONResponse({"problem": "This request didn't come from Job Copilot."}, status_code=403)
    reply = await answer(request)
    if not request.url.path.startswith("/assets/"):
        reply.headers["Cache-Control"] = "no-cache"      # so an update of the app shows at once
    return reply


# --- When something goes wrong, the screen gets one sentence to show ------------------------

@app.exception_handler(ValueError)
@app.exception_handler(AIError)
@app.exception_handler(FileProblem)
@app.exception_handler(SiteProblem)
def readable_problem(_request, problem: Exception):
    return JSONResponse({"problem": str(problem)}, status_code=400)


@app.exception_handler(RequestValidationError)
def wrong_shape(_request, problem: RequestValidationError):
    fields = ", ".join(str(error["loc"][-1]) for error in problem.errors())
    return JSONResponse({"problem": f"The app could not use what was filled in here: {fields}."}, status_code=422)


@app.exception_handler(Exception)
def unexpected(_request, _problem: Exception):
    # uvicorn prints the details in the black window by itself.
    return JSONResponse({"problem": "Something went wrong in the app. The black window shows the details."},
                        status_code=500)


app.include_router(general_routes.router, prefix="/api")
app.include_router(career_routes.router, prefix="/api")
app.include_router(job_routes.router, prefix="/api")

# Last, because it answers every address that is left.
app.mount("/", StaticFiles(directory=config.SCREENS_DIR, html=True, check_dir=False), name="screens")
