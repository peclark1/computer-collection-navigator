#!/usr/bin/env python3
"""Print a TrueNAS Post Init command; never modify the host."""
import argparse
import re
import shlex
from pathlib import Path

SERVICE = "computer-collection-catalog.service"


def unit_lines(root, user):
    root = str(Path(root).resolve())
    # Restrict systemd directive substitutions and shell-sensitive characters.
    if not re.fullmatch(r"/[A-Za-z0-9 /_.-]+", root):
        raise ValueError("Collection path contains unsupported characters")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", user) or user == "root":
        raise ValueError("Choose a non-root service account")
    return [
        "[Unit]",
        "Description=Computer Collection Navigator",
        "After=network.target",
        "[Service]",
        "Type=simple",
        f"User={user}",
        f"WorkingDirectory={root}",
        f'ExecStart=/usr/bin/python3 "{root}/collection_catalog.py" serve "{root}" --host 0.0.0.0 --port 8080 --no-build',
        "Environment=PYTHONUNBUFFERED=1",
        "NoNewPrivileges=yes",
        "Restart=on-failure",
        "RestartSec=5s",
    ]


def boot_command(root, user):
    lines = unit_lines(root, user)
    return (
        "printf '%s\\n' " + " ".join(shlex.quote(line) for line in lines)
        + f" > /run/systemd/system/{SERVICE}"
        + " && systemctl daemon-reload"
        + f" && systemctl start {SERVICE}"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", help="Collection root")
    parser.add_argument("user", help="Non-root service account")
    parser.add_argument("--unit", action="store_true", help="Print only the systemd unit")
    args = parser.parse_args()
    try:
        print("\n".join(unit_lines(args.root, args.user)) if args.unit
              else boot_command(args.root, args.user))
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
