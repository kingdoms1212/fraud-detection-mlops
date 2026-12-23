from typing import Annotated

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field, SecretStr

from backend.features.admin_auth.sessions import COOKIE_NAME, SESSION_SECONDS, AdminSessions


class AdminLogin(BaseModel):
    username: Annotated[str, Field(max_length=64)]
    password: Annotated[SecretStr, Field(max_length=128)]


def build_router(sessions: AdminSessions) -> APIRouter:
    router = APIRouter(prefix="/admin")

    @router.post("/login")
    def login(credentials: AdminLogin, request: Request, response: Response):
        sessions.verify_origin(request)
        token = sessions.login(credentials.username, credentials.password.get_secret_value(),
                               request.cookies.get(COOKIE_NAME, ""))
        response.set_cookie(COOKIE_NAME, token, max_age=SESSION_SECONDS, httponly=True,
                            secure=sessions.secure_cookie, samesite="strict")
        return {"username": sessions.username}

    @router.get("/me")
    def me(request: Request):
        return sessions.require_session(request)

    @router.post("/logout", status_code=204)
    def logout(request: Request, response: Response):
        sessions.verify_origin(request)
        sessions.logout(request.cookies.get(COOKIE_NAME, ""))
        response.delete_cookie(COOKIE_NAME, httponly=True, secure=sessions.secure_cookie, samesite="strict")

    return router
