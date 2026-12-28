"""Login, current user, password change, and staff account management."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..schemas import ChangePasswordIn, LoginIn, LoginOut, UserCreate, UserOut, UserUpdate
from ..security import (clear_failures, create_token, get_current_user, hash_password, record_failure,
                        require_roles, too_many_failures, validate_new_password, verify_password)

router = APIRouter(tags=["auth"])


@router.post("/auth/login", response_model=LoginOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    username = body.username.strip()
    if too_many_failures(username):
        raise HTTPException(429, "Too many failed attempts. Try again in 5 minutes.")
    user = db.query(User).filter(User.username == username).first()
    if user is None:  # students may type their USN in lower case
        user = db.query(User).filter(User.username == username.upper()).first()
    if user is None or not verify_password(body.password, user.password_hash):
        record_failure(username)
        raise HTTPException(401, "Invalid username or password")
    if not user.is_active:
        raise HTTPException(403, "This account has been disabled")
    clear_failures(username)
    return {"access_token": create_token(user), "user": user}


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/auth/change-password")
def change_password(body: ChangePasswordIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    if body.current_password == body.new_password:
        raise HTTPException(400, "New password must be different")
    validate_new_password(body.new_password)
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    db.commit()
    return {"message": "Password changed"}


@router.get("/users", response_model=list[UserOut])
def list_users(_: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    return db.query(User).filter(User.role != "student").order_by(User.role, User.username).all()


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    validate_new_password(body.password)
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(409, f"Username '{body.username}' already exists")
    user = User(username=body.username, full_name=body.full_name, role=body.role,
                password_hash=hash_password(body.password), must_change_password=True)
    db.add(user)
    db.commit()
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, admin: User = Depends(require_roles("admin")),
                db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None or user.role == "student":
        raise HTTPException(404, "Staff user not found")
    if body.is_active is False and user.id == admin.id:
        raise HTTPException(400, "You cannot disable your own account")
    if body.full_name is not None:
        user.full_name = body.full_name
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.new_password:
        validate_new_password(body.new_password)
        user.password_hash = hash_password(body.new_password)
        user.must_change_password = True
    db.commit()
    return user
