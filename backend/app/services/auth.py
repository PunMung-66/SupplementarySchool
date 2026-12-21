from ..errors import Conflict, NotFound, Unauthorized
from ..models import StaffUser
from ..repositories.users import UserRepository
from ..schemas import UserCreate, UserUpdate
from ..security import hash_password, verify_password


class AuthService:
    def __init__(self, users: UserRepository):
        self.users = users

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
        return self.users.save(StaffUser(
            username=data.username, password_hash=hash_password(data.password),
            display_name=data.display_name, role=data.role,
        ))

    def update_user(self, user_id: int, data: UserUpdate) -> StaffUser:
        user = self.users.get(user_id)
        if user is None:
            raise NotFound("ไม่พบผู้ใช้")
        for k, v in data.model_dump(exclude_unset=True).items():
            if k == "password":
                user.password_hash = hash_password(v)
            elif v is not None:
                setattr(user, k, v)
        return self.users.save(user)

    def ensure_admin(self, username: str, display_name: str, password: str) -> StaffUser:
        """Create or reset an admin (used by the CLI)."""
        user = self.users.by_username(username) or StaffUser(username=username, display_name=display_name, role="admin", password_hash="")
        user.password_hash = hash_password(password)
        user.role = "admin"
        user.is_active = True
        return self.users.save(user)
