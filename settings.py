import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    username: str
    password: str = field(repr=False)
    target: str
    directory: Path


def read_settings():
    load_dotenv(".env")
    username = (os.getenv("IG_USERNAME") or os.getenv("USERNAME", "")).strip().removeprefix("@")
    password = os.getenv("IG_PASSWORD") or os.getenv("PASSWORD")
    target = os.getenv("WIFE_ACCOUNT", "").strip().removeprefix("@")
    for value in (username, target):
        if not re.fullmatch(r"[a-zA-Z0-9_.]{1,30}", value):
            raise SystemExit("Set IG_USERNAME and WIFE_ACCOUNT to Instagram usernames.")
    if not password or username.lower() == target.lower():
        raise SystemExit("Check IG_PASSWORD and make sure the two usernames differ.")
    return Settings(username, password, target, Path(".like-wife") / username.lower())
