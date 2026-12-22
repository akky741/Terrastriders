"""Safely reset an existing TerraStriders admin password without deleting site data."""
import sqlite3
import shutil
from datetime import datetime
from getpass import getpass
from pathlib import Path
from werkzeug.security import generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / 'terrastriders.db'

if not DB_PATH.exists():
    raise SystemExit(f'Database not found: {DB_PATH}\nRun this script from your TerraStriders project folder.')

username = input('Admin username [admin]: ').strip() or 'admin'
new_password = getpass('New admin password (minimum 12 characters): ')
confirm = getpass('Confirm new password: ')
if len(new_password) < 12:
    raise SystemExit('Password must contain at least 12 characters.')
if new_password != confirm:
    raise SystemExit('Passwords do not match. No changes were made.')

backup = DB_PATH.with_name(f"terrastriders_backup_before_password_reset_{datetime.now():%Y%m%d_%H%M%S}.db")
shutil.copy2(DB_PATH, backup)
with sqlite3.connect(DB_PATH) as con:
    columns = {row[1] for row in con.execute('PRAGMA table_info(admins)')}
    if not {'username', 'password_hash'} <= columns:
        raise SystemExit('The admins table does not have the expected columns. Database was backed up; no changes were made.')
    cur = con.execute(
        'UPDATE admins SET password_hash=? WHERE username=?',
        (generate_password_hash(new_password), username),
    )
    if cur.rowcount != 1:
        raise SystemExit(f'Admin account {username!r} was not found. Database backup: {backup.name}')
print('Admin password updated successfully.')
print(f'Database backup created: {backup.name}')
print('Your website content, enquiries, expeditions and authenticator settings were preserved.')
