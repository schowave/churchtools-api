from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# The 10 MB image upload plus its multipart framing; the largest JSON export request stays below it as well
MAX_BODY_SIZE = 11 * 1024 * 1024
# Plain forms are login and logout
MAX_FORM_SIZE = 64 * 1024


class BodyLimitMiddleware:
    """Answer 413 to request bodies above the limit, before any of the app keeps them in memory.

    The body is collected here up to the limit and handed on in one piece, so a missing or wrong
    Content-Length (chunked requests) makes no difference.
    """

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        is_form = "application/x-www-form-urlencoded" in headers.get("content-type", "")
        limit = MAX_FORM_SIZE if is_form else MAX_BODY_SIZE

        declared = headers.get("content-length", "")
        if declared.isdecimal() and int(declared) > limit:
            await self._reject(scope, receive, send)
            return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            if len(body) > limit:
                await self._reject(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        delivered = False

        async def replay() -> Message:
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)

    @staticmethod
    async def _reject(scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(
            {"error": "too_large", "detail": "Anfrage zu groß (Bilder: max. 10 MB)"},
            status_code=413,
            headers={"Connection": "close"},
        )
        await response(scope, receive, send)
