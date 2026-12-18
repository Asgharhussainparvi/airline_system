import getpass

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select, text

from app.accounts import User, UserRole
from app.db import SessionLocal
from app.security import audit, hash_password, now


def main() -> None:
    try:
        email = validate_email(input("Administrator email: ").strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError as exc:
        raise SystemExit("Supply a valid email address.") from exc
    password = getpass.getpass("Administrator password (12–128 characters): ")
    if not 12 <= len(password) <= 128 or password != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords must match and contain 12–128 characters.")

    with SessionLocal.begin() as db:
        db.execute(text("SELECT pg_advisory_xact_lock(742190510)"))
        if db.scalar(select(UserRole.user_id).where(UserRole.role == "admin").limit(1)):
            raise SystemExit("An administrator already exists.")
        if db.scalar(select(User.id).where(User.email == email)):
            raise SystemExit("Choose an email address without an existing account.")
        admin = User(email=email, password_hash=hash_password(password), verified_at=now())
        db.add(admin)
        db.flush()
        db.add(UserRole(user_id=admin.id, role="admin"))
        audit(db, admin.id, "administrator.bootstrapped", admin.id)
    print("Administrator created.")


if __name__ == "__main__":
    main()
