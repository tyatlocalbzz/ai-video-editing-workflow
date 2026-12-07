"""Map cues on one source frame clock to a reordered timeline. Ranges are half-open."""
def map_cues(ranges, cues):
    if not ranges or any(not (0 <= start < end) for start, end in ranges):
        raise ValueError("Expected nonempty forward source ranges")
    previous_end = 0
    for start, end, *fields in cues:
        if not previous_end <= start < end:
            raise ValueError(f"Overlapping or invalid source cue at frame {start}")
        previous_end = end
    result = []
    offset = 0
    for first, last in ranges:
        for start, end, *fields in cues:
            if end <= first or start >= last:
                continue
            if start < first or end > last:
                raise ValueError(f"Review cue {start}:{end} crossing retained boundary {first}:{last}")
            result.append([offset + start-first, offset + end-first, *fields])
        offset += last-first
    return result
