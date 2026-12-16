from fastapi import APIRouter, Request, Response, status

from app.api.cookies import clear_session_cookies, set_session_cookies
from app.api.deps import AppSettings, CurrentUser, DbSession, client_ip
from app.schemas.auth import LoginRequest, PasswordResetRequest, RegisterRequest, UserOut
from app.services import identity

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest, request: Request, db: DbSession, settings: AppSettings
) -> UserOut:
    """Create a citizen account. Staff accounts are created by an Admin."""
    user = identity.register_citizen(
        db, settings, email=body.email, password=body.password, ip=client_ip(request)
    )
    return UserOut.model_validate(user)


@router.post("/login")
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
) -> UserOut:
    user = identity.login(
        db, settings, email=body.email, password=body.password, ip=client_ip(request)
    )
    set_session_cookies(response, user, settings)
    return UserOut.model_validate(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(settings: AppSettings) -> Response:
    """Clear the login cookies. Works even if the session has already expired."""
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookies(response, settings)
    return response


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.post("/password-reset", status_code=status.HTTP_204_NO_CONTENT)
def password_reset(
    body: PasswordResetRequest, request: Request, db: DbSession, settings: AppSettings
) -> Response:
    """Choose a new password with a single-use code from an Admin."""
    identity.reset_password(
        db, settings, code=body.code, new_password=body.new_password, ip=client_ip(request)
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
