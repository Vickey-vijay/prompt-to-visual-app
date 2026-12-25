"""Runs model-written Python inside the sandbox process. Not imported by the app: sandbox.py starts it.

Usage: python -I sandbox_runner.py <code_file> <mode>     (mode is "chart" or "video")
The working directory is a fresh temporary folder.
- chart: the code is expected to save output.png there.
- video: the code defines make_frame(t) returning a Pillow image, plus DURATION (seconds) and FPS.
         The frames are written as frame_0000.png ... and meta.json; the parent turns them into an MP4 with ffmpeg.
"""
import builtins
import io
import json
import os
import socket
import sys

ALLOWED_TOP_LEVEL = {
    "matplotlib", "numpy", "PIL", "math", "random", "datetime", "collections", "itertools",
    "statistics", "json", "colorsys", "functools", "string", "textwrap", "decimal", "fractions",
}
USER_FILE = sys.argv[1]
MODE = sys.argv[2] if len(sys.argv) > 2 else "chart"
MAX_SECONDS = int(os.environ.get("VIDEO_MAX_SECONDS", "10"))
MAX_FPS, MAX_FRAMES, MAX_W, MAX_H = 24, 240, 1280, 720
WORK = os.path.realpath(os.getcwd())
_real_import = builtins.__import__
_real_open = io.open


def _guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
    # Only imports written in the user's own code are checked. Libraries import what they need freely.
    caller = (globals or {}).get("__name__")
    if caller == "user_code" and level == 0 and name.split(".")[0] not in ALLOWED_TOP_LEVEL:
        raise ImportError(f"import of '{name}' is not allowed in this sandbox")
    return _real_import(name, globals, locals, fromlist, level)


def _guarded_open(file, mode="r", *args, **kwargs):
    # Writing is allowed only inside the temporary working folder, whoever asks (user code or a library).
    if isinstance(file, (str, bytes, os.PathLike)) and any(flag in str(mode) for flag in "wax+"):
        target = os.path.realpath(os.fsdecode(file))
        try:
            inside = os.path.commonpath([target, WORK]) == WORK
        except ValueError:  # a different drive
            inside = False
        if not inside:
            raise PermissionError("writing outside the working folder is not allowed in this sandbox")
    return _real_open(file, mode, *args, **kwargs)


def _no_network(*_args, **_kwargs):
    raise OSError("network access is blocked in this sandbox")


def _fail(message: str) -> None:
    print(message, file=sys.stderr)
    sys.exit(1)


def run_video(scope: dict) -> None:
    from PIL import Image

    make_frame = scope.get("make_frame")
    if not callable(make_frame):
        _fail("The video code must define a function make_frame(t) that returns a Pillow image.")
    duration, fps = scope.get("DURATION", 3), scope.get("FPS", 12)
    if not isinstance(duration, (int, float)) or not isinstance(fps, (int, float)) or duration <= 0 or fps < 1:
        _fail("DURATION must be a positive number of seconds and FPS a number of at least 1.")
    if duration > MAX_SECONDS:
        _fail(f"The video is {duration} seconds long. The limit is {MAX_SECONDS} seconds.")
    fps = int(fps)
    if fps > MAX_FPS:
        _fail(f"FPS is {fps}. The limit is {MAX_FPS} frames per second.")
    frames = max(1, int(duration * fps))
    if frames > MAX_FRAMES:
        _fail(f"The video would have {frames} frames. The limit is {MAX_FRAMES}.")
    size = None
    for index in range(frames):
        image = make_frame(index / fps)
        if not isinstance(image, Image.Image):
            _fail("make_frame(t) must return a Pillow image (for example Image.new(...)).")
        image = image.convert("RGB")
        if size is None:
            size = image.size
            if size[0] > MAX_W or size[1] > MAX_H or size[0] < 64 or size[1] < 64:
                _fail(f"The frame size is {size[0]}x{size[1]}. It must be between 64x64 and {MAX_W}x{MAX_H}.")
        elif image.size != size:
            _fail("Every frame must have the same size.")
        image.save(f"frame_{index:04d}.png")
    with _real_open("meta.json", "w", encoding="utf-8") as handle:
        json.dump({"fps": fps, "frames": frames, "width": size[0], "height": size[1]}, handle)


def main() -> int:
    import matplotlib

    matplotlib.use("Agg")
    builtins.__import__ = _guarded_import
    builtins.open = _guarded_open
    io.open = _guarded_open
    socket.socket = _no_network  # type: ignore[assignment]
    socket.create_connection = _no_network  # type: ignore[assignment]
    socket.getaddrinfo = _no_network  # type: ignore[assignment]

    with _real_open(USER_FILE, "r", encoding="utf-8") as handle:
        source = handle.read()
    scope = {"__name__": "user_code"}
    exec(compile(source, "<model code>", "exec"), scope)  # noqa: S102 - the whole point of this file

    if MODE == "video":
        run_video(scope)
        return 0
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
