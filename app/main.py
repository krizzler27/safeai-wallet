from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.db.engine import Database
from app.routers.accounts import router as wallet_router
from app.services.exceptions import WalletError


async def _wallet_error_handler(_request: Request, exc: WalletError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.code, "detail": exc.detail},
    )


def _health() -> dict[str, str]:
    return {"status": "ok"}


def create_app(database_url: str | None = None) -> FastAPI:
    """Create and configure the FastAPI wallet application."""
    db = Database(database_url)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        db.create_tables()
        yield
        db.dispose()

    application = FastAPI(title="SafeAI Wallet API", version="0.1.0", lifespan=lifespan)
    application.state.db = db
    application.add_exception_handler(WalletError, _wallet_error_handler)
    application.add_api_route("/health", _health, methods=["GET"])
    application.include_router(wallet_router)

    return application


app = create_app()
