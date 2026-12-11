from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy import func
from sqlalchemy.orm import Session
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import hashlib
import logging
import os
import secrets
import smtplib
import ssl
from typing import Optional
from jose import jwt, JWTError
import bcrypt
from urllib.parse import quote

from app.database.database import get_db
from app.models.models import PasswordResetToken, Usuario
from pydantic import BaseModel, Field, field_validator

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = logging.getLogger(__name__)

# Configuración de seguridad
SECRET_KEY = "tu_clave_secreta_super_segura_cambiala_en_produccion_12345"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 480  # 8 horas

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/auth/login")

# Schemas
class Token(BaseModel):
    access_token: str
    token_type: str
    username: str
    role: str
    empleado_id: Optional[int] = None

class TokenData(BaseModel):
    username: Optional[str] = None

class UserCreate(BaseModel):
    username: str
    password: str
    nombre_completo: str
    role: str = "vendedor"  # admin | vendedor | cobrador (solo admin puede asignar)
    empleado_id: Optional[int] = None
    dni: Optional[str] = None
    telefono: Optional[str] = None
    direccion: Optional[str] = None
    email: Optional[str] = None

class UserResponse(BaseModel):
    id: int
    username: str
    nombre_completo: str
    role: str
    empleado_id: Optional[int] = None
    dni: Optional[str] = None
    telefono: Optional[str] = None
    direccion: Optional[str] = None
    email: Optional[str] = None
    
    class Config:
        from_attributes = True

# Funciones de utilidad
def verify_password(plain_password, hashed_password):
    return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))

def get_password_hash(password):
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="No se pudo validar las credenciales",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")  # type: ignore
        if username is None:
            raise credentials_exception
        token_data = TokenData(username=username)
    except JWTError:
        raise credentials_exception
    
    user = db.query(Usuario).filter(Usuario.username == token_data.username).first()
    if user is None:
        raise credentials_exception
    return user

# Rutas
def require_admin(current_user: Usuario = Depends(get_current_user)):
    if getattr(current_user, 'role', 'admin') != 'admin':
        raise HTTPException(status_code=403, detail="Solo administradores pueden crear usuarios")
    return current_user

@router.post("/admin/create-user", response_model=UserResponse)
def admin_create_user(user: UserCreate, db: Session = Depends(get_db), admin: Usuario = Depends(require_admin)):
    db_user = db.query(Usuario).filter(Usuario.username == user.username).first()
    if db_user:
        raise HTTPException(status_code=400, detail="El usuario ya existe")
    email = user.email.strip().lower() if user.email else None
    if email and db.query(Usuario).filter(func.lower(Usuario.email) == email).first():
        raise HTTPException(status_code=400, detail="Ese correo ya está asociado a otro usuario")
    if user.role not in ("admin", "vendedor", "cobrador"):
        raise HTTPException(status_code=400, detail="Rol inválido")
    hashed_password = get_password_hash(user.password)
    new_user = Usuario(
        username=user.username,
        hashed_password=hashed_password,
        nombre_completo=user.nombre_completo,
        role=user.role,
        empleado_id=user.empleado_id,
        dni=user.dni,
        telefono=user.telefono,
        direccion=user.direccion,
        email=email
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

@router.post("/login", response_model=Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = get_user_by_login(db, form_data.username)
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "username": user.username,
        "role": getattr(user, 'role', 'admin'),
        "empleado_id": getattr(user, 'empleado_id', None)
    }

@router.get("/me", response_model=UserResponse)
def read_users_me(current_user: Usuario = Depends(get_current_user)):
    return current_user

@router.get("/usuarios", response_model=list[UserResponse])
def list_usuarios(db: Session = Depends(get_db), admin: Usuario = Depends(require_admin)):
    usuarios = db.query(Usuario).all()
    return usuarios

class UserUpdate(BaseModel):
    nombre_completo: Optional[str] = None
    dni: Optional[str] = None
    telefono: Optional[str] = None
    direccion: Optional[str] = None
    email: Optional[str] = None
    password: Optional[str] = None  # permitir cambio de contraseña

class PasswordResetRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)

class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=8, max_length=72)

    @field_validator("new_password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("La contraseña no puede superar 72 bytes.")
        return value

def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)

def get_user_by_login(db: Session, identifier: str):
    identifier = identifier.strip()
    user = db.query(Usuario).filter(Usuario.username == identifier).first()
    if user:
        return user

    matches = (
        db.query(Usuario)
        .filter(func.lower(Usuario.email) == identifier.lower())
        .limit(2)
        .all()
    )
    return matches[0] if len(matches) == 1 else None

