"""
Add a user to Heating Hub, or change a user's password.
Run this on the server:

    python add_user.py

It asks for a username, a name to show, and a password.
The password is hidden while you type it.
"""

from getpass import getpass

import users

print("Add a Heating Hub user (or change a password)")
username = input("Username (for example alex): ")
name = input("Name to show (for example Alex): ")
password = getpass("Password (at least 8 characters): ")
again = getpass("Password again: ")

if password != again:
    print("The two passwords are not the same. Nothing saved.")
else:
    try:
        saved = users.add_user(username, name, password)
        print(f"Saved user '{saved}'.")
    except ValueError as error:
        print(f"{error}. Nothing saved.")
