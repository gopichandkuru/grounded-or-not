import re
from typing import List

def normalize(text: str) -> str:
    text = text.lower().replace("’", "'")
    text = re.sub(r"[^a-z0-9%$.,' -]", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def split_sentences(text: str) -> List[str]:
    # Conservative sentence segmentation; keeps decimals such as 2.5 intact.
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", text.strip())
    return [p.strip() for p in parts if p.strip()]

def tokens(text: str):
    return set(re.findall(r"[a-z0-9]+(?:'[a-z]+)?", normalize(text)))
