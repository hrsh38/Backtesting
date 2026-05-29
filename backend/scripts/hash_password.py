"""Generate a bcrypt hash for APP_PASSWORD_HASH.

Usage (from the repo root, with the backend venv active):

    python -m backend.scripts.hash_password            # prompts (hidden input)
    python -m backend.scripts.hash_password "mypass"   # password as argument

Copy the printed hash into your .env as APP_PASSWORD_HASH=...
Wrap it in single quotes in .env so the '$' characters are not interpreted.
"""

import getpass
import sys

from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def main() -> None:
    if len(sys.argv) > 1:
        password = sys.argv[1]
    else:
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Confirm: "):
            print("Passwords do not match.", file=sys.stderr)
            raise SystemExit(1)

    if not password:
        print("Password must not be empty.", file=sys.stderr)
        raise SystemExit(1)

    print(pwd_context.hash(password))


if __name__ == "__main__":
    main()
