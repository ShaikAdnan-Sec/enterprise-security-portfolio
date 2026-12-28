import argparse
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONDITION = "SC-32"
PLAN = "sandbox.tfplan"
SHARED_PLAN = "shared.tfplan"
RESOURCE = re.compile(r'^resource "(\w+)" "(\w+)" \{\n(.*?)^\}$', re.MULTILINE | re.DOTALL)
LOCAL = re.compile(r"^  (\w+)\s+= (.+)$", re.MULTILINE)
SILENT = "its output is not shown, because it would tell what the sealed draw decided"

spec = importlib.util.spec_from_file_location("zone_c_switch_for_the_sandbox", HERE.parent / "zone-c" / "switch.py")
switch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(switch)

switch.HERE = HERE
switch.STATE = "aws/zone-c-sandbox.tfstate"
switch.SWITCH = "zone-c-sandbox"
switch.TITLE = "Zone C sandbox"
shown = switch.terraform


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


def shared(text=None):
    text = (HERE / "main.tf").read_text(encoding="utf-8") if text is None else text
    resources = {f"{kind}.{name}": body for kind, name, body in RESOURCE.findall(text)}
    locals_ = dict(LOCAL.findall(text[text.index("locals {"):text.index("\n}\n", text.index("locals {"))])) if "locals {" in text else {}
    outcome = {"var.forgotten"}
    while True:
        grown = outcome | {address for address, body in resources.items() if any(word in body for word in outcome)} | {f"local.{name}" for name, value in locals_.items() if any(word in value for word in outcome)}
        if grown == outcome:
            break
        outcome = grown
    return ["-target=module.archive", *(f"-target={address}" for address in resources if address not in outcome)]


def refuse_what_is_charged(plan):
    try:
        switch.refuse_what_is_charged(plan)
    except switch.SwitchError:
        raise switch.SwitchError(f"The plan holds something charged by the hour; {SILENT}") from None


def build_shared_part(variables):
    plan = HERE / SHARED_PLAN
    try:
        shown(["plan", "-input=false", "-no-color", "-compact-warnings", f"-var-file={Path(variables).resolve()}", f"-out={SHARED_PLAN}", *shared()], "Planning what both outcomes share")
        refuse_what_is_charged(SHARED_PLAN)
        shown(["apply", "-input=false", "-no-color", "-compact-warnings", SHARED_PLAN], "Building what both outcomes share")
    finally:
        plan.unlink(missing_ok=True)
    print("What both outcomes share is built")


def apply(variables):
    switch.terraform = quietly
    switch.init()
    build_shared_part(variables)
    plan = HERE / PLAN
    try:
        quietly(["plan", "-input=false", "-no-color", f"-var-file={Path(variables).resolve()}", f"-out={PLAN}"], "Planning the sandbox")
        refuse_what_is_charged(PLAN)
        print("Nothing in the plan is charged by the hour")
        quietly(["apply", "-input=false", "-no-color", PLAN], "Building the sandbox")
    finally:
        plan.unlink(missing_ok=True)
    print("The sandbox is built")


def save_state():
    switch.terraform = quietly
    switch.save_state()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the sandbox account with what the sealed draw decides, without showing it")
    commands = parser.add_subparsers(dest="command", required=True)
    variables = commands.add_parser("variables", help="Write the sandbox's variables from the selection of the draw")
    variables.add_argument("--variants", required=True)
    variables.add_argument("--out", required=True)
    build = commands.add_parser("apply", help="Plan, refuse anything charged by the hour, and build")
    build.add_argument("--variables", required=True)
    commands.add_parser("save-state", help="Save the state Terraform could not save")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        if args.command == "variables":
            write_variables(args.variants, args.out)
        elif args.command == "save-state":
            save_state()
        else:
            apply(args.variables)
    except (switch.SwitchError, OSError, ValueError, KeyError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
