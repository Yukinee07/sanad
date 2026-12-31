"""Reads a question in Malay, or in the Malay and English that Malaysians mix, as English.

Only the question passes through this program. A narration or a fatwa never does.
"""

from __future__ import annotations

import re
from pathlib import Path

from app.embed import MODELS

REPO = "mesolitica/nanot5-base-malaysian-translation-v2.1"
ASK = "terjemah ke Inggeris: "

# What the program does not know, or takes for something else. The longer ones come first.
WORDS = {
    "tidur meniarap": "sleeping on the stomach", "meniarap": "lying on the stomach", "habbatus sauda": "black seed", "habbatussauda": "black seed", "jintan hitam": "black seed",
    "bohong sunat": "white lie", "tipu sunat": "white lie", "kelebihan": "virtue", "keutamaan": "virtue", "fadhilat": "virtue", "fadilat": "virtue", "khasiat": "benefits",
    "balasan": "punishment or reward", "pahala": "reward", "azab": "punishment", "seksa kubur": "punishment of the grave", "bomoh": "fortune teller", "dukun": "fortune teller", "pawang": "fortune teller",
    "tengok nasib": "ask about my fortune", "tilik nasib": "fortune telling", "riba": "usury", "rasuah": "bribe", "zohor": "zuhr prayer",
    "asar": "asr prayer", "isyak": "isha prayer", "solat jumaat": "friday prayer", "solat jenazah": "funeral prayer", "solat malam": "night prayer", "solat sunat": "voluntary prayer", "puasa sunat": "voluntary fast",
    "solat": "prayer", "puasa": "fasting", "batal": "broken", "wuduk": "ablution", "wudhu": "ablution", "mandi junub": "ghusl after janaba", "mandi wajib": "ghusl", "junub": "janaba", "hadas": "ritual impurity",
    "how ah": "what should i do", "now how": "what should i do", "macam mana ni": "what should i do", "tocang": "braids", "kentut": "pass wind", "taubat": "repentance", "bertaubat": "repent", "istighfar": "asking forgiveness", "mengumpat": "backbiting", "umpat": "backbiting", "fitnah": "slander",
    "hasad": "envy", "dengki": "envy", "sedekah": "charity", "bersedekah": "give charity", "nafkah": "spending on family", "aqiqah": "aqiqah", "akikah": "aqiqah", "korban": "sacrifice", "tahlil": "tahlil",
    "nabi": "the prophet", "rasulullah": "the messenger of allah", "syurga": "paradise", "neraka": "hell", "kiamat": "day of judgement", "aurat": "awrah", "tudung": "hijab", "mahram": "mahram",
    "doa": "supplication", "si mati": "the deceased", "arwah": "the deceased", "babi": "pork", "arak": "wine", "judi": "gambling", "zina": "adultery", "talak": "divorce", "nikah": "marriage", "mas kahwin": "dowry", "iddah": "iddah",
    "cerai": "divorce", "merajuk": "angry with him", "cepat marah": "get angry quickly", "jiran": "neighbour", "jemu": "get tired",
}
_WORD = re.compile(r"(?<![\w'])(?:" + "|".join(map(re.escape, sorted(WORDS, key=len, reverse=True))) + r")(?![\w'])", re.I)


# Names of prayers it leaves as they are.
AFTER = {"subuh": "fajr prayer", "zuhur": "zuhr prayer", "nabi": "the prophet", "solat": "prayer", "wuduk": "ablution", "puasa": "fasting"}
_AFTER = re.compile(r"\b(?:" + "|".join(AFTER) + r")\b", re.I)


def ready(q: str) -> str:
    return _WORD.sub(lambda m: WORDS[m[0].lower()], q)


def here(at: Path = MODELS / "malay") -> bool:
    return (at / "model.bin").exists()


class Malay:
    def __init__(self, at: Path = MODELS / "malay", threads: int = 4) -> None:
        import ctranslate2
        from tokenizers import Tokenizer

        self.tok = Tokenizer.from_file(str(at / "tokenizer.json")).compile()
        self.model = ctranslate2.Translator(str(at), device="cpu", intra_threads=threads, compute_type="float32")

    def english(self, q: str) -> str:
        ids = [self.tok.id_to_token(i) for i in list(self.tok.encode(ASK + ready(q), add_special_tokens=False).ids)[:400]] + ["</s>"]
        said = self.model.translate_batch([ids], beam_size=4, max_decoding_length=min(120, 24 + 2 * len(ids)), no_repeat_ngram_size=5)[0].hypotheses[0]
        said = re.sub(r"\s+", " ", self.tok.decode([self.tok.token_to_id(x) for x in said])).strip()
        return _AFTER.sub(lambda m: AFTER[m[0].lower()], said)
