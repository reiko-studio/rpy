"""Linux lifecycle helper, executed with the shared environment's interpreter."""
import fcntl
import getpass
import shlex
import socket
import importlib.util
import importlib.metadata
import json
import os
from pathlib import Path
import re
import signal
import secrets
import threading
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import uuid
import webbrowser


def identity(pid):
    try:
        # comm can contain spaces or parentheses.
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        if fields[0] == "Z":
            return None
        return [Path("/proc/sys/kernel/random/boot_id").read_text().strip(), fields[19]]
    except (FileNotFoundError, ProcessLookupError):
        return None


def alive(record):
    return identity(record["pid"]) == record["identity"] and record["identity"] is not None


def save(path, record):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(record))
    temp.chmod(0o600)
    temp.replace(path)


def redact(line):
    line = re.sub(r"(https?://[^\s?]+)\?[^\s]+", r"\1?[redacted]", line)
    return re.sub(r"(?i)(token[=:\s]+)[^\s&]+", r"\1[redacted]", line)


# Add secrets to Jupyter's parsed CLI in-process so CLI precedence applies
# without putting credentials in the operating system's command line.
AUTHENTICATED_LAUNCH = """
import os, runpy, sys
app, mode = sys.argv[1:3]
sys.argv = [app] + sys.argv[3:]
token = os.environ["JUPYTER_TOKEN"]
sys.argv.append("--NotebookApp.token=" + token)
if mode == "modern":
    sys.argv.extend(["--ServerApp.token=" + token, "--IdentityProvider.token=" + token])
runpy.run_module(app, run_name="__main__", alter_sys=True)
"""


