"""Runs model-written Python inside the sandbox process. Not imported by the app: sandbox.py starts it.

Usage: python -I sandbox_runner.py <code_file>
The working directory is a fresh temporary folder. The code is expected to save output.png there.
"""
import builtins
import socket
import sys

ALLOWED_TOP_LEVEL = {
    "matplotlib", "numpy", "math", "random", "datetime", "collections", "itertools",
    "statistics", "json", "colorsys", "functools", "string", "textwrap", "decimal", "fractions",
}
USER_FILE = sys.argv[1]
_real_import = builtins.__import__


def _guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
    # Only imports written in the user's own code are checked. Libraries import what they need freely.
    caller = (globals or {}).get("__name__")
    if caller == "user_code" and level == 0 and name.split(".")[0] not in ALLOWED_TOP_LEVEL:
        raise ImportError(f"import of '{name}' is not allowed in this sandbox")
    return _real_import(name, globals, locals, fromlist, level)


def _no_network(*_args, **_kwargs):
    raise OSError("network access is blocked in this sandbox")


def main() -> int:
    import matplotlib

    matplotlib.use("Agg")
    builtins.__import__ = _guarded_import
    socket.socket = _no_network  # type: ignore[assignment]
    socket.create_connection = _no_network  # type: ignore[assignment]
    socket.getaddrinfo = _no_network  # type: ignore[assignment]

    with open(USER_FILE, "r", encoding="utf-8") as handle:
        source = handle.read()
    scope = {"__name__": "user_code"}
    exec(compile(source, "<model code>", "exec"), scope)  # noqa: S102 - the whole point of this file

    import os

    if not os.path.exists("output.png"):
        import matplotlib.pyplot as plt

        if plt.get_fignums():
            plt.savefig("output.png", dpi=150, bbox_inches="tight")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException as exc:  # report the error text only; the parent shows it to the model
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
