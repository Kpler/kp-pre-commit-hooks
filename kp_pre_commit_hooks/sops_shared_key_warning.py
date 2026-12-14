#!/usr/bin/env python3
"""
Pre-commit hook that warns when SOPS secrets use a shared KMS key.

Warning only: it never blocks a commit (exit code is always 0).

A KMS key reused by many repositories lets everyone who can use that key read
every repository's secrets. This hook lists the committed SOPS files whose
recipients include one of the keys passed with --shared-key, and .sops.yaml
creation rules that still point to such a key. Files whose Terraform stack
configures an administrative provider (identity provider, source control,
security tooling, databases...) are reported first.

It reads only the SOPS metadata (key ARNs), never decrypts anything.

Usage (in .pre-commit-config.yaml):

    - id: sops-shared-key-warning
      args: [--shared-key, "<key id, key ARN or alias name>"]
"""

import argparse
import re
import sys
from pathlib import Path
from typing import Iterable, Optional

MAX_FILE_BYTES = 5 * 1024 * 1024

KMS_ARN = re.compile(r"arn:aws[a-z-]*:kms:[a-z0-9-]+:\d{12}:(?:key|alias)/[A-Za-z0-9/_-]+")
# SOPS metadata markers for the YAML/JSON/binary formats and the dotenv/ini format.
SOPS_MARKERS = (re.compile(r"^sops:\s*$", re.MULTILINE), re.compile(r'"sops"\s*:'), re.compile(r"^sops_mac=", re.MULTILINE))

DEFAULT_ADMIN_PROVIDERS = (
    "okta",
    "auth0",
    "github",
    "twingate",
    "wiz",
    "cloudflare",
    "snowflake",
    "postgresql",
    "mysql",
    "clickhouse",
)


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--shared-key",
        action="append",
        default=[],
        help="Shared KMS key to report: key id or key ARN; an alias name only matches alias-encrypted files (repeatable).",
    )
    parser.add_argument(
        "--admin-provider",
        action="append",
        default=None,
        help="Terraform provider that marks a stack as administrative (repeatable). "
        f"Default: {', '.join(DEFAULT_ADMIN_PROVIDERS)}.",
    )
    parser.add_argument("filenames", nargs="*", help="Files to check (passed by pre-commit).")
    return parser.parse_args(argv)


def read_text(path: Path) -> Optional[str]:
    try:
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def is_sops_file(text: str) -> bool:
    return any(marker.search(text) for marker in SOPS_MARKERS)


def uses_shared_key(arns: Iterable[str], shared_keys: list[str]) -> bool:
    return any(key and key in arn for arn in arns for key in shared_keys)


def stack_providers(path: Path, admin_providers: Iterable[str], stop_at: Path) -> list[str]:
    """Administrative providers configured in the Terraform code next to a secrets file.

    Looks in the closest directory above the file that holds *.tf files, without leaving the repository.
    """
    providers = tuple(admin_providers)
    pattern = re.compile(
        r'provider\s+"(?P<block>[a-z0-9_-]+)"|source\s*=\s*"(?:[^"/]+/)?[^"/]+/(?P<source>[a-z0-9_-]+)"'
    )
    directory = path.parent.resolve()
    stop_at = stop_at.resolve()
    while True:
        tf_files = sorted(directory.glob("*.tf"))
        if tf_files:
            found = set()
            for tf_file in tf_files:
                for match in pattern.finditer(read_text(tf_file) or ""):
                    name = match.group("block") or match.group("source")
                    if name in providers:
                        found.add(name)
            return sorted(found)
        if directory == stop_at or stop_at not in directory.parents:
            return []
        directory = directory.parent


def check_files(filenames: list[str], shared_keys: list[str], admin_providers: Iterable[str]) -> list[str]:
    """Return one warning line per file that uses a shared key, administrative stacks first."""
    root = Path.cwd()
    admin, other = [], []
    for filename in filenames:
        path = Path(filename)
        text = read_text(path)
        if not text:
            continue
        if path.name in (".sops.yaml", ".sops.yml"):
            if uses_shared_key(KMS_ARN.findall(text), shared_keys):
                other.append(f"  - {filename}: a creation rule still encrypts new secrets with a shared key")
            continue
        if not is_sops_file(text) or not uses_shared_key(KMS_ARN.findall(text), shared_keys):
            continue
        providers = stack_providers(path, admin_providers, root)
        if providers:
            admin.append(f"  - {filename} [administrative stack: {', '.join(providers)}]")
        else:
            other.append(f"  - {filename}")
    return admin + other


def main(argv: Optional[list[str]] = None) -> int:
    try:
        args = parse_args(argv)
        shared_keys = [key.strip() for key in args.shared_key if key.strip()]
        if not shared_keys:
            print("sops-shared-key-warning: no --shared-key configured, nothing to check.")
            return 0
        admin_providers = args.admin_provider or DEFAULT_ADMIN_PROVIDERS
        warnings = check_files(args.filenames, shared_keys, admin_providers)
        if warnings:
            print(f"WARNING: {len(warnings)} file(s) use a KMS key shared with other repositories:")
            print("\n".join(warnings))
            print(
                "Anyone who can use a shared key can read these secrets. Move them to a key dedicated to\n"
                "this repository: add it in .sops.yaml and run `sops updatekeys`, check that every reader\n"
                "(Atlantis, CI) can use it, remove the shared key the same way, run `sops rotate -i`, then rotate the values.\n"
                "Files from administrative stacks come first. This check never blocks the commit."
            )
    except (Exception, SystemExit) as error:  # A warning-only hook must never fail the commit (bad args included).
        print(f"sops-shared-key-warning: skipped ({error.__class__.__name__}: {error})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
