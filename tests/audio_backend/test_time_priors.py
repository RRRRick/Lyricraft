"""CPU-only decoder integration tests; run with .sofa-venv/bin/python -m pytest."""
import os
from pathlib import Path
import sys
from types import SimpleNamespace

os.environ.setdefault('MPLCONFIGDIR',str(Path('.cache/matplotlib').resolve()))
os.environ.setdefault('NUMBA_CACHE_DIR',str(Path('.cache/numba').resolve()))
os.environ['CUDA_VISIBLE_DEVICES']=''
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'vendor/SOFA'))

import pytest

np=pytest.importorskip('numpy')
pytest.importorskip('lightning')
from modules.task.forced_alignment import LitForcedAlignmentTask


def decode(priors=None, ids=None):
    fake=SimpleNamespace(inference_mode='force')
    if priors is not None:fake.alignment_state_bounds=priors
    ids=np.array([0,1,0,2,0] if ids is None else ids)
    probabilities=np.array([[.01,.98,.01]]*5+[[.01,.01,.98]]*3,dtype=np.float32)
    logs=np.log(probabilities)
    original=logs.copy()
    result=LitForcedAlignmentTask._decode(fake,ids,logs,np.full(8,.5,dtype=np.float32))
    np.testing.assert_array_equal(logs,original)
    return result


def test_no_priors_preserves_original_path():
    for expected,actual in zip(decode(),decode([])):
        np.testing.assert_array_equal(actual,expected)


def test_user_time_prior_constrains_occurrence_not_all_equal_labels():
    states,starts,_=decode([(3,2,3)])
    assert 2<=starts[list(states).index(3)]<=3
    baseline_states,baseline_starts,_=decode()
    assert baseline_starts[list(baseline_states).index(3)]>=4


def test_repeated_vowel_occurrences_remain_independent():
    states,starts,_=decode([(3,2,3)],ids=[0,1,0,1,0])
    assert starts[list(states).index(1)]<2
    assert 2<=starts[list(states).index(3)]<=3
