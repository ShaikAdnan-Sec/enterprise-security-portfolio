import json
import os
import re
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build")
OUT = os.path.join(BUILD, "site-src")
CONFIG = os.path.join(BUILD, "site.yml")
INCLUDE = ["README.md", "ROADMAP.md", "SECURITY.md", "LICENSE-docs.md", "company", "case-studies",
           "programs", "lab", "docs", "market", "releases", "catalog", "tools"]
EXTENSIONS = {".md", ".svg", ".png", ".jpg", ".css", ".yml", ".yaml", ".py", ".pdf", ".tf", ".hcl", ".baseline", ".xml", ".ps1", ".sh", ".go", ".json", ".sql", ".ts"}
FILENAMES = {"Dockerfile", "Caddyfile", "go.mod", "go.sum"}
SKIP_DIRS = {".terraform", "output", "__pycache__", ".pytest_cache", "packer_cache", "bin", "obj", "node_modules", "TestResults", ".lab"}
TOP_ORDER = ["README.md", "company", "programs", "case-studies", "lab", "market", "docs", "ROADMAP.md", "releases",
             "SECURITY.md", "LICENSE-docs.md"]
FOLDER_TITLES = {
    "company": "Company",
    "programs": "Programs",
    "docs": "Documentation",
    "docs/coverage": "Coverage",
    "docs/templates": "Templates",
    "lab/applications": "Applications",
    "lab/infrastructure/aws": "AWS",
    "lab/infrastructure/azure": "Azure",
}


def copy_tree(src, dst):
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if os.path.splitext(name)[1] not in EXTENSIONS and name not in FILENAMES:
                continue
            s = os.path.join(root, name)
            d = os.path.join(dst, os.path.relpath(s, src))
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copy2(s, d)


def has_pages(path):
    return any(f.endswith(".md") for _, _, files in os.walk(path) for f in files)


def heading(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("# "):
                return line[2:].strip()
    return None


def folder_title(rel):
    if rel in FOLDER_TITLES:
        return FOLDER_TITLES[rel]
    readme = os.path.join(OUT, rel, "README.md")
    if os.path.exists(readme) and heading(readme):
        return heading(readme)
    raise SystemExit(f"{rel} has pages but no README heading and no entry in FOLDER_TITLES in tools/build_site.py")


def entries(rel):
    path = os.path.join(OUT, rel)
    names = sorted(os.listdir(path), key=str.lower)
    if "README.md" in names:
        names.remove("README.md")
        names.insert(0, "README.md")
    out = []
    for name in names:
        child = f"{rel}/{name}" if rel else name
        full = os.path.join(OUT, child)
        if os.path.isdir(full):
            if name not in SKIP_DIRS and has_pages(full):
                out.append(node(child))
        elif name.endswith(".md"):
            out.append(child)
    return out


def node(rel):
    children = entries(rel)
    if len(children) == 1 and isinstance(children[0], str):
        return {heading(os.path.join(OUT, children[0])) or folder_title(rel): children[0]}
    return {folder_title(rel): children}


def navigation():
    present = [n for n in os.listdir(OUT) if n.endswith(".md") or (os.path.isdir(os.path.join(OUT, n)) and has_pages(os.path.join(OUT, n)))]
    order = [n for n in TOP_ORDER if n in present] + sorted((n for n in present if n not in TOP_ORDER), key=str.lower)
    nav = []
    for name in order:
        if name.endswith(".md"):
            nav.append({"Home": name} if name == "README.md" else name)
        else:
            nav.append(node(name))
    return nav


def emit(items, depth):
    lines = []
    pad = "  " * depth
    for item in items:
        if isinstance(item, str):
            lines.append(f"{pad}- {json.dumps(item)}")
            continue
        (title, value), = item.items()
        if isinstance(value, str):
            lines.append(f"{pad}- {json.dumps(title)}: {json.dumps(value)}")
        else:
            lines.append(f"{pad}- {json.dumps(title)}:")
            lines += emit(value, depth + 2)
    return lines


def write_config():
    with open(os.path.join(ROOT, "mkdocs.yml"), encoding="utf-8") as f:
        text = f.read()
    text = re.sub(r"^docs_dir: .*$", "docs_dir: site-src", text, flags=re.M)
    text = re.sub(r"^site_dir: .*$", "site_dir: site", text, flags=re.M)
    text = text.rstrip("\n") + "\n\nnav:\n" + "\n".join(emit(navigation(), 1)) + "\n"
    with open(CONFIG, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    for item in INCLUDE:
        src = os.path.join(ROOT, item)
        if os.path.isdir(src):
            copy_tree(src, os.path.join(OUT, item))
        elif os.path.exists(src):
            shutil.copy2(src, os.path.join(OUT, item))
    shutil.copy2(os.path.join(ROOT, "LICENSE"), os.path.join(OUT, "LICENSE"))
    write_config()
    print(f"Site source prepared in {os.path.relpath(OUT, ROOT)}, configuration in {os.path.relpath(CONFIG, ROOT)}")


if __name__ == "__main__":
    main()