def get_smtp_settings():
    host = os.getenv("SMTP_HOST")
    username = os.getenv("SMTP_USER")
    password = os.getenv("SMTP_PASSWORD")
    sender = os.getenv("SMTP_FROM") or username
    try:
        port = int(os.getenv("SMTP_PORT", "587"))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="La configuración SMTP no es válida.",
        ) from exc

    if not 1 <= port <= 65535:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="La configuración SMTP no es válida.",
        )
    if not host or not username or not password or not sender:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El envío de correo para recuperar contraseñas no está configurado.",
        )
    return host, port, username, password, sender

def send_password_reset_email(email: str, reset_url: str, smtp_settings):
    host, port, username, password, sender = smtp_settings
    message = EmailMessage()
    message["Subject"] = "Restablecer contraseña de T-Presto"
    message["From"] = sender
    message["To"] = email
    message.set_content(
        "Recibimos una solicitud para restablecer la contraseña de tu cuenta.\n\n"
        f"Usa este enlace dentro de los próximos 30 minutos:\n{reset_url}\n\n"
        "Si no solicitaste este cambio, puedes ignorar este correo."
    )

    try:
        context = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=15, context=context) as server:
                server.login(username, password)
                server.send_message(message)
        else:
            with smtplib.SMTP(host, port, timeout=15) as server:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                server.login(username, password)
                server.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        logger.exception("No se pudo enviar el correo de restablecimiento.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo enviar el correo. Verifica la configuración SMTP.",
        ) from exc

def hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

@router.post("/forgot-password")
def forgot_password(request: PasswordResetRequest, db: Session = Depends(get_db)):
    email = request.email.strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=422, detail="Ingresa un correo válido.")

    smtp_settings = get_smtp_settings()
    users = (
        db.query(Usuario)
        .filter(func.lower(Usuario.email) == email)
        .limit(2)
        .all()
    )
    if len(users) == 1:
        user = users[0]
        token = secrets.token_urlsafe(32)
        token_hash = hash_reset_token(token)
        now = utc_now()
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id
        ).delete(synchronize_session=False)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=token_hash,
                expires_at=now + timedelta(minutes=30),
            )
        )
        db.commit()

        frontend_url = os.getenv("FRONTEND_URL", "http://localhost:3000").rstrip("/")
        reset_url = f"{frontend_url}/login?reset_token={quote(token, safe='')}"
        try:
            send_password_reset_email(email, reset_url, smtp_settings)
        except HTTPException:
            db.query(PasswordResetToken).filter(
                PasswordResetToken.token_hash == token_hash
            ).delete(synchronize_session=False)
            db.commit()
            raise

    return {
        "message": "Si el correo está registrado, recibirás un enlace para restablecer la contraseña."
    }

@router.post("/reset-password")
def reset_password(request: PasswordResetConfirm, db: Session = Depends(get_db)):
    token_hash = hash_reset_token(request.token)
    now = utc_now()
    reset_record = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
        .first()
    )
    if not reset_record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El enlace no es válido o venció. Solicita uno nuevo.",
        )

    user = db.query(Usuario).filter(Usuario.id == reset_record.user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El enlace no es válido o venció. Solicita uno nuevo.",
        )

    user.hashed_password = get_password_hash(request.new_password)
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id
    ).update(
        {"used_at": now},
        synchronize_session=False,
    )
    db.commit()
    return {"message": "La contraseña se restableció correctamente."}

@router.put("/me", response_model=UserResponse)
def update_me(datos: UserUpdate, db: Session = Depends(get_db), current_user: Usuario = Depends(get_current_user)):
    cambios = datos.model_dump(exclude_unset=True)
    if 'password' in cambios:
        hashed = get_password_hash(cambios.pop('password'))
        setattr(current_user, 'hashed_password', hashed)
    if 'email' in cambios and cambios['email']:
        email = cambios['email'].strip().lower()
        existing_email = (
            db.query(Usuario)
            .filter(
                func.lower(Usuario.email) == email,
                Usuario.id != current_user.id,
            )
            .first()
        )
        if existing_email:
            raise HTTPException(status_code=400, detail="Ese correo ya está asociado a otro usuario.")
        cambios['email'] = email
    for k, v in cambios.items():
        setattr(current_user, k, v)
    db.commit()
    db.refresh(current_user)
    return current_user

@router.post("/logout")
def logout():
    return {"message": "Sesión cerrada exitosamente"}
