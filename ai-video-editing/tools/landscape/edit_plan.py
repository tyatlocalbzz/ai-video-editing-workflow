"""Map original source frames to the retained edit."""
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
import json

@dataclass(frozen=True)
class Span:
    source_in: int
    source_out: int
    output_in: int
    crop: str
    note: str

    @property
    def length(self):
        return self.source_out - self.source_in

    @property
    def output_out(self):
        return self.output_in + self.length

    def project(self, start, end):
        if self.source_in <= start < end <= self.source_out:
            return start - self.source_in + self.output_in, end - self.source_in + self.output_in
        return None

    def unproject(self, start, end):
        if self.output_in <= start < end <= self.output_out:
            return start - self.output_in + self.source_in, end - self.output_in + self.source_in
        return None

def load_edit(plan_path: Path):
    plan = json.loads(plan_path.read_text())
    fps = Fraction(plan['fps'])
    origin = plan['absolute_parent_start']
    timeline = []
    output = 0
    for clip in plan['retained']:
        start, end = (round((clip[key] - origin) * fps) for key in ('start','end'))
        if start < 0 or end <= start:
            raise ValueError(f'Invalid retained range: {clip}')
        span = Span(start, end, output, clip['crop'], clip['note'])
        timeline.append(span)
        output = span.output_out
    if not timeline:
        raise ValueError('Edit must have at least one retained span')
    return fps, timeline
