"""연동 키와 시연 계정 토큰 확인."""

import os
import secrets
from typing import Annotated

from fastapi import Header

from backend.core.errors import Unauthorized, Unavailable

KEY_PATTERN = r"^[0-9a-f]{32}$"  # 관리자 요청의 Idempotency-Key


def require_key(variable):
    def check(x_api_key: Annotated[str | None, Header()] = None):
        expected = os.getenv(variable)
        if not expected:
            raise Unavailable("Integration key is not configured")
        if x_api_key is None or not secrets.compare_digest(x_api_key.encode(), expected.encode()):
            raise Unauthorized("Invalid integration key")
    return check


def demo_token(variable):
    token = os.environ.get(variable, "")
    if len(token) < 32 or any(char.isspace() for char in token):
        raise ValueError(f"Set a randomly generated {variable}")
    return token.encode()


def check_bearer(authorization, expected: bytes):
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.casefold() != "bearer" or not secrets.compare_digest(token.encode(), expected):
        raise Unauthorized("Demo account authentication required")
