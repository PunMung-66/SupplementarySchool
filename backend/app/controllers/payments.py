from fastapi import APIRouter

from ..deps import AdminDep, NowDep, PaymentServiceDep, StaffDep
from ..schemas import CoverageOut, OutstandingOut, PaymentBoardRow, PaymentIn, PaymentOut, VisitPaidIn, VisitPaymentsOut, VoidIn

router = APIRouter(prefix="/api", tags=["payments"])


@router.post("/enrollments/{enrollment_id}/payments", response_model=PaymentOut, status_code=201)
def record_payment(enrollment_id: int, data: PaymentIn, user: StaffDep, svc: PaymentServiceDep, now: NowDep):
    """Money received for a package (full or an installment)."""
    return svc.record(enrollment_id, data, user.id, now)


@router.get("/enrollments/{enrollment_id}/coverage", response_model=CoverageOut)
def coverage(enrollment_id: int, _: StaffDep, svc: PaymentServiceDep, now: NowDep):
    """Payments of a package and which used classes they cover (FIFO)."""
    return svc.coverage(enrollment_id, now)


@router.post("/payments/{payment_id}/void", response_model=PaymentOut)
def void_payment(payment_id: int, data: VoidIn, user: AdminDep, svc: PaymentServiceDep, now: NowDep):
    """Payments are never deleted; voiding keeps who/when/why. Owner only."""
    return svc.void(payment_id, data, user.id, now)


@router.put("/payments/{payment_id}", response_model=PaymentOut)
def update_payment(payment_id: int, data: PaymentIn, _: StaffDep, svc: PaymentServiceDep, now: NowDep):
    """Fix a payment (amount, date, method, note). No edit history is kept."""
    return svc.update(payment_id, data, now)


@router.delete("/payments/{payment_id}", status_code=204)
def delete_payment(payment_id: int, _: StaffDep, svc: PaymentServiceDep):
    """Delete a payment for good."""
    svc.delete(payment_id)


@router.get("/payments/students", response_model=list[PaymentBoardRow])
def payment_board(_: StaffDep, svc: PaymentServiceDep, now: NowDep, all: bool = False, q: str | None = None):
    """Payments page: students who still owe (all=true: everyone with a course)."""
    return svc.board(now, all, q)


@router.get("/payments/outstanding", response_model=list[OutstandingOut])
def outstanding(_: StaffDep, svc: PaymentServiceDep, now: NowDep):
    """Students who still owe money or have taken classes not paid for yet."""
    return svc.outstanding(now)


@router.get("/attendance/{attendance_id}/payments", response_model=VisitPaymentsOut)
def visit_payments(attendance_id: int, _: StaffDep, svc: PaymentServiceDep):
    """A per-visit charge (pay-per-visit fee or overflow of a course check-in) and its payments."""
    return svc.visit_detail(attendance_id)


@router.post("/attendance/{attendance_id}/payments", response_model=PaymentOut, status_code=201)
def record_visit_payment(attendance_id: int, data: PaymentIn, user: StaffDep, svc: PaymentServiceDep, now: NowDep):
    """Money received for a per-visit charge (full or part)."""
    return svc.record_visit(attendance_id, data, user.id, now)


@router.put("/attendance/{attendance_id}/paid", response_model=VisitPaymentsOut)
def set_visit_paid(attendance_id: int, data: VisitPaidIn, user: StaffDep, svc: PaymentServiceDep, now: NowDep):
    """The "Paid" tick of a per-visit charge: paid in full now, or not paid (its payments are deleted)."""
    return svc.set_visit_paid(attendance_id, data, user.id, now)
