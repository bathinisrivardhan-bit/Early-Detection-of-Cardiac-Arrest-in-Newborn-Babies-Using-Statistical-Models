"""Launch the local demo with its in-memory database."""
import argparse
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5075)
    port = parser.parse_args().port
    app = Path(__file__).resolve().with_name("app.py")
    raise SystemExit(subprocess.call([sys.executable, str(app), "runserver", f"127.0.0.1:{port}"]))
