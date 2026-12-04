from secrets import compare_digest

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Config

bearer = HTTPBearer(auto_error=False)

def verify_partner_token(
        credentials: HTTPAuthorizationCredentials=Depends(bearer)
):
    if credentials is None or not compare_digest(
        credentials.credentials.encode(),
        Config.partner_api_token.encode(),
    ):
        raise HTTPException(status_code=403, detail='Unauthorized')
    