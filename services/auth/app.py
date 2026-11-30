import os
from typing import Dict
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel

from services.common.jwt_utils import decode_access_token

from services.auth.security import (
    verify_password,
    get_password_hash,
    create_access_token,
)

import json
from pathlib import Path


load_dotenv()

app = FastAPI(
    title="MLB Pitch - Auth Service",
    description="Service d'authentification et d'émission de tokens JWT (RBAC)",
    version="1.0.0",
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")


USERS_FILE = Path(__file__).parent / "users.json"

def load_users() -> dict:
    with open(USERS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

USERS_DB = load_users()



class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    role: str


class TokenVerifyRequest(BaseModel):
    token: str


class UserPayload(BaseModel):
    username: str
    role: str


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "auth_service"}


@app.post("/login", response_model=TokenResponse)
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    """
    Authentifie l'utilisateur (form-data) et retourne un token JWT incluant son rôle.
    """
    user = USERS_DB.get(form_data.username)
    if not user or not verify_password(form_data.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Nom d'utilisateur ou mot de passe incorrect",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Payload inclus dans le JWT
    token_data = {
        "sub": user["username"],
        "role": user["role"],
    }
    access_token = create_access_token(data=token_data)

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        role=user["role"],
    )


@app.post("/verify", response_model=UserPayload)
def verify_token(req: TokenVerifyRequest):
    """
    Endpoint de vérification utilisé par les autres services ou NGINX.
    """
    try:
        payload = decode_access_token(req.token)
        username: str = payload.get("sub")
        role: str = payload.get("role")
        if not username or not role:
            raise HTTPException(status_code=401, detail="Token incomplet")
        return UserPayload(username=username, role=role)
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))