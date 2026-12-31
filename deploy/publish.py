"""Puts Sanad on the web in two halves (deploy/README.md). Nothing here needs a password:
it uses the login of `hf auth login`.

    python deploy/publish.py texts    the built files, to a private store
    python deploy/publish.py engine   the code, to the Space that searches
    python deploy/publish.py pages    the pages, to deploy/out/pages
    python deploy/publish.py branch   those pages, to the branch "pages" on GitHub, from where the web hosting takes them
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from huggingface_hub import HfApi, Volume

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "deploy" / "out"
PAGES = "https://sanad.yusufyunus.com"
NARRATIONS = ("emadjumaah/hadith-kg", "8ae7e3d5be284a6b32a989cd41866343fc19501c")  # the same file as in pipeline/fetch.py
LINKS_ONLY = "deoband,daralifta,seekers"  # bodies that have not agreed yet: titles and links, no texts
NEEDED = ["core.db", "library.db", "search.db", "fatwa.db", "asked_*.npy", "vec_english*.npy", "vec_explained*.npy", "vec_meanings*.npy", "vec_fatwa.npy", "vec_titles.npy", "vec_fatwa_m.npy", "urdu.db", "vec_urdu*.npy"]

api = HfApi()
me = api.whoami()["name"]
SPACE, TEXTS = f"{me}/sanad", f"{me}/sanad-texts"
ENGINE = f"https://{me.lower()}-sanad.hf.space"


def build(to: Path, engine: str) -> None:
    npx = shutil.which("npx") or "npx"
    subprocess.run([npx, "vite", "build", "--outDir", str(to), "--emptyOutDir"], cwd=ROOT / "web", env={**os.environ, "VITE_ENGINE": engine}, check=True)


def texts() -> None:
    api.create_repo(TEXTS, repo_type="dataset", private=True, exist_ok=True)
    assert api.dataset_info(TEXTS).private, "the store of the texts has to be private"
    api.upload_folder(repo_id=TEXTS, repo_type="dataset", folder_path=ROOT / "data" / "build", path_in_repo="build", allow_patterns=NEEDED, ignore_patterns=["*_keys.npy"], delete_patterns=["*"])
    api.upload_folder(repo_id=TEXTS, repo_type="dataset", folder_path=ROOT / "data" / "models" / "malay", path_in_repo="models/malay")  # reads questions in Malay


def engine() -> None:
    to = OUT / "space"
    shutil.rmtree(to, ignore_errors=True)
    shutil.copytree(ROOT / "deploy" / "space", to)
    shutil.copytree(ROOT / "app", to / "app", ignore=shutil.ignore_patterns("__pycache__"))
    build(to / "web" / "dist", "")
    api.create_repo(SPACE, repo_type="space", space_sdk="gradio", space_hardware="zero-a10g", private=True, exist_ok=True)
    api.upload_folder(repo_id=SPACE, repo_type="space", folder_path=to, delete_patterns=["*"])
    for key, value in {"HADITH_PAGES": PAGES, "HADITH_FRAMES": "https://huggingface.co", "HADITH_ONLY_LINK": LINKS_ONLY}.items():
        api.add_space_variable(SPACE, key, value)
    api.set_space_volumes(SPACE, [Volume(type="dataset", source=TEXTS, mount_path="/texts"), Volume(type="dataset", source=NARRATIONS[0], revision=NARRATIONS[1], mount_path="/narrations")])
    print("engine:", ENGINE)


def pages() -> None:
    to = OUT / "pages"
    build(to, ENGINE)
    (to / ".htaccess").write_text((ROOT / "deploy" / "pages" / ".htaccess").read_text(encoding="utf-8").replace("ENGINE", ENGINE), encoding="utf-8", newline="\n")
    print("pages:", to)


def branch() -> None:
    git = lambda *a, at=OUT / "pages": subprocess.run(["git", *a], cwd=at, check=True, capture_output=True, text=True).stdout.strip()
    here = {k: git("config", k, at=ROOT) for k in ("user.name", "user.email", "remote.origin.url")}
    shutil.rmtree(OUT / "pages" / ".git", ignore_errors=True)
    git("init", "-q", "-b", "pages")
    # Each release follows the one before it: the web host can only pull what continues its own copy.
    git("fetch", "-q", "--depth=1", here["remote.origin.url"], "pages")
    git("reset", "-q", "--soft", "FETCH_HEAD")
    git("add", "-A")
    git("-c", f"user.name={here['user.name']}", "-c", f"user.email={here['user.email']}", "commit", "-q", "--allow-empty", "-m", f"The built pages of {git('rev-parse', '--short', 'HEAD', at=ROOT)}")
    git("push", "-q", here["remote.origin.url"], "pages")
    print("sent to the branch pages")


if __name__ == "__main__":
    for step in sys.argv[1:] or sys.exit(__doc__):
        {"texts": texts, "engine": engine, "pages": pages, "branch": branch}[step]()
