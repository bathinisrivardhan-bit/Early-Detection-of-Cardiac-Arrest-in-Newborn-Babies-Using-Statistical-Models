"""Start the local demo and open its dashboard on Windows."""
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:5075/"

if __name__ == "__main__":
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", 5075))
        except OSError:
            print("Port 5075 is already in use. If the demo is running, open " + URL)
            raise SystemExit(1)
    print("Starting fictional-data demo at " + URL, flush=True)
    print("Keep this window open. Press Ctrl+C to stop.", flush=True)
    process = subprocess.Popen([sys.executable, "-B", str(ROOT / "app.py"), "runserver", "127.0.0.1:5075"], cwd=ROOT)
    (ROOT / '.server.pid').write_text(str(process.pid), encoding='ascii')
    try:
        for _ in range(180):
            if process.poll() is not None:
                raise SystemExit(process.returncode)
            try:
                with urllib.request.urlopen(URL, timeout=1) as response:
                    if response.status == 200:
                        webbrowser.open(URL)
                        break
            except (OSError, urllib.error.URLError):
                time.sleep(0.5)
        raise SystemExit(process.wait())
    except KeyboardInterrupt:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.terminate()
