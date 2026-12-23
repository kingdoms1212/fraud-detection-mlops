from hashlib import pbkdf2_hmac, sha256
from secrets import compare_digest, token_bytes, token_urlsafe
from threading import Lock
from time import monotonic

from fastapi import Request

from backend.core.errors import Forbidden, TooManyRequests, Unauthorized


COOKIE_NAME = "fraudops_admin_session"
SESSION_SECONDS = 3600
LOGIN_WINDOW_SECONDS = 60
LOGIN_ATTEMPTS = 8
MAX_SESSIONS = 64


class MemoryAdminState:
    """Administrator state for the single-process team test API."""

    def __init__(self):
        self.lock = Lock()
        self.sessions: dict[bytes, float] = {}
        self.attempts: list[float] = []

    def record_attempt(self):
        with self.lock:
            now = monotonic()
            self.attempts = [attempt for attempt in self.attempts if now - attempt < LOGIN_WINDOW_SECONDS]
            if len(self.attempts) >= LOGIN_ATTEMPTS:
                return False
            self.attempts.append(now)
            return True

    def contains(self, digest):
        with self.lock:
            if self.sessions.get(digest, 0) > monotonic():
                return True
            self.sessions.pop(digest, None)
            return False

    def create(self, digest, prior):
        with self.lock:
            now = monotonic()
            self.sessions = {key: expires for key, expires in self.sessions.items() if expires > now}
            self.sessions.pop(prior, None)
            if len(self.sessions) >= MAX_SESSIONS:
                self.sessions.pop(next(iter(self.sessions)))
            self.sessions[digest] = now + SESSION_SECONDS

    def revoke(self, digest):
        with self.lock:
            self.sessions.pop(digest, None)


class AdminSessions:
    def __init__(self, username: str, password: str, *, origins: set[str], secure_cookie: bool, state=None):
        self.username = username
        self.salt = token_bytes(16)
        self.password_hash = self.hash_password(password)
        self.origins = frozenset(origins)
        self.secure_cookie = secure_cookie
        self.state = state if state is not None else MemoryAdminState()

    def hash_password(self, password: str) -> bytes:
        return pbkdf2_hmac("sha256", password.encode(), self.salt, 600_000)

    def verify_origin(self, request: Request) -> None:
        origin = request.headers.get("origin")
        if origin is not None and origin not in self.origins:
            raise Forbidden("Untrusted request origin")
        if origin is None and request.headers.get("sec-fetch-site") == "cross-site":
            raise Forbidden("Untrusted request origin")

    def require_session(self, request: Request) -> dict[str, str]:
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            self.verify_origin(request)
        digest = sha256(request.cookies.get(COOKIE_NAME, "").encode()).digest()
        if not self.state.contains(digest):
            raise Unauthorized("Admin session required")
        return {"username": self.username}

    def login(self, username: str, password: str, prior_token: str) -> str:
        if not self.state.record_attempt():
            raise TooManyRequests("Too many login attempts", LOGIN_WINDOW_SECONDS)
        valid_user = compare_digest(username.encode(), self.username.encode())
        valid_password = compare_digest(self.hash_password(password), self.password_hash)
        if not (valid_user and valid_password):
            raise Unauthorized("Invalid username or password")
        token = token_urlsafe(32)
        self.state.create(sha256(token.encode()).digest(), sha256(prior_token.encode()).digest())
        return token

    def logout(self, token: str) -> None:
        self.state.revoke(sha256(token.encode()).digest())
