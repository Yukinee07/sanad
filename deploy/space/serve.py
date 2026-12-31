"""Starts Sanad's engine on a Hugging Face Space (deploy/README.md)."""

import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault("HADITH_CARD", "on")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "8")  # 192 cores are in sight here, but only 16 may be used

import spaces  # noqa: E402, F401  before torch
import uvicorn  # noqa: E402
from spaces.zero.middleware import ZeroGPUMiddleware  # noqa: E402

HERE = Path(__file__).resolve().parent
# The stores are attached over the network. Searching needs the files on the disk here.
STORES = ((Path("/texts/build"), "*", HERE / "data" / "build"), (Path("/texts/models/malay"), "*", HERE / "data" / "models" / "malay"), (Path("/narrations"), "hadith-kg.db", HERE / "data" / "raw" / "hadith-kg"))

began = time.time()
jobs = []
for store, names, here in STORES:
    here.mkdir(parents=True, exist_ok=True)
    jobs += [(f, here / f.name) for f in sorted(store.glob(names)) if not (here / f.name).exists() or (here / f.name).stat().st_size != f.stat().st_size]
with ThreadPoolExecutor(8) as pool:
    list(pool.map(lambda x: shutil.copyfile(*x), jobs))
print(f"brought {len(jobs)} files, {sum(b.stat().st_size for _, b in jobs) / 1e9:.1f} GB, in {time.time() - began:.0f} s", flush=True)

if os.environ["HADITH_CARD"] == "on":
    from app import card  # noqa: F401  the models have to be on the card before the start
from app.main import app  # noqa: E402

app.add_middleware(ZeroGPUMiddleware)  # tells the card's keeper for which visitor it works
uvicorn.run(app, host="0.0.0.0", port=7860, log_level="warning")
