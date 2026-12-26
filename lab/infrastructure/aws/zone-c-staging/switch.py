import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPELINE_USER = "orvessapay-ci"

spec = importlib.util.spec_from_file_location("zone_c_switch_for_staging", HERE.parent / "zone-c" / "switch.py")
switch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(switch)

switch.PARTS = {HERE: "", **{folder: prefix for folder, prefix in switch.PARTS.items() if prefix}}
switch.HERE = HERE
switch.STATE = "aws/zone-c-staging.tfstate"
switch.SWITCH = "zone-c-staging"
switch.TITLE = "Zone C staging"
switch.ACCOUNT = "staging"
switch.CLUSTER = "orvessapay-staging"
switch.ON_WORKFLOW = "zone-c-staging.yml"
switch.OFF_WORKFLOWS = ("zone-c-staging-off.yml", "zone-c-staging-session.yml", "zone-c-staging.yml")
switch.NAMES_THE_RUNNER = tuple(name for name in switch.NAMES_THE_RUNNER if name.startswith("module.platform."))
switch.GONE = (*switch.GONE, "NoSuchEntity")
hourly = switch.remaining


def pipeline_keys(account):
    listed = switch.unless_gone(["iam", "list-access-keys", "--user-name", PIPELINE_USER], account)
    return [{"kind": "pipeline key", "name": key["AccessKeyId"][-4:], "leaving": False,
             "delete": ["iam", "delete-access-key", "--user-name", PIPELINE_USER, "--access-key-id", key["AccessKeyId"]]}
            for key in (listed or {}).get("AccessKeyMetadata", [])]


def remaining(account, security):
    return [*hourly(account, security), *((item, account) for item in pipeline_keys(account))]


switch.remaining = remaining


def hand_over(name, out):
    switch.private_file(out, switch.outputs()[name])
    print("Written for the company's repository")


def main(argv=None):
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) == 3 and arguments[0] in ("committed", "pipeline-key") and arguments[1] == "--out":
        try:
            hand_over(arguments[0].replace("-", "_"), arguments[2])
        except switch.SwitchError as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        return 0
    return switch.main(arguments)


if __name__ == "__main__":
    sys.exit(main())
