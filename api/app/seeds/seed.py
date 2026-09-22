"""种子数据：9 张人设卡 + 管理员 + 教师 + 助教 + 2 个演示组（各 3 名学生）。

幂等：按唯一键（username / role_code / team_no）判断，已存在则跳过。
运行：python -m app.seeds.seed（容器启动时自动执行）
"""
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.database import SessionLocal
from app.models import AgentPersona, Team, TeamMember, User
from app.seeds.persona_prompts import PERSONA_SEEDS

DEMO_ACCOUNTS = {
    "admin": "Admin@123456",
    "teacher001": "Teacher@123",
    "ta001": "Ta@123456",
    "stu101": "Stu@1234",
    "stu102": "Stu@1234",
    "stu103": "Stu@1234",
    "stu201": "Stu@1234",
    "stu202": "Stu@1234",
    "stu203": "Stu@1234",
}

TEAMS = [
    {
        "team_no": "G01",
        "name": "第1组·智能校园问答助手",
        "members": [
            ("stu101", "陈一组", True, ["产品", "前端"]),
            ("stu102", "李二组", False, ["后端", "数据库"]),
            ("stu103", "王三组", False, ["算法", "测试"]),
        ],
    },
    {
        "team_no": "G02",
        "name": "第2组·校园二手交易平台",
        "members": [
            ("stu201", "赵四组", True, ["产品", "UI"]),
            ("stu202", "钱五组", False, ["前端", "测试"]),
            ("stu203", "孙六组", False, ["后端", "部署"]),
        ],
    },
]


def seed(db: Session) -> None:
    # ---- 用户 ----
    users: dict[str, User] = {}
    for username, password in DEMO_ACCOUNTS.items():
        user = db.query(User).filter(User.username == username).first()
        if user is None:
            role = (
                "admin" if username == "admin"
                else "teacher" if username.startswith("teacher")
                else "ta" if username.startswith("ta")
                else "student"
            )
            user = User(
                username=username,
                password_hash=hash_password(password),
                real_name={"admin": "系统管理员", "teacher001": "张老师"}.get(
                    username, username.upper()
                ),
                role=role,
                must_change_password=(username == "admin"),
            )
            db.add(user)
            db.flush()
        users[username] = user

    # ---- 助教绑定 ----
    ta = users["ta001"]

    # ---- 课题组 ----
    for spec in TEAMS:
        team = db.query(Team).filter(Team.team_no == spec["team_no"]).first()
        if team is None:
            team = Team(team_no=spec["team_no"], name=spec["name"], ta_id=ta.id, created_by=users["teacher001"].id)
            db.add(team)
            db.flush()
        for username, real_name, is_leader, tags in spec["members"]:
            member = (
                db.query(TeamMember)
                .filter(TeamMember.team_id == team.id, TeamMember.student_id == users[username].id)
                .first()
            )
            if member is None:
                db.add(
                    TeamMember(
                        team_id=team.id,
                        student_id=users[username].id,
                        is_leader=is_leader,
                        skill_tags=tags,
                    )
                )

    # ---- 人设卡 ----
    for p in PERSONA_SEEDS:
        persona = db.query(AgentPersona).filter(AgentPersona.role_code == p["role_code"]).first()
        if persona is None:
            db.add(AgentPersona(**p))

    db.commit()


def main() -> None:
    db = SessionLocal()
    try:
        seed(db)
        print("[seed] done.")
        print("[seed] 演示账号（首次部署请尽快修改密码）：")
        for username, password in DEMO_ACCOUNTS.items():
            print(f"        {username:<12} {password}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
