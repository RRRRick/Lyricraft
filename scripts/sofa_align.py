#!/usr/bin/env python3
"""Run the local SOFA CPU backend, preserving raw evidence and unconfirmed status.

Use .sofa-venv/bin/python; the main project keeps its specified Python 3.12.
Without --input, exports unconditioned CTC events, NOT a verified transcript.
With --input, expects JSON groups: [{id, line_id, text, phones: [...]}].
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from importlib import metadata
import json
import math
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def build_sequence(groups, vocabulary):
    if not groups:
        raise ValueError('No pronunciation groups supplied')
    ids = [group['id'] for group in groups]
    if len(set(ids)) != len(ids):
        raise ValueError('Duplicate pronunciation group ID')
    phones, owners = ['SP'], [-1]
    for index, group in enumerate(groups):
        if not group['phones']:
            raise ValueError(f"Empty phoneme group: {group['id']}")
        for phone in group['phones']:
            if phone not in vocabulary or not isinstance(vocabulary[phone], int) or vocabulary[phone] <= 0:
                raise ValueError(f"Unknown or silence phoneme in {group['id']}: {phone}")
            phones.append(phone)
            owners.append(index)
        phones.append('SP')
        # Explicit phrase boundaries are used for source grouping, not inferred breaths.
        boundary = index + 1 < len(groups) and groups[index + 1]['line_id'] != group['line_id']
        owners.append(-2 if boundary else -1)
    return phones, ids, owners


def make_feature_config(checkpoint_config, fmax_override=None):
    config = dict(checkpoint_config)
    if fmax_override is not None:
        if not math.isfinite(fmax_override) or not config['fmin'] < fmax_override <= config['sample_rate']/2:
            raise ValueError('Experimental fmax must exceed fmin and not exceed Nyquist')
        config['fmax'] = fmax_override
    return config


def compile_time_priors(anchors, word_ids, owners, frame_seconds, offset, duration):
    bounds = []
    for anchor in anchors:
        if anchor.get('source') != 'user_annotation':
            raise ValueError('Time anchors must identify user_annotation as their source')
        word_id = anchor['group_id']
        if word_id not in word_ids:
            raise ValueError(f'Unknown anchored source group: {word_id}')
        moment = anchor['song_time'] - offset
        tolerance = anchor['experiment_tolerance_seconds']
        if not math.isfinite(moment) or not math.isfinite(tolerance) or tolerance < 0 or not 0 <= moment < duration:
            raise ValueError('Anchor time/tolerance outside the audio interval')
        state_index = owners.index(word_ids.index(word_id))
        first = max(0, math.floor((moment-tolerance)/frame_seconds))
        last = math.ceil((moment+tolerance)/frame_seconds)
        bounds.append((state_index, first, last))
    bounds.sort()
    if len({item[0] for item in bounds}) != len(bounds):
        raise ValueError('Duplicate time anchors for one source group')
    if any(a[1]>b[1] or a[2]>b[2] for a,b in zip(bounds,bounds[1:])):
        raise ValueError('Time anchors conflict with source group order')
    return bounds


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audio', required=True, type=Path)
    parser.add_argument('--checkpoint', type=Path, default=ROOT/'vendor/SOFA/ckpt/akm_ja_v001/model.ckpt')
    parser.add_argument('--input', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--offset', type=float, default=0)
    parser.add_argument('--threads', type=int, default=4)
    parser.add_argument('--feature-fmax', type=float, help='Diagnostic override only; recorded separately from checkpoint parameters')
    parser.add_argument('--anchors', type=Path, help='JSON user time annotations; never treated as independent predictions')
    args = parser.parse_args(argv)
    if not math.isfinite(args.offset) or args.offset < 0 or args.threads < 1:
        parser.error('offset must be finite/nonnegative; threads must be positive')
    os.environ.setdefault('MPLCONFIGDIR', str(ROOT/'.cache/matplotlib'))
    os.environ.setdefault('NUMBA_CACHE_DIR', str(ROOT/'.cache/numba'))
    os.environ['CUDA_VISIBLE_DEVICES'] = ''
    sys.path.insert(0, str(ROOT/'vendor/SOFA'))
    import numpy as np
    import torch
    from modules.task.forced_alignment import LitForcedAlignmentTask
    from modules.utils.get_melspec import MelSpecExtractor
    from modules.utils.load_wav import load_wav

    started = time.monotonic()
    torch.set_num_threads(args.threads)
    checkpoint = torch.load(args.checkpoint, map_location='cpu', weights_only=True)
    model = LitForcedAlignmentTask(**checkpoint['hyper_parameters'])
    model.load_state_dict(checkpoint['state_dict'], strict=True)
    model.eval()
    model.set_inference_mode('force')
    print('Model loaded strictly on CPU.', flush=True)
    proposal = json.loads(args.input.read_text(encoding='utf-8')) if args.input else None
    anchors = json.loads(args.anchors.read_text(encoding='utf-8'))['anchors'] if args.anchors else []
    if anchors and proposal is None:
        raise ValueError('Time anchors require a supplied source pronunciation')
    if proposal is not None:
        phones, word_ids, owners = build_sequence(proposal['groups'], model.vocab)
    feature_config = make_feature_config(model.melspec_config, args.feature_fmax)
    extractor = MelSpecExtractor(**feature_config, device='cpu')
    waveform = load_wav(args.audio, torch.device('cpu'), model.melspec_config['sample_rate'])
    duration = len(waveform) / model.melspec_config['sample_rate']
    if anchors:
        frame_seconds = model.melspec_config['hop_length']/(model.melspec_config['sample_rate']*model.melspec_config['scale_factor'])
        model.alignment_state_bounds = compile_time_priors(anchors,word_ids,owners,frame_seconds,args.offset,duration)
    with torch.inference_mode():
        mel = extractor(waveform).detach().unsqueeze(0)
        std = mel.std()
        if not torch.isfinite(std) or std <= 0:
            raise ValueError('Audio has no usable spectral variation')
        mel = (mel - mel.mean()) / std
        mel = torch.repeat_interleave(mel, model.melspec_config['scale_factor'], dim=-1)
        print(f'Audio features ready: {duration:.3f}s.', flush=True)
        output = {
            'status': 'unconfirmed_model_output', 'mode': 'forced_alignment' if proposal else 'unconditioned_ctc',
            'audio': str(args.audio), 'audio_sha256': sha256(args.audio.read_bytes()).hexdigest(),
            'checkpoint': str(args.checkpoint), 'checkpoint_sha256': sha256(args.checkpoint.read_bytes()).hexdigest(),
            'offset_seconds': args.offset, 'duration_seconds': duration,
            'model_config': model.melspec_config,
            'actual_feature_config': feature_config,
            'experimental_feature_override': args.feature_fmax is not None,
            'user_time_priors': anchors,
            'applied_state_windows': getattr(model, 'alignment_state_bounds', []),
            'code_provenance': {
                'runner_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
                'decoder_sha256': sha256((ROOT/'vendor/SOFA/modules/task/forced_alignment.py').read_bytes()).hexdigest(),
            },
            'dependencies': {name: metadata.version(name) for name in ('torch','lightning','librosa','numpy','numba')},
            'warning': 'Forced boundaries depend on supplied phonemes; CTC events are noisy hypotheses. Neither is a confirmed vocal slot or note. No alignment is automatically approved.',
        }
        if proposal is None:
            _, _, logits = model.forward(mel.transpose(1, 2))
            frame = model.melspec_config['hop_length']/(model.melspec_config['sample_rate']*model.melspec_config['scale_factor'])
            limit = int(duration / frame)
            probabilities = torch.softmax(logits[0, :limit].float(), dim=-1)
            indices = probabilities.argmax(-1).cpu().numpy()
            events=[]
            previous=0
            for index, token in enumerate(indices):
                token=int(token)
                if token and token!=previous:
                    events.append({'phone':model.vocab[token], 'time_local':round(index*frame,6),
                                   'time_song':round(args.offset+index*frame,6),
                                   'raw_posterior':float(probabilities[index,token])})
                previous=token
            output['ctc_events']=events
            print('Unconditioned CTC hypothesis:', ' '.join(event['phone'] for event in events), flush=True)
        else:
            result=model._infer_once(mel,duration,phones,word_ids,owners,True,False)
            ph, intervals, words, word_intervals, confidence, ctc, _=result
            output['pronunciation_proposal']=proposal
            output['raw_model_confidence']=float(confidence)
            output['ctc_hypothesis']=ctc.tolist()
            output['phones']=[{'phone':str(phone),'start_local':float(start),'end_local':float(end),
                               'start_song':args.offset+float(start),'end_song':args.offset+float(end)}
                              for phone,(start,end) in zip(ph,intervals,strict=True)]
            group_by_id={group['id']:group for group in proposal['groups']}
            output['groups']=[{'id':str(word),'source':group_by_id.get(str(word)),
                               'start_local':float(start),'end_local':float(end),
                               'start_song':args.offset+float(start),'end_song':args.offset+float(end)}
                              for word,(start,end) in zip(words,word_intervals,strict=True)]
            output['quality_flags']=[f"very_short_phone:{item['phone']}@{item['start_song']:.3f}" for item in output['phones']
                                     if item['end_local']-item['start_local']<0.02]
            print('Forced alignment complete; raw model confidence:',float(confidence),flush=True)
    output['elapsed_seconds']=time.monotonic()-started
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(output,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
    if proposal is not None:
        import textgrid
        grid=textgrid.TextGrid(maxTime=duration)
        for name,items,label in [('source_groups',output['groups'],'id'),('phones',output['phones'],'phone')]:
            tier=textgrid.IntervalTier(name=name,maxTime=duration)
            for item in items:
                if item['end_local']>item['start_local']:
                    tier.add(item['start_local'],item['end_local'],item[label])
            grid.append(tier)
        grid.write(str(args.output.with_suffix('.TextGrid')))
    print(f'Saved {args.output}; elapsed {output["elapsed_seconds"]:.2f}s.',flush=True)


if __name__=='__main__':
    main()
