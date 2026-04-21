"""
Initialize the Smart Service Desk database schema.

Run: python setup_db.py
"""

from pathlib import Path
import sys


def main() -> None:
    project_root = Path(__file__).resolve().parent
    service_desk_dir = project_root / "service_desk"

    if str(service_desk_dir) not in sys.path:
        sys.path.insert(0, str(service_desk_dir))

    from database import init_db

    init_db()


if __name__ == "__main__":
    main()
