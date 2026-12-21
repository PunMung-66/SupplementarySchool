from ..errors import Conflict, Invalid, NotFound, Unauthorized
from ..models import StaffUser
from ..repositories.schedule import TeacherRepository
from ..repositories.users import UserRepository
from ..schemas import UserCreate, UserUpdate
from ..security import hash_password, verify_password


class AuthService:
    def __init__(self, users: UserRepository, teachers: TeacherRepository | None = None):
        self.users = users
        self.teachers = teachers

    def _check_teacher_link(self, role: str, teacher_id: int | None) -> None:
        if role == "teacher" and teacher_id is None:
            raise Invalid("บัญชีครูต้องผูกกับรายชื่อครู")
        if teacher_id is not None and (self.teachers is None or self.teachers.get(teacher_id) is None):
            raise NotFound("ไม่พบครู")

    def authenticate(self, username: str, password: str) -> StaffUser:
        user = self.users.by_username(username.strip())
        if user is None or not user.is_active or not verify_password(password, user.password_hash):
            raise Unauthorized("ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง")
        return user

    def list_users(self) -> list[StaffUser]:
        return self.users.list_all()

    def create_user(self, data: UserCreate) -> StaffUser:
        if self.users.by_username(data.username):
            raise Conflict("ชื่อผู้ใช้นี้มีอยู่แล้ว")
        self._check_teacher_link(data.role, data.teacher_id)
        return self.users.save(StaffUser(
            username=data.username, password_hash=hash_password(data.password),
            display_name=data.display_name, role=data.role, teacher_id=data.teacher_id,
        ))

    def update_user(self, user_id: int, data: UserUpdate) -> StaffUser:
        user = self.users.get(user_id)
        if user is None:
            raise NotFound("ไม่พบผู้ใช้")
        values = data.model_dump(exclude_unset=True)
        stays_admin = values.get("role", user.role) == "admin" and values.get("is_active", user.is_active) is not False
        if user.role == "admin" and user.is_active and not stays_admin and self.users.active_admin_count() <= 1:
            raise Conflict("ต้องมีผู้ดูแลระบบที่ใช้งานได้อย่างน้อย 1 คน")
        for k, v in values.items():
            if k == "password":
                user.password_hash = hash_password(v)
            elif v is not None or k == "teacher_id":
                setattr(user, k, v)
        self._check_teacher_link(user.role, user.teacher_id)
        return self.users.save(user)

    def ensure_admin(self, username: str, display_name: str, password: str) -> StaffUser:
        """Create or reset an admin (used by the CLI)."""
        user = self.users.by_username(username) or StaffUser(username=username, display_name=display_name, role="admin", password_hash="")
        user.password_hash = hash_password(password)
        user.role = "admin"
        user.is_active = True
        return self.users.save(user)
