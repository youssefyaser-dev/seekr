"""Inverted index with BM25 ranking, phrase and boolean queries, field boosts, facets and snippets."""
import json
import math
import re
from collections import defaultdict

from .text import TOKEN, stem, tokenize

K1, B = 1.4, 0.75
FIELDS = {"title": 3.0, "body": 1.0}


class QueryError(ValueError):
    pass


class Index:
    def __init__(self):
        self.docs = {}                                   # id -> {"title","body","meta"}
        self.postings = {f: defaultdict(dict) for f in FIELDS}  # field -> term -> {doc: [positions]}
        self.lengths = {f: {} for f in FIELDS}
        self.facet_values = defaultdict(lambda: defaultdict(set))  # facet -> value -> doc ids

    # ---- writing -------------------------------------------------------
    def add(self, doc_id, title, body, **meta):
        if doc_id in self.docs:
            self.remove(doc_id)
        self.docs[doc_id] = {"title": title, "body": body, "meta": meta}
        for f in FIELDS:
            toks = tokenize(self.docs[doc_id][f])
            self.lengths[f][doc_id] = len(toks)
            for term, pos in toks:
                self.postings[f][term].setdefault(doc_id, []).append(pos)
        for k, v in meta.items():
            self.facet_values[k][str(v)].add(doc_id)

    def remove(self, doc_id):
        doc = self.docs.pop(doc_id, None)
        if doc is None:
            return False
        for f in FIELDS:
            self.lengths[f].pop(doc_id, None)
            for term in [t for t, d in self.postings[f].items() if doc_id in d]:
                del self.postings[f][term][doc_id]
                if not self.postings[f][term]:
                    del self.postings[f][term]
        for k, v in doc["meta"].items():
            s = self.facet_values[k][str(v)]
            s.discard(doc_id)
            if not s:
                del self.facet_values[k][str(v)]
        return True

    # ---- scoring -------------------------------------------------------
    def _idf(self, df):
        n = len(self.docs)
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def _bm25(self, term, doc_id):
        score = 0.0
        for f, boost in FIELDS.items():
            plist = self.postings[f].get(term)
            if not plist or doc_id not in plist:
                continue
            tf = len(plist[doc_id])
            avg = (sum(self.lengths[f].values()) / len(self.lengths[f])) or 1
            norm = tf * (K1 + 1) / (tf + K1 * (1 - B + B * self.lengths[f][doc_id] / avg))
            score += boost * self._idf(len(plist)) * norm
        return score

    def _docs_with(self, term):
        out = set()
        for f in FIELDS:
            out |= set(self.postings[f].get(term, ()))
        return out

    def _phrase_docs(self, terms):
        """Docs where `terms` occur consecutively (in either field). Gaps left by stop words do not break a phrase."""
        found = set()
        for f in FIELDS:
            lists = [self.postings[f].get(t, {}) for t in terms]
            if not all(lists):
                continue
            for d in set.intersection(*(set(l) for l in lists)):
                starts = set(lists[0][d])
                for i, l in enumerate(lists[1:], 1):
                    starts = {s for s in starts if any(0 < p - s <= i + 2 and p - s >= i for p in l[d])}
                if starts:
                    found.add(d)
        return found

    # ---- query parsing -------------------------------------------------
    @staticmethod
    def parse(q):
        """Terms may be prefixed with + (required) or - (excluded); "quoted phrases" are supported; field filters look like lang:en."""
        must, must_not, should, phrases, filters = [], [], [], [], {}
        for m in re.finditer(r'([+-]?)(?:"([^"]+)"|(\w+):(\S+)|(\S+))', q):
            sign, phrase, fk, fv, word = m.groups()
            if fk:
                filters.setdefault(fk, set()).add(fv.lower())
                continue
            if phrase:
                terms = [t for t, _ in tokenize(phrase)]
                if len(terms) == 1:
                    (must if sign != "-" else must_not).append(terms[0])
                elif terms:
                    phrases.append((sign, terms))
                continue
            terms = [t for t, _ in tokenize(word)]
            for t in terms:
                (must if sign == "+" else must_not if sign == "-" else should).append(t)
        return must, must_not, should, phrases, filters

    def search(self, q, limit=10, offset=0, facets=()):
        if len(q) > 300:
            raise QueryError("query too long")
        must, must_not, should, phrases, filters = self.parse(q)
        if not (must or should or phrases):
            return {"total": 0, "hits": [], "facets": {}, "terms": []}
        candidates = None
        for t in must:
            s = self._docs_with(t)
            candidates = s if candidates is None else candidates & s
        for sign, terms in phrases:
            s = self._phrase_docs(terms)
            if sign == "-":
                must_not.append(("phrase", s))
                continue
            candidates = s if candidates is None else candidates & s
        if candidates is None:
            candidates = set()
            for t in should:
                candidates |= self._docs_with(t)
        banned = set()
        for t in must_not:
            banned |= t[1] if isinstance(t, tuple) else self._docs_with(t)
        candidates -= banned
        for k, vals in filters.items():
            ok = set()
            for v, ids in self.facet_values.get(k, {}).items():
                if v.lower() in vals:
                    ok |= ids
            candidates &= ok
        terms = list(dict.fromkeys(must + should + [t for _, ts in phrases for t in ts]))
        scored = sorted(((sum(self._bm25(t, d) for t in terms), d) for d in candidates), key=lambda x: (-x[0], x[1]))
        counts = {}
        for fk in facets:
            c = defaultdict(int)
            for v, ids in self.facet_values.get(fk, {}).items():
                n = len(ids & candidates)
                if n:
                    c[v] = n
            counts[fk] = dict(sorted(c.items(), key=lambda x: (-x[1], x[0])))
        hits = [{"id": d, "score": round(s, 4), "title": self.docs[d]["title"], "meta": self.docs[d]["meta"],
                 "snippet": self.snippet(d, terms)} for s, d in scored[offset: offset + limit]]
        return {"total": len(scored), "hits": hits, "facets": counts, "terms": terms}

    def snippet(self, doc_id, terms, width=200):
        """The window of the body with the most distinct query terms, matched words wrapped in <mark>."""
        body = self.docs[doc_id]["body"]
        wanted = set(terms)
        spots = [(m.start(), stem(m.group().split("'")[0])) for m in TOKEN.finditer(body.lower())]
        spots = [(p, t) for p, t in spots if t in wanted]
        start = 0
        if spots:
            best = (-1, 0)
            for i, (p, _) in enumerate(spots):
                distinct = len({t for q, t in spots[i:] if q < p + width})
                if distinct > best[0]:
                    best = (distinct, p)
            start = max(0, best[1] - 40)
        piece = " ".join(body[start: start + width * 2].split())[:width]
        if start:
            piece = piece[piece.find(" ") + 1:] if " " in piece[:20] else piece
        out, last = [], 0
        for m in TOKEN.finditer(piece.lower()):
            if stem(m.group().split("'")[0]) in wanted:
                out.append(_esc(piece[last: m.start()]) + "<mark>" + _esc(piece[m.start(): m.end()]) + "</mark>")
                last = m.end()
        out.append(_esc(piece[last:]))
        return ("..." if start else "") + "".join(out).strip() + ("..." if start + width < len(body) else "")

    def suggest(self, prefix, limit=6):
        p = prefix.lower()
        if not p:
            return []
        c = defaultdict(int)
        for f in FIELDS:
            for term, docs in self.postings[f].items():
                if term.startswith(p):
                    c[term] += len(docs)
        return [t for t, _ in sorted(c.items(), key=lambda x: (-x[1], x[0]))[:limit]]

    # ---- persistence ---------------------------------------------------
    def save(self, path):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"docs": self.docs}, fh)

    @classmethod
    def load(cls, path):
        idx = cls()
        with open(path, encoding="utf-8") as fh:
            for d, v in json.load(fh)["docs"].items():
                idx.add(d, v["title"], v["body"], **v["meta"])
        return idx

    def stats(self):
        return {"documents": len(self.docs), "terms": len({t for f in FIELDS for t in self.postings[f]}), "facets": {k: len(v) for k, v in self.facet_values.items()}}


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
