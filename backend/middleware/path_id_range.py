"""Reject path identifiers that cannot exist in the database.

Every row id is a 64-bit integer. A path segment larger than that (or simply absurdly
long) used to reach the query layer, where the driver raised OverflowError and the
request came back as a 500 with an unhandled-exception log line. That turned a bad URL
into a server fault and let any caller flood the error log with them. Rejecting the
segment at the edge keeps it a client error, with the same 422 the endpoints that
already bound their ids return.
"""

import json

MAX_DATABASE_ID = 2**63 - 1


class PathIdentifierRangeMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            for segment in scope["path"].split("/"):
                if segment.isdigit() and (len(segment) > 19 or int(segment) > MAX_DATABASE_ID):
                    await self._reject(send)
                    return
        await self.app(scope, receive, send)

    @staticmethod
    async def _reject(send):
        body = json.dumps({
            "success": False,
            "data": None,
            "error": {"code": "HTTP_422", "message": "Path identifier is out of range"},
        }).encode()
        await send({
            "type": "http.response.start",
            "status": 422,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
        })
        await send({"type": "http.response.body", "body": body})
