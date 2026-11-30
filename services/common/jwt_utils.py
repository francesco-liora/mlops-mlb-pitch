import os
import jwt
from typing import Any, Dict
from dotenv import load_dotenv

load_dotenv()


SECRET_KEY = os.getenv("JWT_SECRET_KEY", "SUPER_SECRET_KEY_MLB_MLOPS_2026_CHANGE_ME")
ALGORITHM = "HS256"


def decode_access_token(token: str) -> Dict[str, Any]:
    """Décode et valide un token JWT."""
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise ValueError("Le token JWT a expiré.")
    except jwt.InvalidTokenError:
        raise ValueError("Token JWT invalide.")