"""Create the two .env files with random passwords.

Existing values are kept. Settings added to a template later are added to the file.
"""

import re
import secrets
import string
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ALPHABET = string.ascii_letters + string.digits
# "change-me-long" marks a signing key, which needs more characters than a password.
PLACEHOLDER = re.compile(r"change-me(-long)?")


def new_password(length: int = 24) -> str:
    """Letters and digits only, so no quoting is needed in SQL, YAML or a shell."""
    while True:
        password = "".join(secrets.choice(ALPHABET) for _ in range(length))
        if (
            password[0].isalpha()
            and any(c.islower() for c in password)
            and any(c.isupper() for c in password)
            and any(c.isdigit() for c in password)
        ):
            return password


def fill_template(text: str) -> str:
    """Replace each placeholder with its own random value."""
    return PLACEHOLDER.sub(lambda match: new_password(64 if match[1] else 24), text)


def setting_names(text: str) -> list[str]:
    return re.findall(r"^([A-Z_]+)=", text, flags=re.MULTILINE)


def create_env_file(folder: Path) -> str:
    """Create or complete one .env file, and say what was done."""
    target = folder / ".env"
    template = (folder / ".env.example").read_text(encoding="utf-8")
    if not target.exists():
        target.write_text(fill_template(template), encoding="utf-8")
        return "Created"

    current = target.read_text(encoding="utf-8")
    missing = [name for name in setting_names(template) if name not in setting_names(current)]
    if not missing:
        return "Kept existing"
    lines = [line for line in template.splitlines() if line.partition("=")[0] in missing]
    target.write_text(current.rstrip("\n") + "\n" + fill_template("\n".join(lines)) + "\n", encoding="utf-8")
    return f"Added {', '.join(missing)} to"


def main() -> None:
    for folder in (ROOT, ROOT / "backend"):
        print(f"{create_env_file(folder)} {(folder / '.env').relative_to(ROOT)}")


if __name__ == "__main__":
    main()
