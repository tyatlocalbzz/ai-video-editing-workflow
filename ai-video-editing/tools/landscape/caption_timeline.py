"""Generate short phrase cues from source-timed words and the picture edit."""
from bisect import bisect_right
from fractions import Fraction
from itertools import groupby
from pathlib import Path
import json,re
from edit_plan import load_edit

CONNECTORS={'a','an','the','for','of','to','from','and','but','with','that','in','your','my','our',
            'it’s',"it's",'their','they','you','i','if','can','would','into','at'}

def display(word):
    return word.strip().strip('.,!?;:“”"').replace("’","'")

def score_break(words, next_word, fps):
    _,b,last,old_hint,_=words[-1]
    duration=(b-words[0][0])/fps
    trailing=display(last).lower()
    gap=0 if next_word is None else (next_word[0]-b)/fps
    return (2.2 + abs(len(words)-3.8)*.28 + max(0,.52-duration)*8
            + (2.0 if trailing in CONNECTORS and next_word else 0)
            - (1.55 if last.endswith(('.', '?', '!')) else .8 if last.endswith(',') else 0)
            - min(gap,.25)*3 - (.15 if old_hint else 0))

def phrases(words,style,fps):
    n=len(words)
    best=[0.]*(n+1)
    end_at=[n]*(n+1)
    for i in range(n-1,-1,-1):
        candidates=[]
        for j in range(i+1,min(n,i+style['max_words'])+1):
            part=words[i:j]
            if j>i+1 and (
                (words[j-1][0]-words[j-2][1])/fps >= (
                    max(.36,style['pause_seconds']) if display(words[j-2][2]).lower() in CONNECTORS
                    or (words[j-2][1]-words[j-2][0])/fps<.26 else style['pause_seconds']
                )
                or words[j-2][2].endswith(('?','!','.'))
                or part[-1][1]-part[0][0]>style['max_duration_seconds']*fps
                or len(' '.join(display(w[2]) for w in part))>style['max_characters']
            ):
                break
            following=words[j] if j<n else None
            candidates.append((score_break(part,following,fps)+best[j],j))
        best[i],end_at[i]=min(candidates)
    i=0
    while i<n:
        yield words[i:end_at[i]]
        i=end_at[i]

def caption_text(part,style,source_start):
    text=' '.join(display(w[2]) for w in part)
    if 'emphasis_by_source_frame' in style:
        highlights=style['emphasis_by_source_frame'].get(str(source_start),[])
        if not highlights:
            return text
        pattern=r'(?<!\w)(?:'+'|'.join(re.escape(phrase) for phrase in highlights)+r')(?!\w)'
        matches=list(re.finditer(pattern,text,re.I))
        if [match.group().lower() for match in matches]!=[phrase.lower() for phrase in highlights]:
            raise ValueError(f'Emphasis at source frame {source_start} no longer matches: {text!r}')
        return re.sub(pattern,lambda match: f'*{match.group()}*',text,flags=re.I)
    for words in style['emphasis']:
        match=re.search(r'(?<!\w)'+re.escape(words)+r'(?!\w)',text,re.I)
        if match:
            return text[:match.start()]+'*'+match.group()+'*'+text[match.end():]
    return text

def build_cues(plan_path: Path,bank_path: Path,style_path: Path):
    rate,spans=load_edit(plan_path)
    fps=float(rate)
    bank=json.loads(bank_path.read_text())
    style=json.loads(style_path.read_text())
    if Fraction(bank['fps'])!=rate:
        raise ValueError('Word bank and picture frame rates differ')
    side_start,side_end=[round(t*rate) for t in style['speaker_side_source_seconds']]
    phrase_breaks=sorted(style.get('phrase_breaks_source_frames', []))
    cues=[]
    for span in spans:
        if not any(a<=span.source_in and span.source_out<=b for a,b in bank['coverage']):
            raise ValueError('Restored footage needs source word timings before caption export')
        projected=[]
        offset=span.output_in-span.source_in
        for a,b,word,hint in bank['words']:
            if a < span.source_out and b > span.source_in and not span.source_in <= a < b <= span.source_out:
                raise ValueError(f"Review word at source frames {a}–{b} across the retained boundary")
            location=span.project(a,b)
            if location:
                center=style['speaker_side_center'] if side_start<=(a+b)/2<side_end else 640
                projected.append((*location,word,hint,center))
        for (center,_),run in groupby(projected,key=lambda word:(word[4],bisect_right(phrase_breaks,word[0]-offset))):
            parts=list(phrases(list(run),style,fps))
            for i,part in enumerate(parts):
                following=parts[i+1][0][0] if i+1<len(parts) else span.output_out
                a,b=part[0][0],min(parts[i][-1][1]+style['tail_frames'],following)
                source_start=a-span.output_in+span.source_in
                cues.append([a,b,caption_text(part,style,source_start),style['baseline_at_1080'],style['size_at_1080'],center])
    for i in range(len(cues)-1):
        cues[i][1]=min(cues[i][1],cues[i+1][0])
    assert all(a<b for a,b,*_ in cues)
    return {'fps':fps,'duration_frames':spans[-1].output_out,'source_version':bank['source'],
            'edit_plan':plan_path.name,'preset':'Sales Script Reveal v002','canvas':[1280,720],
            'cue_format':['start_frame','end_frame','text','baseline_at_1080','size_at_1080','center_x'],'cues':cues}
