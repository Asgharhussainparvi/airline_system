"""Remove expired authentication records using the configured application database."""

from sqlalchemy import delete

from app.accounts import AuthLimit, LoginSession, PasswordToken
from app.db import SessionLocal
from app.security import now


def main() -> None:
    cutoff = now()
    with SessionLocal.begin() as db:
        for model in (AuthLimit, LoginSession, PasswordToken):
            count = db.execute(delete(model).where(model.expires_at < cutoff)).rowcount
            print(f"{model.__tablename__}: {count} expired records removed")


if __name__ == "__main__":
    main()
