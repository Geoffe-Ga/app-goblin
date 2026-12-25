"""The salon's server. Everything it says is made up."""

from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

MADE_UP_OPENINGS = ["Tuesday at 10:00", "Thursday at 15:30"]


async def health(_: object) -> JSONResponse:
    """Say that the server is up."""
    return JSONResponse({"status": "ok"})


async def openings(_: object) -> JSONResponse:
    """Answer the page's button."""
    return JSONResponse({"openings": MADE_UP_OPENINGS})


app = Starlette(routes=[Route("/health", health), Route("/openings", openings)])
