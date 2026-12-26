import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


switch = load("zone_c_staging_switch", HERE.parent / "switch.py").switch
sys.modules["switch"] = switch
shared = load("zone_c_live_shared", HERE.parents[1] / "zone-c" / "live" / "shared.py")

BUILT, STAGING = shared.BUILT, shared.PRODUCTION
aws, bucket, cluster_endpoint, gateway, reachable = shared.aws, shared.bucket, shared.cluster_endpoint, shared.gateway, shared.reachable
