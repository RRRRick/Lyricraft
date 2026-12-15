"""Real dependency smoke tests; skipped, never substituted, when packages are absent."""
import pytest

from sonicide_lyrics_fitting.phonetics import extract_phonetic_features


def test_real_cmudict_backend():
    pytest.importorskip("cmudict")
    result = extract_phonetic_features("never")
    assert result.complete
    assert result.count_options == [2]
    assert all(v.source == "dictionary" for v in result.tokens[0].variants)
    assert any(s.stress == 1 for v in result.tokens[0].variants for s in v.syllables)


def test_real_pypinyin_phrase_backend():
    pytest.importorskip("pypinyin")
    result = extract_phonetic_features("重庆")
    assert result.complete and result.count_options == [2]
    assert result.tokens[0].variants[0].syllables[0].pinyin == "chong2"
    assert result.tokens[1].variants[0].syllables[0].pinyin == "qing4"
    assert all(v.source == "dictionary" for token in result.tokens for v in token.variants)
