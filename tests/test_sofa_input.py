"""Validate the SOFA input bridge without importing the optional audio backend."""
import importlib.util
from pathlib import Path

import pytest

spec=importlib.util.spec_from_file_location('sofa_bridge',Path(__file__).resolve().parents[1]/'scripts/sofa_align.py')
bridge=importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


def test_boundaries_preserve_all_source_groups():
    groups=[{'id':'a','line_id':'1','phones':['k','a']},
            {'id':'b','line_id':'1','phones':['r','a']},
            {'id':'c','line_id':'2','phones':['k','a']}]
    phones,words,owners=bridge.build_sequence(groups,{'SP':0,'k':1,'a':2,'r':3})
    assert phones==['SP','k','a','SP','r','a','SP','k','a','SP']
    assert words==['a','b','c']
    assert owners==[-1,0,0,-1,1,1,-2,2,2,-1]


@pytest.mark.parametrize('groups',[
    [],
    [{'id':'a','line_id':'1','phones':[]}],
    [{'id':'a','line_id':'1','phones':['SP']}],
    [{'id':'a','line_id':'1','phones':['UNKNOWN']}],
    [{'id':'a','line_id':'1','phones':['a']},{'id':'a','line_id':'1','phones':['a']}],
])
def test_bad_input_is_rejected_instead_of_silently_dropped(groups):
    with pytest.raises(ValueError):
        bridge.build_sequence(groups,{'SP':0,'a':1})


def test_feature_override_preserves_checkpoint_configuration():
    original={'fmin':40,'fmax':32000,'sample_rate':44100,'n_mels':128}
    assert bridge.make_feature_config(original)==original
    changed=bridge.make_feature_config(original,16000)
    assert changed['fmax']==16000 and changed['n_mels']==128
    assert original['fmax']==32000


@pytest.mark.parametrize('value',[float('nan'),float('inf'),40,24000])
def test_invalid_experimental_feature_limits_rejected(value):
    with pytest.raises(ValueError):
        bridge.make_feature_config({'fmin':40,'fmax':32000,'sample_rate':44100},value)


def test_user_time_anchor_maps_to_occurrence_state():
    anchors=[{'source':'user_annotation','group_id':'second','song_time':22.8,'experiment_tolerance_seconds':0.15}]
    bounds=bridge.compile_time_priors(anchors,['first','second'],[-1,0,0,-1,1,1,-1],0.01,21,15)
    assert bounds[0][0]==4
    assert 164<=bounds[0][1]<=165
    assert 195<=bounds[0][2]<=196


@pytest.mark.parametrize('anchor',[
    {'source':'model_prediction','group_id':'a','song_time':22,'experiment_tolerance_seconds':0.1},
    {'source':'user_annotation','group_id':'missing','song_time':22,'experiment_tolerance_seconds':0.1},
    {'source':'user_annotation','group_id':'a','song_time':20,'experiment_tolerance_seconds':0.1},
    {'source':'user_annotation','group_id':'a','song_time':22,'experiment_tolerance_seconds':-1},
])
def test_invalid_or_nonhuman_time_prior_rejected(anchor):
    with pytest.raises(ValueError):
        bridge.compile_time_priors([anchor],['a'],[-1,0,-1],0.01,21,15)


def test_crossed_time_priors_rejected():
    anchors=[{'source':'user_annotation','group_id':'a','song_time':24,'experiment_tolerance_seconds':0.1},
             {'source':'user_annotation','group_id':'b','song_time':22,'experiment_tolerance_seconds':0.1}]
    with pytest.raises(ValueError,match='conflict'):
        bridge.compile_time_priors(anchors,['a','b'],[-1,0,-1,1,-1],0.01,21,15)


def test_summary_does_not_reimport_its_own_generated_output(tmp_path):
    spec=importlib.util.spec_from_file_location('alignment_summary',Path(__file__).resolve().parents[1]/'scripts/summarize_alignment_trials.py')
    summary=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(summary)
    for name in ['forced-ima-once.json','experiment-center.json','experiment-summary.json','anchored-center.json']:
        (tmp_path/name).write_text('{}')
    names=[p.name for p in summary.trial_paths(tmp_path)]
    assert names==['forced-ima-once.json','experiment-center.json','anchored-center.json']
