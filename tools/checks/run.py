import argparse
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
IMAGE = "orvessa/checks:local"
CACHE = "orvessa-checks-cache"
CHECKS = ["versions", "lockfile", "catalog", "site", "links", "secrets", "population", "customers", "directory", "register", "delivery", "manifests", "seeding", "infrastructure", "images"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the repository's checks in one Linux environment, on a copy of the files")
    parser.add_argument("checks", nargs="*", metavar="check", help=f"one or more of: {', '.join(CHECKS)}; all of them when none is named")
    parser.add_argument("--committed", action="store_true", help="check the last commit, which is what a push publishes, instead of the files as they are now")
    args = parser.parse_args()
    unknown = sorted(set(args.checks) - set(CHECKS))
    if unknown:
        parser.error(f"unknown check: {', '.join(unknown)}")
    docker = shutil.which("docker")
    if docker is None or subprocess.run([docker, "info"], capture_output=True).returncode != 0:
        print("Docker is not running; start it and try again", file=sys.stderr)
        return 2
    built = subprocess.run([docker, "build", "--quiet", "--tag", IMAGE, str(HERE)], capture_output=True, text=True)
    if built.returncode != 0:
        print(built.stderr, file=sys.stderr)
        return 2
    command = [docker, "run", "--rm", "--mount", f"type=bind,source={ROOT},target=/source,readonly", "--mount", f"type=volume,source={CACHE},target=/cache",
               "--env", f"SOURCE={'committed' if args.committed else 'working'}", IMAGE, *(args.checks or CHECKS)]
    return subprocess.run(command).returncode


if __name__ == "__main__":
    sys.exit(main())
