"""Download every source into data/raw. Safe to run again: finished files are kept."""

from __future__ import annotations

import json
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
GH = "https://raw.githubusercontent.com"
HF = "https://huggingface.co/datasets"
ENGINE = f"{GH}/TheAbubakrAbu/Hadith-JSON-Engine/HEAD"
FAWAZ = f"{GH}/fawazahmed0/hadith-api/1"
ITI = f"{GH}/OpenITI"

FILES = {
    "hadith-kg/hadith-kg.db": f"{HF}/emadjumaah/hadith-kg/resolve/main/hadith-kg.db",
    "open-hadith-data/hadiths.db": "https://github.com/Jaguar16/open-hadith-data/releases/download/v1.1.0/hadiths.db",
    "hadith-api/info.json": f"{FAWAZ}/info.min.json",
    "hadeethenc/all_hadiths.jsonl": f"{HF}/Islamiccontent/Hadith-Dataset/resolve/main/all_hadiths.jsonl",
    "hadeethenc/hadeethenc-en.parquet": f"{HF}/quranlab/hadith/resolve/main/hadeethenc-en/train-00000-of-00001.parquet",
    "isnad-graph-lab/chains.parquet": f"{GH}/larsbx/isnad-graph-lab/HEAD/data/graph/chains.parquet",
    "itqan/ahmed/arnaut_grades.json": f"{GH}/R3GENESI5/Itqan/HEAD/app/data/sunni/ahmed/arnaut_grades.json",
    "rawis/kaggle_rawis.csv": f"{GH}/OmarShafie/hadith/HEAD/data/kaggle_rawis.csv",
    "rawis/kaggle_hadiths_clean.csv": f"{GH}/OmarShafie/hadith/HEAD/data/kaggle_hadiths_clean.csv",
    "openiti/musnad_25794.txt": f"{ITI}/0250AH/HEAD/data/0241IbnHanbal/0241IbnHanbal.Musnad/0241IbnHanbal.Musnad.Shamela0025794-ara1.mARkdown",
    "openiti/hibban_1734.txt": f"{ITI}/0750AH/HEAD/data/0739CalaDinIbnBalban/0739CalaDinIbnBalban.Ihsan/0739CalaDinIbnBalban.Ihsan.Sham19Y0001734-ara1",
    "openiti/hakim_2266.txt": f"{ITI}/0425AH/HEAD/data/0405HakimNaysaburi/0405HakimNaysaburi.Mustadrak/0405HakimNaysaburi.Mustadrak.Shamela0002266-ara1",
    "openiti/abuyala_12520.txt": f"{ITI}/0325AH/HEAD/data/0307AbuYaclaMawsili/0307AbuYaclaMawsili.Musnad/0307AbuYaclaMawsili.Musnad.Shamela0012520-ara1",
    "openiti/khuzayma_1446.txt": f"{ITI}/0325AH/HEAD/data/0311IbnKhuzaymaNaysaburi/0311IbnKhuzaymaNaysaburi.Sahih/0311IbnKhuzaymaNaysaburi.Sahih.Shamela0001446-ara1",
    "openiti/darimi_21795.txt": f"{ITI}/0275AH/HEAD/data/0255CabdAllahDarimi/0255CabdAllahDarimi.Sunan/0255CabdAllahDarimi.Sunan.Shamela0021795-ara3",
    "openiti/adab_12991.txt": f"{ITI}/0275AH/HEAD/data/0256Bukhari/0256Bukhari.AdabMufrad/0256Bukhari.AdabMufrad.Shamela0012991-ara1",
    "openiti/albani_tirmidhi.txt": f"{ITI}/1425AH/HEAD/data/1420MuhammadNasirDinAlbani/1420MuhammadNasirDinAlbani.SahihWaDacifSunanTirmidhi/1420MuhammadNasirDinAlbani.SahihWaDacifSunanTirmidhi.Shamela0000782-ara1",
}
# Printed editions whose footnotes hold the scholars' own rulings (see pipeline/printed.py)
for book in "1726 1435 1198 1147 1148 117359 1363 1339 98138 8360 700 9111 17757 512".split():
    FILES[f"shamela/{book}.db.gz"] = f"{HF}/mundiah/shamela-db/resolve/main/books/{book}.db.gz"
for p in (
    "the_9_books/bukhari the_9_books/muslim the_9_books/nasai the_9_books/abudawud the_9_books/tirmidhi the_9_books/ibnmajah the_9_books/malik the_9_books/ahmed "
    "the_9_books/darimi forties/qudsi40 forties/nawawi40 forties/shahwaliullah40 other_books/riyad_assalihin other_books/aladab_almufrad other_books/shamail_muhammadiyah"
).split():
    FILES[f"engine/by_book/{p.split('/')[1]}.json"] = f"{ENGINE}/db/by_book/{p}.json"
# The fatwas. The Arabic edition of Islam Q&A settles which narration its English cites.
for f in "islamqainfoen islamweb_en daralifta seekersguidance darulifta_deoband banuri islamqainfoar".split():
    FILES[f"fatwa/{f}_qa.jsonl"] = f"https://github.com/yasinULLAH/Islamic-Fatwa-QA-Corpus/releases/download/data-latest/{f}_qa.jsonl"
# To tell a verse from a hadith in a fatwa. The text of the Tanzil Project, unchanged (CC BY 3.0)
FILES["quran/simple-clean.txt"] = "https://tanzil.net/pub/download/index.php?quranType=simple-clean&outType=txt-2&agree=true"
for b in ("abudawud", "tirmidhi", "nasai", "ibnmajah", "malik"):
    FILES[f"hadith-api/editions/ara-{b}.json"] = f"{FAWAZ}/editions/ara-{b}.min.json"
# The Urdu translations, and the Arabic beside them by which they are matched to our entries.
for b in ("bukhari", "muslim"):
    FILES[f"hadith-api/editions/ara-{b}.json"] = f"{FAWAZ}/editions/ara-{b}.min.json"
for b in ("bukhari", "muslim", "abudawud", "tirmidhi", "nasai", "ibnmajah", "malik"):
    FILES[f"hadith-api/editions/urd-{b}.json"] = f"{FAWAZ}/editions/urd-{b}.min.json"


def fetch(item) -> str:
    name, url = item
    path = RAW / name
    if path.exists() and path.stat().st_size:
        return f"have  {name}"
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    for _ in range(8):  # large files are resumed where a dropped connection left them
        have = part.stat().st_size if part.exists() else 0
        req = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
        try:
            with urllib.request.urlopen(req, timeout=60) as r, open(part, "ab" if have and r.status == 206 else "wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
                size = r.headers.get("Content-Range", "").rpartition("/")[2] or r.headers.get("Content-Length")
        except OSError as e:
            err = e
            continue
        if not size or part.stat().st_size >= int(size):
            part.replace(path)
            return f"got   {name} ({path.stat().st_size / 1e6:.0f} MB)"
    raise RuntimeError(f"could not download {name}: {err}")


def main() -> None:
    with ThreadPoolExecutor(6) as ex:
        for line in ex.map(fetch, FILES.items()):
            print(line, flush=True)
    if not (RAW / "lk" / "Bukhari").exists():
        subprocess.run(["git", "clone", "-q", "--depth", "1", "https://github.com/ShathaTm/LK-Hadith-Corpus.git", str(RAW / "lk")], check=True)
    for f in ("hadith-api/info.json", "engine/by_book/bukhari.json"):
        json.loads((RAW / f).read_text(encoding="utf-8"))
    print("all sources in place")


if __name__ == "__main__":
    main()
