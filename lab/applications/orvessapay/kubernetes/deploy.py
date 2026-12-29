import argparse
import base64
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
APPLICATION = HERE.parent
NAMESPACE = "orvessapay"
TRUST = "/etc/orvessapay"
NOWHERE = "192.0.2.0/24"
HOSTS = ["api", "merchants", "business", "login", "backoffice"]
LOADED = ["customer-credentials.csv", "merchant-api-keys.csv", "merchant-users.csv", "staff-credentials.csv", "breach-corpus.txt"]
LOGGING_JSON = ["gateway", "identity", "wallet-api", "kyc", "ledger", "promotions", "merchant-api"]
SHOWN = ["time", "timestamp", "ts", "msg", "message", "status", "path", "reason", "attempt", "error"]
WALLS = {"keycloak:8180": True, "promotions:8000": False, "kubernetes.default.svc.cluster.local:443": False, "169.254.169.254:80": False}
KNOCK = """
import json, socket, sys
answers = {}
for place in sys.argv[1:]:
    host, port = place.rsplit(":", 1)
    address = socket.gethostbyname(host)
    try:
        socket.create_connection((address, int(port)), timeout=5).close()
        answers[place] = True
    except OSError:
        answers[place] = False
print(json.dumps(answers))
"""
REFERENCE = re.compile(r"\$\{(\w+)(?::[-?][^}]*)?\}")
STAND_IN_STORE = {"S3_ENDPOINT_URL": "http://s3:5000", "AWS_ACCESS_KEY_ID": "lab", "AWS_SECRET_ACCESS_KEY": "lab", "AWS_DEFAULT_REGION": "ap-southeast-5",
                  "KYC_BUCKET": "orvessapay-kyc", "EXPORT_BUCKET": "orvessapay-kyc-exports"}


class DeployError(Exception):
    pass


def call(command, stdin=None, timeout=None):
    executable = shutil.which(command[0]) or command[0]
    return subprocess.run([executable, *command[1:]], input=stdin, text=True, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)


def kubectl(*arguments, stdin=None, what=None):
    result = call(["kubectl", *arguments], stdin)
    if result.returncode != 0:
        raise DeployError(f"{what} failed" if what else result.stderr.strip() or f"kubectl {arguments[0]} failed")
    return result.stdout


def present(kind, name):
    return bool(kubectl("get", kind, name, "--namespace", NAMESPACE, "--ignore-not-found", "--output", "name").strip())


def apply(documents, what=None):
    return kubectl("apply", "--filename", "-", stdin=yaml.safe_dump_all(documents), what=what)


