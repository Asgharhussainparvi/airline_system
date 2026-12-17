
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Customer
from app.security import Principal, audit, require
from app.schemas import CustomerCreate, CustomerRead

router = APIRouter(prefix="/customers", tags=["Customers"])


@router.post(
    "",
    response_model=CustomerRead,
    status_code=status.HTTP_201_CREATED,
)
def create_customer(
    payload: CustomerCreate,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require("customer.write")),
) -> Customer:
    customer = Customer(**payload.model_dump())

    db.add(customer)

    try:
        db.flush()
        audit(db, principal.id, "customer.created", customer.id)
        db.commit()
        db.refresh(customer)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Customer data violates a database constraint.",
        ) from exc

    return customer


@router.get("", response_model=list[CustomerRead])
def list_customers(
    db: Session = Depends(get_db),
    _: Principal = Depends(require("customer.read")),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    q: str = Query('', max_length=100),
) -> list[Customer]:
    statement = select(Customer).where(Customer.display_name.icontains(q, autoescape=True))
    statement = statement.order_by(Customer.created_at.desc(), Customer.id).offset(offset).limit(limit)
    return list(db.scalars(statement).all())
