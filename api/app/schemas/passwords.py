from app.config import settings


def validate_new_password(value: str) -> str:
    if settings.APP_ENV == "production" and (
        len(value) < 12 or len(set(value)) < 8 or value in {
            "Admin@123456", "Teacher@123", "Ta@123456", "Stu@1234",
        } or value.startswith("change-me")
    ):
        raise ValueError("生产账号密码须至少12位，避免重复字符和公开示例密码")
    return value
