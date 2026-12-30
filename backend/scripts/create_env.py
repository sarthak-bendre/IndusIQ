"""Create the two .env files with random passwords. Existing files are kept."""

import secrets
import string
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLACEHOLDER = "change-me"
ALPHABET = string.ascii_letters + string.digits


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
    """Replace each placeholder with its own password."""
    while PLACEHOLDER in text:
        text = text.replace(PLACEHOLDER, new_password(), 1)
    return text


def create_env_file(folder: Path) -> bool:
    target = folder / ".env"
    if target.exists():
        return False
    template = (folder / ".env.example").read_text(encoding="utf-8")
    target.write_text(fill_template(template), encoding="utf-8")
    return True


def main() -> None:
    for folder in (ROOT, ROOT / "backend"):
        created = create_env_file(folder)
        name = (folder / ".env").relative_to(ROOT)
        print(f"{'Created' if created else 'Kept existing'} {name}")


if __name__ == "__main__":
    main()
