#!/usr/bin/env python3
"""Split a trusted local recording into PCM chunks and record offsets. No transcription."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import wave
from media_audit import probe, rate


def audio_bounds(info):
    # Output-side -ss uses the container timeline; -map 0:a:0 selects only
    # the first audio track, which need not span the entire recording.
    audio = next((s for s in info.get('streams', []) if s.get('codec_type') == 'audio'), None)
    if audio is None:
        raise ValueError('audio stream missing')
    container = info.get('format', {})
    origin = rate(container.get('start_time')) or 0.
    start = rate(audio.get('start_time'))
    offset = 0. if start is None else start - origin
    length = rate(audio.get('duration'))
    end = offset + length if length is not None else rate(container.get('duration'))
    start = max(0., offset)
    if end is None or not math.isfinite(end) or end <= start:
        raise ValueError('duration unknown')
    return start, end


def plan_chunks(start, stop, seconds, overlap):
    # Use the same millisecond tail tolerance for planning and rendering.
    # The first full chunk covers seconds, not just the overlap stride.
    step = seconds - overlap
    bounds = []
    while start < stop - 0.001:
        if len(bounds) == 10000:
            raise ValueError('too many chunks')
        end = min(start + seconds, stop)
        if end <= start:
            raise ValueError('chunk duration too small at this offset')
        bounds.append((start, end))
        if end >= stop:
            break
        next_start = start + step
        if next_start <= start:
            raise ValueError('chunk step too small to advance at this offset')
        start = next_start
    if not bounds:
        raise ValueError('selected audio is too short to plan a chunk')
    return bounds


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--seconds',type=float,default=120);p.add_argument('--overlap',type=float,default=2);a=p.parse_args()
    try:
        if not math.isfinite(a.seconds) or not math.isfinite(a.overlap) or not 0<=a.overlap<a.seconds or a.seconds<=0:raise ValueError('need 0 <= overlap < seconds')
        start,stop=audio_bounds(probe(a.input))
        bounds=plan_chunks(start,stop,a.seconds,a.overlap)
        a.out.mkdir(parents=True,exist_ok=False);records=[]
        for index,(start,end) in enumerate(bounds):
            name=f'chunk-{index:04d}.wav'
            subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-protocol_whitelist','file,pipe',
                            '-i',str(a.input.resolve()),'-ss',str(start),'-t',str(end-start),'-map','0:a:0',
                            '-vn','-ac','1','-ar','16000','-c:a','pcm_s16le',str(a.out/name)],check=True,timeout=300)
            # FFmpeg can exit zero with a header-only WAV past the selected stream.
            with wave.open(str(a.out/name), 'rb') as rendered:
                if not rendered.getnframes():
                    raise ValueError(f'{name} contains no audio frames; check the selected stream duration')
            records.append({'audio_file':name,'offset_seconds':start,'end_seconds':end,'segments_file':f'chunk-{index:04d}.segments.json','transcribed':False})
            (a.out/'chunks.json').write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(f'{len(records)} chunks written; no ASR requests made.');return 0
    except (OSError,ValueError,EOFError,wave.Error,subprocess.SubprocessError) as e:print(f'Error: {e}; preserve partial output.',file=sys.stderr);return 2
if __name__=='__main__':raise SystemExit(main())
