"""Word/phrase frequency analysis for free_text responses."""
import re
from collections import Counter


def text_frequency(
    responses: list[str],
    top_n: int = 30,
    min_word_length: int = 2,
    stop_words: set[str] | None = None,
) -> dict:
    """
    Compute word frequency from free-text responses.

    Handles Latin scripts and CJK characters (Chinese/Japanese).
    Returns top_n words by frequency plus the raw response list.
    """
    _stop = stop_words or set()
    all_words: list[str] = []

    for resp in responses:
        if not resp:
            continue
        # CJK: split by character; Latin: split by word boundary
        cjk = re.findall(r"[一-鿿぀-ヿ가-힯]", resp)
        latin = re.findall(r"\b[a-zA-ZÀ-ÿ]{" + str(min_word_length) + r",}\b", resp.lower())
        all_words.extend(cjk)
        all_words.extend(w for w in latin if w not in _stop)

    counter = Counter(all_words)
    total = len(responses)
    non_empty = sum(1 for r in responses if r and r.strip())

    return {
        "method": "text_frequency",
        "total_responses": total,
        "non_empty_responses": non_empty,
        "unique_words": len(counter),
        "word_freq": [
            {
                "word": word,
                "count": count,
                "pct": round(count / non_empty * 100, 1) if non_empty else 0,
            }
            for word, count in counter.most_common(top_n)
        ],
        "responses": responses[:300],
    }