def generated(scale):
    spec = importlib.util.spec_from_file_location("new_env", APPLICATION / "scripts" / "new-env.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.values(scale)


def composed():
    return yaml.safe_load((APPLICATION / "compose.yaml").read_text(encoding="utf-8"))["services"]


def database_address(value, host):
    if "@postgres:5432/" not in value and "//postgres:5432/" not in value:
        return value
    return f"{value.replace('postgres:5432', f'{host}:5432')}?sslmode=verify-full&sslrootcert={TRUST}/database-ca.pem"


def service_secrets(values, host, master, master_password):
    secrets = {}
    for name, service in composed().items():
        environment = service.get("environment") or {}
        secret = {key: database_address(REFERENCE.sub(lambda match: values[match[1]], str(value)), host)
                  for key, value in environment.items() if "${" in str(value) or key == "KC_DB_URL"}
        if name != "postgres" and secret:
            secrets[name] = secret
    passwords = {name: value for name, value in values.items() if name.endswith("_DB_PASSWORD")}
    secrets["database"] = passwords | {"POSTGRES_USER": master, "PGPASSWORD": master_password, "PGHOST": host, "PGSSLMODE": "verify-full",
                                       "PGSSLROOTCERT": f"{TRUST}/database-ca.pem"}
    return secrets


def named(kind, name, **fields):
    version = {"ClusterRoleBinding": "rbac.authorization.k8s.io/v1"}.get(kind, "v1")
    metadata = {"name": name} if kind in ("Namespace", "ClusterRoleBinding") else {"name": name, "namespace": NAMESPACE}
    return {"apiVersion": version, "kind": kind, "metadata": metadata, **fields}


def secret(name, data, kind="Opaque"):
    return named("Secret", name, type=kind, stringData=data)


def namespace():
    document = named("Namespace", NAMESPACE)
    document["metadata"]["labels"] = {"pod-security.kubernetes.io/enforce": "baseline"}
    return document


def merchant_identity(variants):
    drawn = "SC-33" in variants
    account = named("ServiceAccount", "merchant-api", automountServiceAccountToken=drawn)
    binding = named("ClusterRoleBinding", "merchant-api", roleRef={"apiGroup": "rbac.authorization.k8s.io", "kind": "ClusterRole", "name": "cluster-admin"},
                    subjects=[{"kind": "ServiceAccount", "name": "merchant-api", "namespace": NAMESPACE}])
    return ([account, binding], []) if drawn else ([account], ["merchant-api"])


def help_index(variants):
    return named("ConfigMap", "support-index", data={"INDEX_CLOSED_TICKETS": "true" if "SC-71" in variants else "false"})


def app_release(variants):
    key = ""
    if "SC-65" in variants:
        encoded = kubectl("get", "secret", "telco-sim", "--namespace", NAMESPACE, "--output", "jsonpath={.data.TELCO_LOOKUP_KEY}",
                          what="Reading the key of the operator's lookup")
        key = base64.b64decode(encoded.strip()).decode("utf-8")
    return f"orvessa.lookupKey={key}\n"


def write_private(path, text):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as handle:
        handle.write(text)


def apply_variants(variants):
    documents, absent = merchant_identity(variants)
    apply([*documents, help_index(variants)], what="Applying what the sealed draw decides")
    for name in absent:
        kubectl("delete", "clusterrolebinding", name, "--ignore-not-found", what="Applying what the sealed draw decides")
    print("Applied what the sealed draw decides; it is not shown")


def rendered(folder, images):
    documents = [document for document in yaml.safe_load_all(kubectl("kustomize", "--load-restrictor", "LoadRestrictionsNone", str(folder))) if document]
    return with_images(documents, images)


def with_images(documents, images):
    for document in documents:
        pod = (((document.get("spec") or {}).get("template") or {}).get("spec")) or {}
        for container in [*pod.get("initContainers", []), *pod.get("containers", [])]:
            container["image"] = images.get(container["image"], container["image"])
            if images and "@sha256:" not in container["image"]:
                raise DeployError(f"{container['image']} is not pinned by digest")
    return documents


def with_database_range(documents, settings):
    if "database_range" not in settings and "stand_ins" not in settings:
        raise DeployError("A real zone must say where its database is")
    policy = next(document for document in documents if document["kind"] == "NetworkPolicy" and document["metadata"]["name"] == "database-out")
    policy["spec"]["egress"][0]["to"][0]["ipBlock"]["cidr"] = settings.get("database_range", NOWHERE)
    return documents


def job(name, images):
    documents = with_images(list(yaml.safe_load_all((HERE / "jobs" / f"{name}.yaml").read_text(encoding="utf-8"))), images)
    kubectl("delete", "job", name, "--namespace", NAMESPACE, "--ignore-not-found", "--wait")
    apply(documents)


def job_ended(name, minutes, wait=3):
    deadline = time.monotonic() + minutes * 60
    while time.monotonic() < deadline:
        status = json.loads(kubectl("get", "job", name, "--namespace", NAMESPACE, "--output", "json")).get("status", {})
        for condition in status.get("conditions", []):
            if condition["status"] == "True" and condition["type"] in ("Complete", "Failed"):
                return condition["type"] == "Complete"
        time.sleep(wait)
    raise DeployError(f"{name} did not finish within {minutes} minutes")


def logs(name, container=None):
    return call(["kubectl", "logs", f"job/{name}", "--namespace", NAMESPACE, "--tail", "-1", *(["--container", container] if container else [])]).stdout


def openssl(*arguments):
    result = call(["openssl", *arguments])
    if result.returncode != 0:
        raise DeployError(f"openssl {arguments[0]} failed: {result.stderr.strip()}")


def certificates(folder):
    folder = Path(folder)
    openssl("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-days", "30", "-subj", "/CN=OrvessaPay local test authority",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign",
            "-keyout", str(folder / "ca.key"), "-out", str(folder / "ca.pem"))
    made = {}
    for name, hosts in {"gateway": [f"{host}.orvessapay.example" for host in HOSTS], "postgres": ["postgres"]}.items():
        extensions = folder / f"{name}.ext"
        extensions.write_text(f"subjectAltName={','.join(f'DNS:{host}' for host in hosts)}\nextendedKeyUsage=serverAuth\nbasicConstraints=critical,CA:FALSE\n"
                              "keyUsage=critical,digitalSignature\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n", encoding="utf-8")
        openssl("req", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-subj", f"/CN={hosts[0]}", "-keyout", str(folder / f"{name}.key"), "-out", str(folder / f"{name}.csr"))
        openssl("x509", "-req", "-in", str(folder / f"{name}.csr"), "-CA", str(folder / "ca.pem"), "-CAkey", str(folder / "ca.key"), "-CAcreateserial", "-days", "30",
                "-extfile", str(extensions), "-out", str(folder / f"{name}.pem"))
        made[name] = {"tls.crt": (folder / f"{name}.pem").read_text(encoding="utf-8"), "tls.key": (folder / f"{name}.key").read_text(encoding="utf-8")}
    return (folder / "ca.pem").read_text(encoding="utf-8"), made


def kind_settings(folder):
    authority, made = certificates(folder)
    return {"database_host": "postgres", "database_master": "orvessapay_master", "database_authority": authority, "authority": authority, "certificate": made["gateway"],
            "documents": STAND_IN_STORE, "images": {}, "stand_ins": made["postgres"]}


def deployed_already():
    return present("secret", "database")


def up(settings, variants, scale):
    apply([namespace()])
    apply_variants(variants)
    images = settings["images"]
    if deployed_already():
        print("The secrets of this zone are kept")
    else:
        master_password = settings.get("database_password") or generated(scale)["POSTGRES_PASSWORD"]
        secrets = service_secrets(generated(scale), settings["database_host"], settings["database_master"], master_password)
        if "stand_ins" in settings:
            apply([secret("postgres", {"POSTGRES_PASSWORD": generated(scale)["POSTGRES_PASSWORD"], "MASTER_PASSWORD": master_password}),
                   secret("postgres-certificate", settings["stand_ins"], "kubernetes.io/tls")], what="Creating the stand-in secrets")
        apply([secret(name, data) for name, data in sorted(secrets.items()) if name != "database"], what="Creating the service secrets")
        apply([secret("database", secrets["database"])], what="Creating the database secret")
        apply([named("ConfigMap", "trust", data={"lab-ca.pem": settings["authority"], "database-ca.pem": settings["database_authority"]}),
               secret("gateway-certificate", settings["certificate"], "kubernetes.io/tls")], what="Creating the certificates")
        print("Each service has its own secret, generated for this build")
    if "stand_ins" in settings:
        apply(list(yaml.safe_load_all((HERE / "kind" / "stand-ins.yaml").read_text(encoding="utf-8"))))
        kubectl("rollout", "status", "deployment/postgres", "deployment/s3", "--namespace", NAMESPACE, "--timeout", "300s")
    documents = with_database_range(rendered(HERE / "base", images), settings)
    accounts = [document for document in documents if document["kind"] == "ServiceAccount"]
    apply([*accounts, named("ConfigMap", "documents", data=settings["documents"]),
           named("ConfigMap", "database-scripts", data={"init.sh": (APPLICATION / "postgres" / "init.sh").read_text(encoding="utf-8")})])
    job("database", images)
    if not job_ended("database", 10):
        raise DeployError("The databases were not created: " + logs("database")[-500:])
    print("The databases and their owners exist")
    apply(documents)
    deployments = [f"deployment/{document['metadata']['name']}" for document in documents if document["kind"] == "Deployment"]
    kubectl("rollout", "status", *deployments, "--namespace", NAMESPACE, "--timeout", "900s")
    print(f"{len(deployments)} deployments are ready")


def held(minutes, wait=5):
    deadline = time.monotonic() + minutes * 60
    while time.monotonic() < deadline:
        pods = json.loads(kubectl("get", "pods", "--selector", "app=loader", "--namespace", NAMESPACE, "--output", "json"))["items"]
        for pod in pods:
            status = pod["status"]
            if status["phase"] == "Failed":
                raise DeployError("The load failed: " + logs("loader", "loader")[-1500:])
            if any(container.get("ready") for container in status.get("containerStatuses", [])):
                return pod["metadata"]["name"]
        time.sleep(wait)
    raise DeployError(f"The load did not finish within {minutes} minutes")


def load(images, minutes=30):
    if present("secret", "lab-credentials"):
        print("The synthetic population is already loaded")
        return
    job("loader", images)
    pod = held(minutes)
    files = {name: kubectl("exec", pod, "--container", "hold", "--namespace", NAMESPACE, "--", "cat", f"/secrets/{name}", what=f"Reading {name}") for name in LOADED}
    document = named("Secret", "lab-credentials", type="Opaque", data={name: base64.b64encode(text.encode()).decode() for name, text in files.items()})
    kubectl("create", "--filename", "-", stdin=yaml.safe_dump(document), what="Keeping the synthetic sign-ins")
    print(logs("loader", "loader").strip())
    kubectl("delete", "job", "loader", "--namespace", NAMESPACE)


def monitor(target):
    documents = [document for document in yaml.safe_load_all((HERE / "monitoring" / "agent.yaml").read_text(encoding="utf-8")) if document]
    agent = next(document for document in documents if document["kind"] == "DaemonSet")
    agent["spec"]["template"]["spec"]["hostAliases"] = [{"ip": target["private_address"], "hostnames": ["siem.orvessa.example"]}]
    trust = {"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "trust", "namespace": "monitoring"}, "data": {"ca.pem": target["authority"]}}
    password = {"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "agent", "namespace": "monitoring"}, "stringData": {"SHIPPER_PASSWORD": target["shipper_password"]}}
    apply([documents[0], trust, password], what="Creating the settings of the log shipper")
    apply(documents)
    kubectl("rollout", "status", "daemonset/agent", "--namespace", "monitoring", "--timeout", "600s")
    print("Every node sends its container logs to Elastic Security")


def troubles(text, limit=8):
    kept = []
    for line in text.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict) or str(entry.get("level", "")).lower() not in ("warn", "warning", "error"):
            continue
        kept.append(json.dumps({field: str(entry[field])[-300:] for field in SHOWN if entry.get(field)}))
    return kept[-limit:]


def explain():
    print("What the cluster says:")
    print(call(["kubectl", "get", "pods", "--namespace", NAMESPACE, "--output", "wide"]).stdout.strip())
    events = call(["kubectl", "get", "events", "--namespace", NAMESPACE, "--field-selector", "type=Warning", "--output", "json"]).stdout
    for event in json.loads(events or "{}").get("items", []):
        about = event["involvedObject"]["name"]
        if not about.startswith("merchant-api"):
            print(f"{about}: {event.get('count') or 1} x {event['reason']}: {event['message'][:300]}")
    for name in LOGGING_JSON:
        for line in troubles(call(["kubectl", "logs", f"deployment/{name}", "--namespace", NAMESPACE, "--since", "10m"]).stdout):
            print(f"{name}: {line}")


def walls():
    answers = json.loads(kubectl("exec", "deployment/identity", "--namespace", NAMESPACE, "--", "python", "-c", KNOCK, *WALLS, what="Trying the network policies from a pod"))
    wrong = [place for place, expected in WALLS.items() if answers[place] is not expected]
    if wrong:
        raise DeployError("The network policies do not hold for: " + ", ".join(wrong))
    print("The identity pod reaches Keycloak, and neither another service, the cluster's API nor the node's AWS identity")


def test(name, images, minutes=20):
    job(name, images)
    passed = job_ended(name, minutes)
    print(logs(name).strip())
    if not passed:
        explain()
        raise DeployError(f"{name} failed")


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Run OrvessaPay on Kubernetes: a local kind cluster, or the EKS cluster of Zone C")
    parser.add_argument("--settings", help="JSON file with the database address, certificate, buckets and images of a real zone; without it the stand-ins of the local cluster are used")
    sub = parser.add_subparsers(dest="command", required=True)
    start = sub.add_parser("up", help="Create the secrets and databases and start every service")
    start.add_argument("--variants", help="JSON file with the selection of the sealed draw; without it no variant is applied")
    start.add_argument("--scale", choices=["small", "standard"], default="small")
    sub.add_parser("load", help="Load the synthetic population once")
    shipped = sub.add_parser("release-settings", help="Write the Gradle settings of the Android app this zone ships, as the sealed draw decides, to a private file")
    shipped.add_argument("--variants", required=True)
    shipped.add_argument("--out", required=True)
    shipping = sub.add_parser("monitor", help="Send the container logs of every node to Elastic Security")
    shipping.add_argument("--target", required=True, help="JSON file with the private address, authority and shipper password")
    testing = sub.add_parser("test", help="Run a test suite inside the cluster")
    testing.add_argument("suite", choices=["tests", "browser-tests"])
    args = parser.parse_args(argv)
    try:
        with tempfile.TemporaryDirectory() as folder:
            settings = json.loads(Path(args.settings).read_text(encoding="utf-8")) if args.settings else None
            images = settings["images"] if settings else {}
            if args.command == "up":
                variants = json.loads(Path(args.variants).read_text(encoding="utf-8"))["enabled"] if args.variants else []
                up(settings or kind_settings(folder), variants, args.scale)
            elif args.command == "monitor":
                monitor(json.loads(Path(args.target).read_text(encoding="utf-8")))
            elif args.command == "load":
                load(images)
            elif args.command == "release-settings":
                write_private(args.out, app_release(json.loads(Path(args.variants).read_text(encoding="utf-8"))["enabled"]))
                print("Settings for the app this zone ships written")
            else:
                walls()
                test(args.suite, images)
    except DeployError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
