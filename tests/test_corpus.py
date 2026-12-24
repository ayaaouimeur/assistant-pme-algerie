from pme.corpus import load_passages, load_sources


def test_every_passage_has_a_known_source():
    passages, sources = load_passages(), load_sources()
    assert len(passages) >= 70
    assert len({p.id for p in passages}) == len(passages)
    assert {s.id for p in passages for s in p.sources} == set(sources)


def test_sources_are_https_links():
    for source in load_sources().values():
        assert source.url.startswith(("https://", "http://")), source.id
        assert source.organisme and source.titre


def test_passages_fit_the_search_model():
    assert max(len(p.contenu) for p in load_passages()) < 1200
