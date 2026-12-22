from typing import List

from ai_engine.utils import fmt_ts


def build_chunks(utterances: List[dict], max_words: int = 550) -> List[dict]:
    """Group consecutive utterances into chunks of about `max_words` words.

    utterances: [{start, end, speaker_name, text}]
    returns:    [{start_sec, end_sec, text, text_ts, utterances}]
    `text` is "Name: sentence" lines; `text_ts` adds a [HH:MM:SS] prefix (used by the LLM extractors).
    """
    chunks, cur, words = [], [], 0
    for u in utterances:
        n = len(u["text"].split())
        if cur and words + n > max_words:
            chunks.append(cur)
            cur, words = [], 0
        cur.append(u)
        words += n
    if cur:
        chunks.append(cur)
    return [
        {
            "start_sec": c[0]["start"],
            "end_sec": c[-1]["end"],
            "text": "\n".join(f'{u["speaker_name"]}: {u["text"]}' for u in c),
            "text_ts": "\n".join(f'[{fmt_ts(u["start"])}] {u["speaker_name"]}: {u["text"]}' for u in c),
            "utterances": c,
        }
        for c in chunks
    ]
