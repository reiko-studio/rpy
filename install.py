#!/usr/bin/env python3
"""Build and install rpy in ~/.local/bin."""

from datetime import datetime, timezone
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile


def build_flags(repo):
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    flags = f"-X rpy/cmd.builtAt={timestamp}"
    if shutil.which("git"):
        status = subprocess.run(
            ["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True
        )
        tag = subprocess.run(
            ["git", "describe", "--tags", "--abbrev=0", "--match", "v[0-9]*"],
            cwd=repo, capture_output=True, text=True,
        )
        if tag.returncode == 0:
            version = tag.stdout.strip()
            exact = subprocess.run(
                ["git", "describe", "--tags", "--exact-match", "--match", "v[0-9]*"],
                cwd=repo, capture_output=True, text=True,
            )
            if exact.returncode != 0 or status.returncode != 0 or status.stdout:
                version += "+"
            else:
                version = exact.stdout.strip()
            flags += f" -X rpy/cmd.releaseVersion={version}"
    return flags


def main():
    repo = Path(__file__).resolve().parent
    go = shutil.which("go")
    if go is None:
        print("Go is required. Install the version specified in go.mod or newer.", file=sys.stderr)
        return 1

    flags = build_flags(repo)
    bin_dir = Path.home() / ".local" / "bin"
    target = bin_dir / "rpy"
    try:
        bin_dir.mkdir(parents=True, exist_ok=True)
        # Build beside the destination so a failed build leaves the old binary intact.
        with tempfile.TemporaryDirectory(prefix=".rpy-build-", dir=bin_dir) as temp:
            binary = Path(temp) / "rpy"
            subprocess.run([go, "build", "-ldflags", flags, "-o", str(binary), "."], cwd=repo, check=True)
            os.replace(binary, target)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Could not install rpy: {exc}", file=sys.stderr)
        return 1

    print(f"Installed {target}", flush=True)
    subprocess.run([str(target), "--version"], check=True)
    found = shutil.which("rpy")
    if found is None or Path(found).resolve() != target.resolve():
        if found:
            print(f"Your PATH currently finds {found} first.")
        shell = Path(os.environ.get("SHELL", "")).name
        path = shlex.quote(str(bin_dir))
        if shell == "fish":
            print(f"Run: fish_add_path --move {path}")
        else:
            print(f'Add this to your shell startup file: export PATH={path}:"$PATH"')
    else:
        print("Your PATH resolves to the installed binary.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
