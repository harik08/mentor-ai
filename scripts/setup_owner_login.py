"""Generate a private owner credential without opening or changing the backup DB."""
import argparse
from pathlib import Path
import secrets
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import set_key
from app.services.auth_service import hash_password


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rotate', action='store_true', help='Replace the local password; existing sessions become invalid')
    args = parser.parse_args()
    destination = ROOT / '.private' / 'owner-login.txt'
    if destination.exists() and not args.rotate:
        print('Owner password already saved locally. Use --rotate to replace it.')
        return
    password = secrets.token_urlsafe(24)
    encoded = hash_password(password)
    destination.parent.mkdir(exist_ok=True)
    destination.write_text('Mentor AI private owner login\nPassword: ' + password + '\n\nKeep this file private. Do not upload or deploy it.\n', encoding='utf-8')
    set_key(str(ROOT / '.env'), 'OWNER_PASSWORD_HASH', encoded)
    print('Owner login configured. Password saved in .private/owner-login.txt; only its salted hash is in .env. Restart the server to use it.')


if __name__ == '__main__':
    main()
