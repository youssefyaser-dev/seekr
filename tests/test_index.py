import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from seekr.cli import load_dir, main
from seekr.index import Index, QueryError
from seekr.server import make_handler
from seekr.text import stem, tokenize


@pytest.fixture
def idx():
    i = Index()
    i.add("a", "Python parsing", "Parse JSON and CSV files with the standard library.", category="Data")
    i.add("b", "Regular expressions", "Match text with a regular expression. Parsing is possible too.", category="Text")
    i.add("c", "Sockets", "Low level networking interface. Not for parsing.", category="Network")
    i.add("d", "Deprecated parsing helpers", "Old parsing helpers, deprecated since 3.2.", category="Text")
    return i


def ids(r):
    return [h["id"] for h in r["hits"]]


def test_tokenize_and_stem():
    assert stem("parsing") == stem("parse") or stem("parsing") == "pars"
    assert [t for t, _ in tokenize("The Quick, brown fox!")] == ["quick", "brown", "fox"]
    assert tokenize("") == []


def test_ranking_prefers_title_match(idx):
    r = idx.search("parsing")
    assert r["total"] == 4 and ids(r)[0] in ("a", "d")


def test_required_and_excluded_terms(idx):
    assert set(ids(idx.search("+parsing -deprecated"))) == {"a", "b", "c"}
    assert set(ids(idx.search("parsing -text"))) == {"a", "c", "d"} or "b" not in ids(idx.search("parsing -text"))


def test_phrase_requires_adjacent_words(idx):
    assert ids(idx.search('"regular expression"')) == ["b"]
    assert idx.search('"expression regular"')["total"] == 0


def test_excluded_phrase(idx):
    r = idx.search('parsing -"regular expression"')
    assert "b" not in ids(r)


def test_field_filter_and_facets(idx):
    r = idx.search("parsing category:Text", facets=("category",))
    assert set(ids(r)) == {"b", "d"}
    full = idx.search("parsing", facets=("category",))
    assert full["facets"]["category"] == {"Text": 2, "Data": 1, "Network": 1}


def test_pagination(idx):
    assert len(idx.search("parsing", limit=2)["hits"]) == 2
    assert len(idx.search("parsing", limit=2, offset=3)["hits"]) == 1


def test_snippet_highlights_and_escapes():
    i = Index()
    i.add("x", "T", "alpha <b>beta</b> gamma delta " * 10)
    s = i.search("beta")["hits"][0]["snippet"]
    assert "<mark>" in s and "<b>" not in s


def test_remove_and_replace(idx):
    idx.remove("a")
    assert "a" not in ids(idx.search("parsing"))
    idx.add("b", "Regular expressions", "completely different words")
    assert idx.search("parsing", facets=("category",))["facets"]["category"].get("Text") == 1


def test_suggest(idx):
    assert "parsing" in idx.suggest("pars") or "pars" in idx.suggest("pars")
    assert idx.suggest("") == []


def test_empty_and_long_queries(idx):
    assert idx.search("   ")["total"] == 0
    with pytest.raises(QueryError):
        idx.search("x" * 400)


def test_save_and_load_roundtrip(idx, tmp_path):
    p = tmp_path / "i.json"
    idx.save(str(p))
    again = Index.load(str(p))
    assert ids(again.search("parsing")) == ids(idx.search("parsing"))


def test_load_dir_and_cli(tmp_path, capsys):
    (tmp_path / "one.md").write_text("# Alpha notes\nThe quick brown fox jumps.")
    (tmp_path / "two.txt").write_text("Second file about foxes and dogs.")
    (tmp_path / "skip.bin").write_text("ignored fox")
    i = Index()
    assert load_dir(i, str(tmp_path)) == 2
    assert main(["query", "fox", "--dir", str(tmp_path)]) == 0
    assert "2 result(s) in 2 documents" in capsys.readouterr().out
    assert main(["query", "x", "--dir", str(tmp_path / "missing")]) == 2


@pytest.fixture
def server(idx):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(idx))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def get(url):
    try:
        r = urllib.request.urlopen(url)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_http_api(server):
    st, body = get(server + "/api/search?q=parsing&limit=2")
    d = json.loads(body)
    assert st == 200 and d["total"] == 4 and len(d["hits"]) == 2 and "category" in d["facets"]
    assert get(server + "/api/search?q=a&limit=x")[0] == 400
    assert get(server + "/api/search?q=" + "x" * 400)[0] == 400
    assert json.loads(get(server + "/api/suggest?q=par")[1])["suggestions"]
    assert json.loads(get(server + "/api/stats")[1])["documents"] == 4
    assert get(server + "/api/doc/a")[0] == 200 and get(server + "/api/doc/zzz")[0] == 404


def test_static_files_and_path_traversal(server):
    assert get(server + "/")[0] == 200
    assert b"Seekr" in get(server + "/")[1]
    assert get(server + "/../server.py")[0] == 404
    assert get(server + "/%2e%2e/server.py")[0] == 404
