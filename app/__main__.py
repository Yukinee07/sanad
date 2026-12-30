"""python -m app: start the site and open it in the browser once it is ready."""

from __future__ import annotations

import argparse
import threading
import time
import urllib.request
import webbrowser

import uvicorn


def main() -> None:
    p = argparse.ArgumentParser(description="Start the hadith search site.")
    p.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 to let other devices on your network open it")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--no-browser", action="store_true")
    a = p.parse_args()
    url = f"http://localhost:{a.port}/"

    def open_when_ready() -> None:
        for _ in range(120):
            try:
                urllib.request.urlopen(url + "api/stats", timeout=2)
            except OSError:
                time.sleep(1)
                continue
            print(f"\n  Ready: {url}\n", flush=True)
            if not a.no_browser:
                webbrowser.open(url)
            return

    print("Loading the texts and models. This takes a few seconds.", flush=True)
    threading.Thread(target=open_when_ready, daemon=True).start()
    uvicorn.run("app.main:app", host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
