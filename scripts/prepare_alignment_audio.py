#!/usr/bin/env python3
"""Create explicitly-labelled DSP controls for alignment; never claim isolated vocals."""
from __future__ import annotations
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import time


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--audio',type=Path,required=True)
    p.add_argument('--output-dir',type=Path,required=True)
    p.add_argument('--start',type=float,default=21)
    p.add_argument('--end',type=float,default=36)
    p.add_argument('--context-start',type=float,default=18)
    p.add_argument('--context-end',type=float,default=42)
    args=p.parse_args()
    if not 0<=args.context_start<=args.start<args.end<=args.context_end:
        p.error('Context must enclose target interval')
    os.environ.setdefault('NUMBA_CACHE_DIR',str(Path('.cache/numba').resolve()))
    import librosa
    import numpy as np
    import soundfile as sf
    from scipy.signal import butter,sosfiltfilt
    from threadpoolctl import threadpool_limits
    started=time.monotonic()
    args.output_dir.mkdir(parents=True,exist_ok=True)
    with threadpool_limits(limits=4):
        stereo,sr=librosa.load(args.audio,sr=44100,mono=False,offset=args.context_start,
                               duration=args.context_end-args.context_start)
        if stereo.ndim!=2 or stereo.shape[0]!=2:
            raise ValueError('Stereo control requires two-channel input')
        left,right=stereo
        mono=(left+right)/2
        target_start=round((args.start-args.context_start)*sr)
        target_end=round((args.end-args.context_start)*sr)
        if target_end>len(mono):raise ValueError('Source does not cover requested target')
        signals={}
        def save(name,waveform,method,parameters):
            clip=waveform[target_start:target_end].astype(np.float32)
            if len(clip)!=target_end-target_start or not np.isfinite(clip).all():
                raise ValueError('Invalid derived audio')
            # Preserve relative loudness, scaling only to avoid integer clipping.
            scale=max(1.0,float(np.max(np.abs(clip)))/0.98)
            clip/=scale
            path=args.output_dir/f'{name}.wav'
            sf.write(path,clip,sr,subtype='PCM_16')
            signals[name]={'path':str(path),'method':method,'parameters':parameters,
                           'sample_rate':sr,'samples':len(clip),'song_offset':args.start,
                           'peak_scale_divisor':scale,'rms':float(np.sqrt(np.mean(clip**2))),
                           'sha256':sha256(path.read_bytes()).hexdigest(),
                           'warning':'DSP control; not a verified isolated vocal recording.'}
            print('Saved',name,flush=True)
        save('mono-control',mono,'plain stereo average',{})
        sos=butter(4,[150,8000],btype='bandpass',fs=sr,output='sos')
        save('bandpass-control',sosfiltfilt(sos,mono),'band-pass control',{'low_hz':150,'high_hz':8000})
        hop=512
        D_left=librosa.stft(left,n_fft=2048,hop_length=hop)
        D_right=librosa.stft(right,n_fft=2048,hop_length=hop)
        mid=(D_left+D_right)/2
        side=(D_left-D_right)/2
        center_mask=(np.abs(mid)/(np.abs(mid)+np.abs(side)+1e-8))**2
        center=librosa.istft(mid*center_mask,hop_length=hop,length=len(mono),dtype=np.float32)
        save('center-control',center,'stereo mid/side soft mask',{'mask_power':2})
        harmonic_mask,_=librosa.decompose.hpss(mid,mask=True,margin=(2,2))
        harmonic=librosa.istft(mid*harmonic_mask,hop_length=hop,length=len(mono),dtype=np.float32)
        save('harmonic-control',harmonic,'harmonic/percussive spectral masking',{'margin':2})
        magnitude=np.abs(mid)
        print('Computing repetition-based accompaniment estimate...',flush=True)
        # Affinity stores the same neighbor support without librosa 0.9's removed
        # np.bool connectivity cast. Median aggregation ignores affinity weights.
        background=librosa.decompose.nn_filter(magnitude,aggregate=np.median,metric='cosine',
                        width=round(2*sr/hop),k=20,sparse=True,mode='affinity')
        background=np.minimum(background,magnitude)
        foreground=np.maximum(0,magnitude-background)
        for margin in [2,5]:
            mask=librosa.util.softmask(foreground,margin*background,power=2)
            y=librosa.istft(mid*mask,hop_length=hop,length=len(mono),dtype=np.float32)
            save(f'repet-margin{margin}',y,'REPET-SIM-style non-local spectral suppression',
                 {'n_fft':2048,'hop_length':hop,'neighbor_count':20,'exclude_seconds':2,
                  'margin':margin,'mask_power':2})
    manifest={'source_audio':str(args.audio),'source_sha256':sha256(args.audio.read_bytes()).hexdigest(),
              'context_song_interval':[args.context_start,args.context_end],
              'target_song_interval':[args.start,args.end],
              'all_outputs_unconfirmed':True,'signals':signals,'elapsed_seconds':time.monotonic()-started}
    (args.output_dir/'manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('Finished in',round(manifest['elapsed_seconds'],2),'seconds',flush=True)


if __name__=='__main__':main()
