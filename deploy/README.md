# Sanad on the web

The engine needs about 5 GB of memory and reads some 150 passages for every question, which is more than ordinary web hosting allows. So the site stands on two legs:

* **The pages** are plain files on any web hosting. They hold no texts and ask the engine for everything.
* **The engine** runs on a [Hugging Face Space](https://huggingface.co/docs/hub/spaces-overview) with ZeroGPU, which lends a graphics card for the length of each call. If no card is free, or a visitor has used up the day's share, it reads on the processor instead.
* **The texts** lie in a private store that only the engine can read. They are not in this repository, because they belong to others.

A Space that nobody has used for two days goes to sleep. The first visitor after that sees that the search is starting up, and waits a minute or two.

## Putting it up

Log in once with `hf auth login`, build the data (see the main README), then:

```
uv run --with "huggingface_hub>=1.0" python deploy/publish.py texts engine pages branch
```

* The Space is created as a private one. Look at it, then make it public in its settings: the pages cannot reach a private engine.
* Let the web hosting take the branch `pages` of this repository, or upload `deploy/out/pages` by hand. The addresses of both halves are at the top of `publish.py`.

## Settings of the engine

| Variable | What it does |
|---|---|
| `HADITH_PAGES` | The address of the pages, which may ask this engine |
| `HADITH_ONLY_LINK` | Fatwa bodies that are shown by title and link only, for example until they have agreed |
| `HADITH_CARD` | `on` where there is a graphics card. `serve.py` sets it |
| `HADITH_FRAMES` | Other sites that may show this one inside a page of theirs |
