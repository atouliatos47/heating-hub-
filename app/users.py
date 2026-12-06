"""
Users and passwords for Heating Hub.

Users are kept in users.json, next to this file. It is NOT in GitHub.
Add or change users with:  python add_user.py

Passwords are never saved as they are. We save a "hash": the password scrambled
one way. To check a login, we scramble what was typed and compare the two hashes.
Even someone who reads users.json can't get the passwords back from it.
"""

import json
import os
import threading
import time

from werkzeug.security import check_password_hash, generate_password_hash

USERS_FILE = os.path.join(os.path.dirname(__file__), "users.json")

MIN_PASSWORD_LENGTH = 8

# After 5 wrong passwords for a username, that username is locked for 5 minutes.
MAX_TRIES = 5
LOCK_MINUTES = 5
_failures = {}            # username -> times of recent wrong passwords
_lock = threading.Lock()


def load():
    try:
        with open(USERS_FILE, encoding="utf-8") as file:
            return json.load(file)
    except (FileNotFoundError, ValueError):
        return {}


def any_users():
    return bool(load())


def add_user(username, name, password):
    """Add a new user, or change the password of an existing one."""
    username = username.strip().lower()
    if not username:
        raise ValueError("Username can't be empty")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters")

    with _lock:
        users = load()
        users[username] = {
            "name": name.strip() or username.title(),
            "password_hash": generate_password_hash(password),
        }
        temp_file = USERS_FILE + ".tmp"
        with open(temp_file, "w", encoding="utf-8") as file:
            json.dump(users, file, indent=2)
        os.replace(temp_file, USERS_FILE)
    return username


def check_login(username, password):
    """
    Returns (user, error).
    user is {"username": ..., "name": ...} when the login is right, otherwise None.
    """
    username = (username or "").strip().lower()
    now = time.time()

    with _lock:
        # Forget wrong tries older than the lock time
        recent = [t for t in _failures.get(username, []) if now - t < LOCK_MINUTES * 60]
        _failures[username] = recent
        if len(recent) >= MAX_TRIES:
            return None, f"Too many wrong tries. Wait {LOCK_MINUTES} minutes."

    user = load().get(username)
    if user and check_password_hash(user["password_hash"], password or ""):
        with _lock:
            _failures.pop(username, None)
        return {"username": username, "name": user["name"]}, None

    with _lock:
        _failures.setdefault(username, []).append(now)
    # Same message whether the username or the password is wrong,
    # so a stranger can't find out which usernames exist.
    return None, "Wrong username or password"


def get_name(username):
    user = load().get(username or "")
    return user["name"] if user else None
