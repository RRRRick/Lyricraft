#!/usr/bin/env python3
"""Summarize diagnostic trials without selecting or approving a fit automatically."""
import argparse
import csv
import json
import os
from pathlib import Path


def trial_paths(root):
    # The generated experiment-summary.json matches experiment-*.json itself.
    return [root/'forced-ima-once.json',
            *[path for path in sorted(root.glob('experiment-*.json')) if path.name!='experiment-summary.json'],
            *sorted(root.glob('anchored-*.json'))]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory',type=Path,default=Path('into_a_trance/alignment'))
    args=p.parse_args()
    root=args.directory
    rows=[]
    paths=trial_paths(root)
    for path in paths:
        d=json.loads(path.read_text(encoding='utf-8'))
        group=next(g for g in d['groups'] if g['id']=='v1-l1-en')
        expected=[ph for g in d['pronunciation_proposal']['groups'] for ph in g['phones']]
        if [ph['phone'] for ph in d['phones']]!=expected:
            raise ValueError(f'Source phone sequence differs: {path}')
        rows.append({'trial':path.stem,'audio_seconds':d['duration_seconds'],'phone_count':len(d['phones']),
                     'shorter_than_20ms':len(d['quality_flags']),
                     'longest_phone_seconds':max(ph['end_local']-ph['start_local'] for ph in d['phones']),
                     'floatin_onset_seconds':group['start_song'],
                     'uses_user_anchor':bool(d.get('user_time_priors')),
                     'raw_model_statistic':d['raw_model_confidence'],
                     'accepted':False})
    (root/'experiment-summary.json').write_text(json.dumps({'rows':rows,'warning':'All model boundaries unconfirmed. Source inputs and durations differ. Anchor-assisted agreement is not independent validation.'},indent=2)+'\n')
    with (root/'experiment-summary.csv').open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    os.environ.setdefault('MPLCONFIGDIR',str(Path('.cache/matplotlib').resolve()))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    import soundfile as sf
    y,sr=sf.read(root/'line1-window-21-25.wav')
    if y.ndim==2:y=y.mean(axis=1)
    block=max(1,sr//100)
    count=len(y)//block
    envelope=np.abs(y[:count*block].reshape(count,block)).max(axis=1)
    times=21+(np.arange(count)+.5)*block/sr
    cases=[('forced-ima-once','Mix, 15s context'),('experiment-center','Mid/side, 15s context'),
           ('experiment-line1-window','Mix, 4s window'),('experiment-line1-center','Mid/side, 4s window'),
           ('anchored-mix','Mix + USER time prior'),('anchored-center','Mid/side + USER prior')]
    fig,(waveax,ax)=plt.subplots(2,1,figsize=(11,6),sharex=True,gridspec_kw={'height_ratios':[1,3]})
    waveax.fill_between(times,-envelope,envelope,color='#94a3b8',linewidth=0)
    waveax.set_ylabel('Mix amplitude');waveax.set_title('First-line boundary comparison — all phonetic timings unconfirmed')
    colors=['#3b82f6','#f59e0b']
    for row,(name,label) in enumerate(cases):
        d=json.loads((root/f'{name}.json').read_text())
        for column,gid in enumerate(['v1-l1-ja','v1-l1-en']):
            g=next(g for g in d['groups'] if g['id']==gid)
            start,end=g['start_song'],g['end_song']
            ax.barh(row,end-start,left=start,height=.6,color=colors[column],label=['Japanese phrase','Floatin\''][column] if row==0 else None)
        onset=next(g['start_song'] for g in d['groups'] if g['id']=='v1-l1-en')
        ax.text(onset+.02,row+.39,f'{onset:.2f}s',fontsize=8)
    for axis in (waveax,ax):axis.axvline(22.8,color='#dc2626',linestyle='--',label='User: ~22.8s')
    ax.set_yticks(range(len(cases)),[label for _,label in cases]);ax.invert_yaxis()
    ax.set_xlim(21,25);ax.set_xlabel('Position in original song (seconds)');ax.grid(axis='x',alpha=.2)
    ax.legend(loc='upper left',bbox_to_anchor=(0,-.18),ncol=3,frameon=False)
    fig.tight_layout();fig.savefig(root/'first-line-comparison.png',dpi=160,bbox_inches='tight');plt.close(fig)
    print('Summarized',len(rows),'trials; saved CSV, JSON and boundary comparison figure.')


if __name__=='__main__':main()
