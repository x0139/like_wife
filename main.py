import argparse
import json
import os
import sys
import time
from getpass import getpass

from instagrapi import Client
from instagrapi.exceptions import TwoFactorRequired

from settings import read_settings


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def connect(config):
    client = Client()
    session = config.directory / "session.json"
    if session.exists():
        client.load_settings(session)
    try:
        ok = client.login(config.username, config.password)
    except TwoFactorRequired:
        if not sys.stdin.isatty():
            raise SystemExit("Run python main.py --dry-run interactively for 2FA.")
        code = getpass("Instagram 2FA code: ").strip()
        ok = client.login(config.username, config.password, verification_code=code)
    if not ok or client.account_info().username.lower() != config.username.lower():
        raise SystemExit("Instagram login or account verification failed.")
    save(session, client.get_settings())
    return client


def check(client, config, dry_run=False):
    path = config.directory / (config.target.lower() + ".state.json")
    state = json.loads(path.read_text()) if path.exists() else {}
    user = client.user_info_by_username_v1(config.target)
    uid = str(user.pk)
    if user.username.lower() != config.target.lower() or state.get("uid", uid) != uid:
        raise SystemExit("Target changed. Check WIFE_ACCOUNT and saved account ID.")
    posts = client.user_medias_v1(uid, amount=12)
    own = [p for p in posts if str(p.user.pk) == uid]
    own.sort(key=lambda p: p.taken_at, reverse=True)
    seen = set(state.get("seen", []))
    # On first run, leave the archive alone, even if an old post is pinned.
    cutoff = state.get("cutoff", own[0].taken_at.timestamp() if own else time.time())
    candidates = [p for p in own if p.taken_at.timestamp() >= cutoff] if state else own[:1]
    pending = [p for p in candidates if not p.has_liked and str(p.pk) not in seen]
    print(f"@{user.username} ({uid}): {len(own)} posts, {len(pending)} pending", flush=True)
    for post in reversed(pending):
        url = f"https://www.instagram.com/p/{post.code}/"
        if dry_run:
            print("Would like", url)
            continue
        if not client.media_like(str(post.id)):
            raise SystemExit("Instagram did not confirm the like. Stopping.")
        seen.add(str(post.pk))
        save(path, {"uid": uid, "cutoff": cutoff, "seen": sorted(seen)})
        print("Liked", url, flush=True)
    if not dry_run:
        seen.update(str(p.pk) for p in own)
        save(path, {"uid": uid, "cutoff": cutoff, "seen": sorted(seen)})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Preview once without liking")
    parser.add_argument("--once", action="store_true", help="Run one live check")
    args = parser.parse_args()
    os.umask(0o077)
    config = read_settings()
    config.directory.mkdir(parents=True, exist_ok=True)
    client = connect(config)
    while True:
        check(client, config, args.dry_run)
        if args.once or args.dry_run:
            return
        time.sleep(6 * 3600)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Instagram exceptions can include sensitive response data.
        sys.exit(f"Stopped ({type(exc).__name__}). Check Instagram and run --dry-run.")
