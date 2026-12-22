from transcript_alignment.aligner import align


def words(text, start, step=0.4):
    return [{"word": (" " if i else " ") + w, "start": start + i * step, "end": start + i * step + 0.35, "prob": 0.9}
            for i, w in enumerate(text.split())]


def seg(text, start):
    w = words(text, start)
    return {"start": start, "end": w[-1]["end"], "text": text, "words": w}


def test_two_speakers_are_split():
    segs = [seg("hello everyone welcome to the meeting", 0.0), seg("thanks for having me today", 4.0)]
    turns = [{"start": 0.0, "end": 3.0, "speaker": "SPEAKER_00"}, {"start": 3.9, "end": 7.0, "speaker": "SPEAKER_01"}]
    out = align(segs, turns)
    assert [u["speaker"] for u in out] == ["SPEAKER_00", "SPEAKER_01"]
    assert out[0]["text"] == "hello everyone welcome to the meeting"


def test_speaker_change_inside_one_whisper_segment():
    segs = [seg("yes I agree. no I disagree completely", 0.0)]  # 7 words, 0.0 - 2.75
    turns = [{"start": 0.0, "end": 1.5, "speaker": "A"}, {"start": 1.5, "end": 3.0, "speaker": "B"}]
    out = align(segs, turns)
    assert [u["speaker"] for u in out] == ["A", "B"]


def test_no_turns_uses_single_speaker():
    out = align([seg("just one person talking here", 0.0)], [])
    assert len(out) == 1 and out[0]["speaker"] == "SPEAKER_00"


def test_long_pause_splits_same_speaker():
    segs = [seg("first part", 0.0), seg("second part", 10.0)]
    out = align(segs, [{"start": 0, "end": 12, "speaker": "A"}])
    assert len(out) == 2


def test_gap_words_inherit_nearest_speaker():
    segs = [seg("words in a gap", 5.0)]
    out = align(segs, [{"start": 0, "end": 4.8, "speaker": "A"}, {"start": 20, "end": 25, "speaker": "B"}])
    assert out[0]["speaker"] == "A"


def test_empty_input():
    assert align([], []) == []
