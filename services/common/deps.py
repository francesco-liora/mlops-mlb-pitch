from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from services.auth.security import decode_access_token

security = HTTPBearer()

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Extrait et valide le JWT depuis l'en-tête Authorization: Bearer <token>"""
    token = credentials.credentials
    try:
        payload = decode_access_token(token)
        return payload  # {"sub": "username", "role": "admin", "exp": ...}
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentification échouée : {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )

def require_role(*allowed_roles: str):
    """Vérifie si l'utilisateur possède l'un des rôles autorisés."""
    def role_checker(current_user: dict = Depends(get_current_user)):
        user_role = current_user.get("role")
        if user_role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Accès refusé. Rôles autorisés : {list(allowed_roles)}",
            )
        return current_user
    return role_checker