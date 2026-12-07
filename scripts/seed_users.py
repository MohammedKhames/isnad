"""Create the demo users: 2 tenants x 3 roles. Safe to run again (existing users are skipped).

Run:  uv run python scripts/seed_users.py
All demo passwords are "isnad123" — fine for a local demo, never for production.
"""
from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.security import hash_password  # noqa: E402
from app.db import get_session, init_db  # noqa: E402
from app.models import User  # noqa: E402

DEMO_PASSWORD = "isnad123"
USERS = [
    # username          tenant      role
    ("nile_employee", "nile_co", "employee"),
    ("nile_manager", "nile_co", "manager"),
    ("nile_admin", "nile_co", "admin"),
    ("gulf_employee", "gulf_co", "employee"),
    ("gulf_manager", "gulf_co", "manager"),
    ("gulf_admin", "gulf_co", "admin"),
]


def main() -> None:
    init_db()
    with get_session() as session:
        for username, tenant, role in USERS:
            if session.scalars(select(User).where(User.username == username)).first():
                print(f"exists   {username}")
                continue
            session.add(User(username=username, password_hash=hash_password(DEMO_PASSWORD),
                             tenant=tenant, role=role))
            print(f"created  {username:<15} tenant={tenant:<8} role={role}")
        session.commit()
    print(f'\nPassword for all demo users: "{DEMO_PASSWORD}"')


if __name__ == "__main__":
    main()
