"""Creates or updates the .env file for setup.bat. Never prints the key.

Usage: python setup_env.py [GEMINI_API_KEY]
"""
import secrets
import sys
from pathlib import Path

ENV = Path(__file__).with_name(".env")
EXAMPLE = Path(__file__).with_name(".env.example")


def read_lines() -> list[str]:
    if ENV.exists():
        return ENV.read_text(encoding="utf-8").splitlines()
    return EXAMPLE.read_text(encoding="utf-8").splitlines()


def set_value(lines: list[str], key: str, value: str) -> list[str]:
    out, done = [], False
    for line in lines:
        if line.split("=", 1)[0].strip() == key:
            out.append(f"{key}={value}")
            done = True
        else:
            out.append(line)
    if not done:
        out.append(f"{key}={value}")
    return out


def current(lines: list[str], key: str) -> str:
    for line in lines:
        if line.split("=", 1)[0].strip() == key:
            return line.split("=", 1)[1].strip()
    return ""


def main() -> None:
    lines = read_lines()
    secret = current(lines, "JWT_SECRET")
    if not secret or secret.startswith("change-me"):
        lines = set_value(lines, "JWT_SECRET", secrets.token_hex(32))
    if len(sys.argv) > 1 and sys.argv[1].strip():
        lines = set_value(lines, "GEMINI_API_KEY", sys.argv[1].strip())
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    has_key = bool(current(lines, "GEMINI_API_KEY"))
    print("KEY_PRESENT" if has_key else "KEY_MISSING")


if __name__ == "__main__":
    main()
