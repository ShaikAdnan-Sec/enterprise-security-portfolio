import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "build", "site-src")
INCLUDE = ["README.md", "ROADMAP.md", "SECURITY.md", "LICENSE-docs.md", "company", "case-studies",
           "programs", "lab", "docs", "market", "releases", "catalog", "tools"]
EXTENSIONS = {".md", ".svg", ".png", ".jpg", ".css", ".yml", ".yaml", ".py", ".pdf", ".tf", ".hcl", ".baseline", ".xml", ".ps1", ".sh", ".go", ".json", ".sql"}
FILENAMES = {"Dockerfile", "Caddyfile", "go.mod", "go.sum"}
SKIP_DIRS = {".terraform", "output", "__pycache__", ".pytest_cache", "packer_cache"}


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
    print(f"Site source prepared in {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main()
