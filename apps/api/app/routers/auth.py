import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
import httpx

from app.core import database, security
from app.core.security import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    authenticate_user,
    create_access_token,
)
from app.models import user as models
from app.models.oauth_code import OAuthCode
from app.schemas import user as schemas

router = APIRouter()

# Google OAuth settings
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET")
GOOGLE_REDIRECT_URI = os.environ.get(
    "GOOGLE_REDIRECT_URI", "http://localhost:8000/auth/google/callback"
)
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:3000")
OAUTH_CODE_TTL_SECONDS = int(os.environ.get("OAUTH_CODE_TTL_SECONDS", "60"))


def _hash_oauth_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


async def create_oauth_code(
    db: AsyncSession,
    user: models.User,
    ttl_seconds: int | None = None,
) -> str:
    """Create a single-use authorization code and return the raw value once."""
    raw_code = secrets.token_urlsafe(32)
    ttl = OAUTH_CODE_TTL_SECONDS if ttl_seconds is None else ttl_seconds
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl)
    db.add(
        OAuthCode(
            code_hash=_hash_oauth_code(raw_code),
            user_id=user.id,
            expires_at=expires_at,
        )
    )
    await db.commit()
    return raw_code


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


@router.post("/token", response_model=schemas.Token)
async def login_for_access_token(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(database.get_db),
):
    user = await authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.email}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/auth/google/login")
async def login_google():
    query = urlencode(
        {
            "response_type": "code",
            "client_id": GOOGLE_CLIENT_ID or "",
            "redirect_uri": GOOGLE_REDIRECT_URI,
            "scope": "openid email profile",
            "access_type": "offline",
        }
    )
    return {"url": f"https://accounts.google.com/o/oauth2/auth?{query}"}


@router.get("/auth/google/callback")
async def callback_google(code: str, db: AsyncSession = Depends(database.get_db)):
    async with httpx.AsyncClient() as client:
        token_url = "https://oauth2.googleapis.com/token"
        data = {
            "code": code,
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "redirect_uri": GOOGLE_REDIRECT_URI,
            "grant_type": "authorization_code",
        }
        response = await client.post(token_url, data=data)
        tokens = response.json()

        if "error" in tokens:
            raise HTTPException(status_code=400, detail=tokens.get("error_description"))

        access_token = tokens.get("access_token")
        if not access_token:
            raise HTTPException(status_code=400, detail="Access token not returned by Google")

        user_info_response = await client.get(
            "https://www.googleapis.com/oauth2/v1/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        user_info = user_info_response.json()

        email = user_info.get("email")
        if not email:
            raise HTTPException(status_code=400, detail="Email not found in Google account")

        result = await db.execute(select(models.User).where(models.User.email == email))
        user = result.scalars().first()

        if not user:
            # OAuth accounts have no usable local password.
            user = models.User(
                email=email,
                hashed_password=None,
                full_name=user_info.get("name"),
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)

        # Never put the JWT in the redirect URL. Hand the browser a short-lived,
        # single-use code that the frontend exchanges for a session token.
        oauth_code = await create_oauth_code(db, user)
        redirect_url = f"{FRONTEND_URL.rstrip('/')}?{urlencode({'code': oauth_code})}"
        return RedirectResponse(
            url=redirect_url,
            status_code=status.HTTP_302_FOUND,
            headers={"Cache-Control": "no-store"},
        )


@router.post("/auth/google/exchange", response_model=schemas.Token)
async def exchange_google_code(
    payload: schemas.OAuthCodeExchange,
    db: AsyncSession = Depends(database.get_db),
):
    code_hash = _hash_oauth_code(payload.code)
    result = await db.execute(select(OAuthCode).where(OAuthCode.code_hash == code_hash))
    oauth_code = result.scalars().first()
    now = datetime.now(timezone.utc)

    if (
        oauth_code is None
        or oauth_code.used_at is not None
        or _as_utc(oauth_code.expires_at) <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired authorization code",
        )

    # Atomically claim the code so concurrent exchanges cannot both succeed.
    claim = await db.execute(
        update(OAuthCode)
        .where(OAuthCode.id == oauth_code.id, OAuthCode.used_at.is_(None))
        .values(used_at=now)
    )
    if claim.rowcount != 1:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired authorization code",
        )

    user_result = await db.execute(
        select(models.User).where(models.User.id == oauth_code.user_id)
    )
    user = user_result.scalars().first()
    if not user or not getattr(user, "is_active", True):
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired authorization code",
        )

    await db.commit()

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.email}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/users/", response_model=schemas.User)
async def create_user(
    user: schemas.UserCreate, db: AsyncSession = Depends(database.get_db)
):
    result = await db.execute(select(models.User).where(models.User.email == user.email))
    db_user = result.scalars().first()

    if db_user:
        raise HTTPException(status_code=400, detail="Email already registered")

    hashed_password = security.get_password_hash(user.password)
    new_user = models.User(
        email=user.email, hashed_password=hashed_password, full_name=user.full_name
    )
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    return new_user
