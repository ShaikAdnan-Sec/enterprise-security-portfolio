import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PLAYBOOKS = ROOT / "lab" / "directory" / "ansible"
SWITCH = ROOT / "lab" / "infrastructure" / "aws" / "zone-a" / "switch.py"
RUNNER = Path(__file__).resolve().parent / "windows-powershell.ps1"


def tasks_of(tasks):
    for task in tasks:
        yield task
        for part in ("block", "rescue", "always"):
            yield from tasks_of(task.get(part, []))


def server_scripts():
    scripts = {"apply-manifest.ps1": (ROOT / "lab" / "directory" / "apply-manifest.ps1").read_text(encoding="utf-8")}
    spec = importlib.util.spec_from_file_location("zone_a_switch", SWITCH)
    switch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(switch)
    scripts["zone-a-check.ps1"] = switch.CHECK
    scripts["zone-a-booted.ps1"] = switch.BOOTED
    scripts["zone-a-up.ps1"] = switch.UP
    for playbook in sorted(PLAYBOOKS.glob("*.yml")):
        if playbook.stem.startswith("requirements"):
            continue
        for number, task in enumerate(task for play in yaml.safe_load(playbook.read_text(encoding="utf-8")) for task in tasks_of(play["tasks"])):
            module = task.get("ansible.windows.win_powershell")
            if module:
                scripts[f"{playbook.stem}-{number}.ps1"] = module["script"]
    return scripts


def main():
    powershell = shutil.which("powershell.exe") or os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    if not Path(powershell).exists():
        print("Windows PowerShell 5.1 is needed: run this on Windows", file=sys.stderr)
        return 2
    scripts = server_scripts()
    unreadable = [name for name, text in scripts.items() if not text.isascii()]
    if unreadable:
        print(f"Windows PowerShell 5.1 reads a file without a byte order mark as ANSI, so keep these ASCII: {', '.join(unreadable)}", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory() as folder:
        for name, text in scripts.items():
            Path(folder, name).write_text(text, encoding="ascii")
        return subprocess.run([powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(RUNNER), "-Folder", folder]).returncode


if __name__ == "__main__":
    sys.exit(main())
