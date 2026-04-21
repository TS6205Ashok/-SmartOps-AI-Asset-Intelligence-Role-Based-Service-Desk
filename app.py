"""
Smart Role-Based IT Service Desk & Maintenance Management System

Run: streamlit run app.py
"""

from pathlib import Path
import runpy
import sys
import os


def _launch_prediction_app() -> None:
    project_root = Path(__file__).resolve().parent

    os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"

    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    runpy.run_path(str(project_root / "prediction_app.py"), run_name="__main__")


if __name__ == "__main__":
    _launch_prediction_app()
