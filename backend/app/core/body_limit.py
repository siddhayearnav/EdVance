"""Refuses request bodies over a limit.

Upload forms are saved to disk before the sign-in check runs, so without this anyone could fill the disk."""
from starlette.responses import JSONResponse


DRAIN_BYTES = 100 * 1024 * 1024


class BodySizeLimit:
    def __init__(self, app, max_bytes: int):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        too_large = JSONResponse(status_code=413, headers={"Connection": "close"}, content={"error": {
            "code": "payload_too_large", "message": f"The request is larger than {self.max_bytes // (1024 * 1024)} MB", "details": {}}})
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > self.max_bytes:
            # Read a moderately oversized body and throw it away: a proxy that is still sending when the
            # connection closes reports a server error instead of passing this answer on
            left, more = DRAIN_BYTES, True
            while more and left > 0:
                message = await receive()
                left -= len(message.get("body", b""))
                more = message.get("more_body", False)
            return await too_large(scope, receive, send)

        received, refused, started = 0, False, False

        async def limited_receive():
            nonlocal received, refused
            message = await receive()
            received += len(message.get("body", b""))
            if received > self.max_bytes:  # sent without a length, or with a false one
                refused = True
                return {"type": "http.disconnect"}
            return message

        async def guarded_send(message):
            nonlocal started
            if refused and not started:
                return  # replaced by the 413 below
            started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except Exception:
            if not refused:
                raise
        if refused and not started:
            await too_large(scope, receive, send)
