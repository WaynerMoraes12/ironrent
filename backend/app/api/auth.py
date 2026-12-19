from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..deps import current_user, get_db
from ..ratelimit import by_ip, check, client_ip, hashed
from ..models import User
from ..schemas import LoginIn, RegisterIn, TokenOut, UserOut
from ..security import create_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(by_ip("register"))])
def register(data: RegisterIn, db: Session = Depends(get_db)):
    email = data.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Este e-mail já está cadastrado.")
    user = User(email=email, name=data.name.strip(), password_hash=hash_password(data.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:  # outro cadastro com o mesmo e-mail terminou antes
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Este e-mail já está cadastrado.") from exc
    return TokenOut(token=create_token(user.id, user.token_version or 0), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut, dependencies=[Depends(by_ip("login_ip"))])
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    # Por IP + e-mail: insistir numa conta não bloqueia as outras que saem do mesmo IP.
    check("login", hashed(f"{client_ip(request) or ''}|{data.email.lower()}"))
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha incorretos.")
    return TokenOut(token=create_token(user.id, user.token_version or 0), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user
