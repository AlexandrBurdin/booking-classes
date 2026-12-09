"""Launch both services locally and stop them together."""
import subprocess
import sys
import time
from pathlib import Path

if __name__ == "__main__":
    children = []
    exit_code = 0
    try:
        for service, port in [("catalog", "8101"), ("booking", "8100")]:
            children.append(subprocess.Popen([sys.executable, "-m", "uvicorn", service + ":app",
                "--host", "127.0.0.1", "--port", port], cwd=Path(__file__).resolve().parent))
        while all(child.poll() is None for child in children):
            time.sleep(.25)
        exit_code = 1
    except KeyboardInterrupt:
        pass
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            child.wait()
    sys.exit(exit_code)
