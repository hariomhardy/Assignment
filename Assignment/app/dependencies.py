from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.domain.types import CurrentUser
from app.exceptions import AuthenticationError
from app.services import auth as auth_service

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> CurrentUser:
    if credentials is None:
        raise AuthenticationError("Missing authentication token")
    return auth_service.decode_token(credentials.credentials)
