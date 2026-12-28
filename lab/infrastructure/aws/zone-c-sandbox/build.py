import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONDITION = "SC-32"
PLAN = "sandbox.tfplan"
SILENT = "its output is not shown, because it would tell what the sealed draw decided"

spec = importlib.util.spec_from_file_location("zone_c_switch_for_the_sandbox", HERE.parent / "zone-c" / "switch.py")
switch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(switch)

switch.HERE = HERE
switch.STATE = "aws/zone-c-sandbox.tfstate"
switch.SWITCH = "zone-c-sandbox"
switch.TITLE = "Zone C sandbox"


def quietly(arguments, what):
    result = subprocess.run([shutil.which("terraform") or "terraform", *arguments], cwd=HERE, text=True, capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise switch.SwitchError(f"{what} failed; {SILENT}")


def write_variables(variants, out):
    enabled = json.loads(Path(variants).read_text(encoding="utf-8"))["enabled"]
    if not isinstance(enabled, list):
        raise switch.SwitchError("The selection could not be read")
    switch.private_file(out, {"forgotten": CONDITION in enabled})
    print("Variables written")


def refuse_what_is_charged():
    try:
        switch.refuse_what_is_charged(PLAN)
    except switch.SwitchError:
        raise switch.SwitchError(f"The plan holds something charged by the hour; {SILENT}") from None


def apply(variables):
    switch.terraform = quietly
    switch.init()
    plan = HERE / PLAN
    try:
        quietly(["plan", "-input=false", "-no-color", f"-var-file={Path(variables).resolve()}", f"-out={PLAN}"], "Planning the sandbox")
        refuse_what_is_charged()
        print("Nothing in the plan is charged by the hour")
        quietly(["apply", "-input=false", "-no-color", PLAN], "Building the sandbox")
    finally:
        plan.unlink(missing_ok=True)
    print("The sandbox is built")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the sandbox account with what the sealed draw decides, without showing it")
    commands = parser.add_subparsers(dest="command", required=True)
    variables = commands.add_parser("variables", help="Write the sandbox's variables from the selection of the draw")
    variables.add_argument("--variants", required=True)
    variables.add_argument("--out", required=True)
    build = commands.add_parser("apply", help="Plan, refuse anything charged by the hour, and build")
    build.add_argument("--variables", required=True)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        if args.command == "variables":
            write_variables(args.variants, args.out)
        else:
            apply(args.variables)
    except (switch.SwitchError, OSError, ValueError, KeyError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
