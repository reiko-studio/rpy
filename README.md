# rpy — Reiko's Python

`rpy` is a Python runtime and environment manager written in Go. It builds
CPython from source, manages local and shared virtual environments, and runs
commands and `pip` in the environment selected for each project.

Part of **Reiko Studio**.

It brings together source builds like [pyenv](https://github.com/pyenv/pyenv),
project-local environments like [uv](https://docs.astral.sh/uv/), and named
environments shared across projects like
[Anaconda](https://www.anaconda.com/docs/getting-started/working-with-conda/environments).
It uses ordinary Python virtual environments and `pip`, with shell integration
for activation.

It was built around the way its creator, [leogabac](https://github.com/leogabac),
uses Python for research and day-to-day projects.
Some projects need their own dependencies; others use the same scientific
Python setup across several repositories. Keeping a separate environment for
each of those repositories means installing and maintaining the same packages
several times.

With `rpy`, you can choose either approach for each project. The workflow stays
the same: choose a Python interpreter, create an environment, and use it to
install packages and run your code.

## Features

- Managed Python runtimes: `~/.rpy/pythons/<version>`
- Local project environments: `./.venv`
- Shared named environments: `~/.rpy/envs/<name>`
- Shell activation and automatic activation when entering a project

Each project uses one environment at a time. By default, that is the `.venv`
in the project directory. When you select a shared environment, `rpy` records
its name in a small `.rpy-env` file, so you do not need to choose it again each
time you return to the project.

A shared environment is useful when several projects need the same packages.
Changes to it are visible to all projects that use it, so a local `.venv` is a
better fit when dependencies need to evolve independently.

## Requirements

This tool is deliberately Linux-first.

Building `rpy` requires Go 1.26.2 or newer. Managed Python installs are built
from upstream CPython source, so you also need the system build dependencies
for the Python version you want to install.

**For Ubuntu:**
```sh
sudo apt update; sudo apt install make build-essential libssl-dev zlib1g-dev \
libbz2-dev libreadline-dev libsqlite3-dev curl git \
libncursesw5-dev xz-utils tk-dev libxml2-dev libxmlsec1-dev libffi-dev liblzma-dev
```

**For Fedora 22 and above:**
```sh
dnf install make gcc patch zlib-devel bzip2 bzip2-devel readline-devel sqlite sqlite-devel openssl-devel tk-devel libffi-devel xz-devel libuuid-devel gdbm-libs libnsl2
```

**For Arch:**
```sh
sudo pacman -S --needed base-devel openssl zlib xz tk zstd
```

## Install

Run the installer from the repository root:

```sh
python3 install.py
```

The installer checks for Go, builds the binary, and installs it at
`~/.local/bin/rpy`. Run it again after updating the source to rebuild and
replace the binary. It checks which `rpy` your shell will find on `PATH`
and prints the setup command if needed. The system libraries listed above
are needed when building CPython with `rpy py install`.

Run `rpy --version` to check the installed binary's version, Git revision, and
UTC build time. A clean build at a version tag reports that tag. Unreleased builds report the
nearest reachable version tag with a `+` suffix, or `dev` if there is no tag. A plain `go build` reports an unknown build time.

## A First Environment

For a first project, you can use a Python interpreter that is already installed.
From the project directory, create a local environment:

```sh
rpy env create --python python3
```

This creates `./.venv` using `python3` from your `PATH`. You can now install a
package and run Python inside that environment:

```sh
rpy pip install numpy
rpy run python -c "import numpy; print(numpy.__version__)"
```

Both `rpy pip` and `rpy run` use the environment selected for the project,
so these commands work without activating it in your shell.

### Sharing an environment

Suppose several research projects use the same NumPy, pandas, and Matplotlib
setup. You can create a named environment once, then select it for each project:

```sh
rpy env create research --python python3
rpy env register research
rpy pip install numpy pandas matplotlib
```

In another project directory, select the same environment:

```sh
cd ../other-project
rpy env register research
rpy run python -c "import numpy; print(numpy.__version__)"
```

Both projects now use the packages installed in `research`. Each selection is
saved in that project's `.rpy-env` file. To return a project to its own `.venv`,
run `rpy env register local`; create the local environment first if it does not exist.

To keep the selection file out of version control, add it to `.gitignore`:

```sh
printf '\n.rpy-env\n' >> .gitignore
```

## Shell Integration

If you prefer to call `python` and other installed commands directly, shell
integration handles activation for you. Add the appropriate line to your shell
startup file, then reload it or open a new shell:

```sh
# ~/.bashrc
eval "$(rpy shell-init --shell bash)"
```

```sh
# ~/.zshrc
eval "$(rpy shell-init --shell zsh)"
```

```fish
# ~/.config/fish/config.fish
rpy shell-init --shell fish | source
```

Open a new shell or reload your startup file after updating `rpy`.
With integration loaded, entering a project activates its registered
environment or local `.venv`.

```sh
rpy env activate                      # use the saved selection or local .venv
rpy env activate research             # use research temporarily
rpy env activate local                # use .venv temporarily
rpy env register research             # save the project selection
rpy env register research --activate  # save it and activate it now
```

An explicit name with `activate` leaves `.rpy-env` alone. The override
applies in the current shell while you work in that project. Run
`rpy env activate` again to return to the project default.

Without shell integration, the binary prints the activation snippet. For a
one-off activation in Bash or Zsh, evaluate it:

```sh
eval "$(rpy env activate research)"
```

The old `rpy env use` commands are deprecated. Replace `use <name>` with
`register <name>`, and `use <name> --activate` with `activate <name>`.

## Python Runtimes

Install a managed runtime from upstream CPython source:

```sh
rpy py install 3.12.3
rpy env create --python 3.12.3
```

Installation downloads the source from `python.org`, then runs `./configure`,
`make`, and `make install`. The installed interpreter lives under
`~/.rpy/pythons/3.12.3`. Building Python can take a while and requires the system
libraries listed above.

You do not need a managed runtime to use `rpy`. When creating an environment,
`--python` also accepts an interpreter on `PATH` or an explicit path:

```sh
rpy env create --python python3
rpy env create --python /usr/bin/python3
```

List, locate, or remove runtimes:

```sh
rpy py list
rpy py which 3.12.3
rpy py which python3
rpy py remove 3.12.3
```

## Manage Environments

Create a shared environment and select it in one step:

```sh
rpy env create research --python 3.12.3 --use
```

If you need to recreate an environment, use `--force`. This replaces the
existing environment, including its installed packages:

```sh
rpy env create --python 3.12.3 --force
rpy env create research --python 3.12.3 --force
```

To check which environment a project is using, `rpy env info` shows its
metadata and `rpy env path` prints its directory. `rpy env list` shows the local
and shared environments available to the project:

```sh
rpy env info
rpy env path
rpy env list
```

When an environment is no longer needed, remove it by name. Use `local` for
the current project's `.venv`:

```sh
rpy env remove local
rpy env remove research
```

## Run Commands and Manage Packages

`rpy run` puts the selected environment on `PATH` for a command. This is useful
for scripts and tools you want to run without changing your current shell:

```sh
rpy run python --version
rpy run pytest
```

Package installation goes through the environment's Python interpreter:

```sh
rpy pip install -r requirements.txt
rpy pip list
rpy pip freeze
```

`rpy pip` runs `pip` through the selected environment's interpreter.
`rpy freeze` is a shortcut for `rpy pip freeze`.

## Build a Wheel

Run from the Python package directory:

```sh
rpy build --wheel
```

rpy uses the project's selected Python when its environment exists, or the
default Python otherwise. Use `--python` to specify a version, executable name,
or interpreter path. Install the `build` frontend in that interpreter if
prompted. The frontend runs the package build in isolation.

The wheel goes into `dist/`. rpy prints its exact path and a copyable
`rpy tool install` command for packages that expose a CLI.

## Python CLI Tools

Use `rpy tool` for command-line packages you want to run from any project.
Each package gets its own environment under `~/.rpy/tools`. Its declared
commands are linked into `~/.local/bin`, which should be on your `PATH`.

```sh
rpy tool install black
rpy tool install ./reicloud_sync-0.1.0-py3-none-any.whl --python python3
rpy tool list
rpy tool uninstall reicloud-sync
```

The package and command names can differ. For example, `reicloud-sync` can
expose the command `reicloud`. The list shows both names, and uninstall takes
the package name. If a declared command already exists in `~/.local/bin`,
installation reports the conflicting path and leaves the existing command in
place.

For optional extras or companion packages, install them together in the tool's
environment. Repeat `--with` for each additional requirement. Quote extras and
version constraints so your shell passes them through.

```sh
rpy tool install 'package[extra]'
rpy tool install ./mytool-1.0-py3-none-any.whl --extra cloud --extra keyring
rpy tool install ./reicloud_sync-0.1.0-py3-none-any.whl --with keyring
rpy tool install mytool --with 'plugin>=1.0' --with another-plugin
```

Use `--extra` for optional dependency groups declared by the primary package,
including a local wheel. Repeat it for multiple groups. You can combine
`--extra` with `--with` to add separate companion packages.

Only the primary package's commands are exposed in `~/.local/bin`. Companion
packages share its environment and are removed when the tool is uninstalled.
To change an existing tool's extras, uninstall it and install it again with the
desired options.

Omit `--python` to use the default interpreter, or pass a managed version, an
executable name on `PATH`, or a path to Python. The selected interpreter needs
working `venv` support and pip 22.2 or newer in new virtual environments.

## Background Jupyter

Start a server from a shared environment without activating it or changing the
current project's registration. rpy uses JupyterLab when installed, otherwise
Jupyter Notebook. If neither is available, it prints the command to install
either application into that environment. The default Python kernel also needs
`ipykernel`. For example, install JupyterLab and its kernel directly into
`exp` with:

```sh
~/.rpy/envs/exp/bin/python -m pip install jupyterlab ipykernel
```

Then manage the server with:

```sh
rpy env jupyter start exp
rpy env jupyter start exp --dir ~/notebooks --port 8888 --no-browser
rpy env jupyter status exp
rpy env jupyter stop exp
```

The notebook root defaults to your home directory. The server runs detached
and survives closing the terminal. It is not configured to start at login or
after a reboot. Starting again reuses the managed server for that environment,
including its existing directory and port.

The server listens on `127.0.0.1` with token authentication, including when
your existing Jupyter configuration disables authentication. rpy waits for it to
respond before opening its authenticated URL. On a remote host, use
`--no-browser`. Both `start` and `status` print the token, a ready-to-copy
background SSH command, and the browser URL to open on the other computer.
The tunnel uses the actual running server's port automatically.

```sh
rpy env jupyter start exp --no-browser
rpy env jupyter status exp
```

Copy the printed SSH command to the other computer, run it, and open the printed
local browser URL. SSH backgrounds itself after authentication. If the inferred
`user@hostname` is unreachable, supply an address or alias from that computer's
SSH configuration. If local port 8888 is occupied, select another local port.

```sh
rpy env jupyter status exp --ssh-host holo@p16v --local-port 8889
```

You can retrieve these instructions again at any time through `status`.
The local port and SSH host options only change the printed instructions.
Treat authenticated URLs and tokens as credentials.

Runtime records and redacted logs live under
`${XDG_STATE_HOME:-~/.local/state}/rpy/jupyter/<environment>`, with private
permissions. `status` reports the process state, URL, root, and log path.
Only the process recorded and identified as managed by rpy is stopped.
The default kernel, Python (rpy shared), uses the shared environment's Python.
Language-server autodetection is disabled to avoid launching external runtimes
during startup.

If startup fails, check the reported log. An explicitly requested occupied port
causes an error. Omit `--port` to choose an available port. Stale process
records are replaced on the next start. After rebuilding rpy, restart an
existing managed server to use the updated lifecycle code.

Run the lifecycle tests with `go test ./...`. They also require `python3`.
For the real-server integration check, build rpy and supply a shared environment
that already has JupyterLab and ipykernel installed.

```sh
go build -o /tmp/rpy-jupyter .
RPY_TEST_BINARY=/tmp/rpy-jupyter RPY_TEST_ENV="$HOME/.rpy/envs/exp" \
  python3 internal/jupyter/integration_check.py
```

This check uses temporary state, starts a localhost server, runs a kernel,
and stops the server afterwards.

## Diagnostics

If something is not working as expected, start with the built-in checks:

```sh
rpy doctor
```

This checks storage, Python availability, shell integration, the selected
environment, and source-build tools (`make` and `cc`). It can help identify a
missing environment or an incomplete local setup.

## Current Limitations

`rpy` currently focuses on Python runtimes and environment selection. Packages
are managed through `pip`; there is no dependency sync workflow, lockfile, or
environment spec format yet.

- Linux-first, with Python built from source.
- System build dependencies must be installed separately.
- Removing a shared environment does not check other projects for references.

[MIT license](LICENSE)
