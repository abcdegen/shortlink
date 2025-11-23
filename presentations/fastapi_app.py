import time
from fastapi import Request
from fastapi import FastAPI, HTTPException, Response, status
from pydantic import BaseModel
from services.link_service import LinkService
import requests
from loguru import logger


def create_app() -> FastAPI:
    app = FastAPI()
    short_link_service = LinkService()

    @app.middleware("http")
    async def middleware(request: Request, call_next) -> Response:
        start_time = time.time()

        response = await call_next(request)

        end_time = round((time.time() - start_time) * 1000, 2)
        response.headers["X-Latency"] = str(end_time) + "ms"

        return response

    @app.exception_handler(Exception)
    async def http_exception_handler(request: Request, exc: Exception) -> Response:
        logger.error(f"Exception: {exc}", exc_info=True)
        logger.error(f"Request: {await request.body()}")

    class PutLink(BaseModel):
        link: str

    def _service_link_to_real(short_link: str) -> str:
        return f"http://localhost:8000/{short_link}"

    @app.post("/link")
    def create_link(put_link_request: PutLink) -> PutLink:
        if put_link_request.link[:7] != "http://" or put_link_request.link[:8] != "https://":
            put_link_request.link = "https://" + put_link_request.link

        logger.info(f"Received request to create short link: {put_link_request.link}")

        try:
            test = requests.get(put_link_request.link)
        except requests.exceptions.RequestException:
            logger.error(f"Invalid or unreachable URL provided.")
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid or unreachable URL provided."
            )

        short_link = short_link_service.create_link(put_link_request.link)
        logger.info(f"Short link {short_link} created")
        return PutLink(link=_service_link_to_real(short_link))

    @app.get("/{link}")
    def get_link(link: str) -> Response:
        logger.info(f"Received request for short link: {link}")

        real_link = short_link_service.get_real_link(link)

        if real_link is None:
            logger.error(f"Short link {link} not found.")
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Short link not found:(")

        logger.info(f"Redirecting {link} to -> {real_link}")
        return Response(status_code=status.HTTP_301_MOVED_PERMANENTLY, headers={"Location": real_link})

    return app