def worker(state, nonce):
    runtime = state / nonce
    runtime.mkdir(mode=0o700)
    kernel = runtime / "kernels" / "rpy-shared"
    kernel.mkdir(parents=True, mode=0o700)
    save(kernel / "kernel.json", {
        "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
        "display_name": "Python (rpy shared)", "language": "python",
    })
    token = secrets.token_hex(32)
    env = dict(os.environ, JUPYTER_TOKEN=token, JUPYTER_RUNTIME_DIR=str(runtime),
               JUPYTER_PATH=str(runtime) + os.pathsep + os.environ.get("JUPYTER_PATH", ""),
               PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", ""))
    # The parent writes the launch options before starting us.
    options = json.loads((state / "launch.json").read_text())
    legacy = options["app"] == "notebook" and int(importlib.metadata.version("notebook").split(".")[0]) < 7
    prefix = "--NotebookApp." if legacy else "--ServerApp."
    root_option = "notebook_dir=" if legacy else "root_dir="
    child = subprocess.Popen(
        [sys.executable, "-I", "-c", AUTHENTICATED_LAUNCH, options["app"],
         "legacy" if legacy else "modern", "--no-browser",
         prefix + "ip=127.0.0.1", prefix + "port=" + str(options["port"]),
         prefix + "port_retries=0", prefix + root_option + options["root"],
         prefix + "open_browser=False", "--MappingKernelManager.default_kernel_name=rpy-shared",
         "--LanguageServerManager.autodetect=False", prefix + "password="],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, start_new_session=True,
    )

    def stop(signum, frame):
        child.terminate()
        timer = threading.Timer(8, lambda: child.kill() if child.poll() is None else None)
        timer.daemon = True
        timer.start()

    signal.signal(signal.SIGTERM, stop)
    # Explicit token configuration avoids inherited configs disabling auth.
    with (state / "server.log").open("w") as log:
        os.chmod(state / "server.log", 0o600)
        def copy_log():
            for line in child.stdout:
                log.write(redact(line.replace(token, "[redacted]")))
                log.flush()
        reader = threading.Thread(target=copy_log, daemon=True)
        reader.start()
        code = child.wait()
        reader.join(timeout=0.5)
    import shutil
    shutil.rmtree(runtime)
    return code


def ready(record, state):
    for file in list((state / record["nonce"]).glob("jpserver-*.json")) + list((state / record["nonce"]).glob("nbserver-*.json")):
        try:
            server = json.loads(file.read_text())
            url = server["url"].rstrip("/") + ("/lab" if record.get("app", "jupyterlab") == "jupyterlab" else "/tree")
            token = server["token"]
            if not token:
                continue
            request = urllib.request.Request(
                server["url"].rstrip("/") + "/api",
                headers={"Authorization": "token " + token},
            )
            with urllib.request.urlopen(request, timeout=0.5) as response:
                if response.status == 200:
                    return url + "?token=" + urllib.parse.quote(token)
        except (OSError, ValueError, KeyError):
            pass
    return None


def stop_owned(record):
    # pidfd pins the process, avoiding signaling a reused PID.
    try:
        fd = os.pidfd_open(record["pid"])
    except ProcessLookupError:
        return
    try:
        if alive(record):
            signal.pidfd_send_signal(fd, signal.SIGTERM)
    finally:
        os.close(fd)
    deadline = time.monotonic() + 10
    while alive(record) and time.monotonic() < deadline:
        time.sleep(0.1)
    if alive(record):
        raise RuntimeError("server did not stop; inspect the log and retry")


def print_connection(url, ssh_host="", local_port=8888):
    parsed = urllib.parse.urlsplit(url)
    token = urllib.parse.parse_qs(parsed.query)["token"][0]
    destination = ssh_host or getpass.getuser() + "@" + socket.gethostname()
    local_url = urllib.parse.urlunsplit(
        (parsed.scheme, f"127.0.0.1:{local_port}", parsed.path, parsed.query, "")
    )
    command = shlex.join([
        "ssh", "-fN", "-o", "ExitOnForwardFailure=yes",
        "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3",
        "-L", f"127.0.0.1:{local_port}:127.0.0.1:{parsed.port}", "--", destination,
    ])
    print("URL:", url)
    print("Token:", token)
    print("\nRun on the other computer (SSH stays in the background):")
    print(command)
    print("\nOpen in the browser on the other computer:")
    print(local_url)
    if not ssh_host:
        print("\nIf this hostname is unreachable, use --ssh-host user@address or an SSH alias.")


def main(action, name, directory="", port=0, no_browser=False, ssh_host="", local_port=8888):
    if not 1 <= local_port <= 65535:
        raise RuntimeError("local port must be between 1 and 65535")
    os.umask(0o077)
    base = Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state")))
    state = base / "rpy" / "jupyter" / name
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    state.chmod(0o700)
    with (state / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = state / "server.json"
        try:
            record = json.loads(path.read_text()) if path.exists() else None
            if record and not all(key in record for key in ("pid", "identity", "nonce", "root")):
                raise ValueError("incomplete record")
        except (ValueError, TypeError):
            raise RuntimeError(f"invalid runtime record at {path}; inspect it before removing it")
        running = record is not None and alive(record)
        if action == "stop":
            if running:
                stop_owned(record)
            path.unlink(missing_ok=True)
            print("Stopped" if running else "No running managed server")
            return
        if action == "status":
            print("State:", "running" if running else "stale" if record else "stopped")
            if record:
                print("Notebook root:", record["root"])
                print("Application:", record.get("app", "jupyterlab"))
                print("PID:", record["pid"])
                if running:
                    url = ready(record, state)
                    if url:
                        print_connection(url, ssh_host, local_port)
                    else:
                        print("URL: starting")
            print("Log:", state / "server.log")
            return
        if not running:
            app = next((module for module in ("jupyterlab", "notebook")
                        if importlib.util.find_spec(module) is not None), None)
            if app is None:
                raise RuntimeError(
                    f"JupyterLab and Notebook are missing. Install either with:\n{sys.executable} -m pip install jupyterlab\n"
                    f"or:\n{sys.executable} -m pip install notebook"
                )
            root = Path(directory).expanduser().resolve() if directory else Path.home()
            if not root.is_dir():
                raise RuntimeError(f"notebook directory does not exist: {root}")
            if not 0 <= port <= 65535:
                raise RuntimeError("port must be between 1 and 65535, or 0 for automatic selection")
            nonce = uuid.uuid4().hex
            save(state / "launch.json", {"root": str(root), "port": port, "app": app})
            process = subprocess.Popen(
                [sys.executable, "-I", "-c", Path(__file__).read_text()
                 if "__file__" in globals() else "SOURCE = " + repr(SOURCE) + "\n" + SOURCE, "worker", str(state), nonce],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True, close_fds=True,
            )
            record = {"pid": process.pid, "identity": identity(process.pid),
                      "nonce": nonce, "root": str(root), "app": app}
            save(path, record)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and alive(record):
            url = ready(record, state)
            if url:
                print_connection(url, ssh_host, local_port)
                print("Notebook root:", record["root"])
                print("Log:", state / "server.log")
                if not no_browser:
                    webbrowser.open(url)
                return
            time.sleep(0.2)
        stop_owned(record)
        path.unlink(missing_ok=True)
        raise RuntimeError(f"JupyterLab startup failed. See {state / 'server.log'}")


if __name__ == "__main__":
    try:
        if sys.argv[1] == "worker":
            sys.exit(worker(Path(sys.argv[2]), sys.argv[3]))
        main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), "--no-browser" in sys.argv, sys.argv[5], int(sys.argv[6]))
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
