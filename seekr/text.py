"""Tokenizing, stop words and a small suffix stemmer."""
import re

TOKEN = re.compile(r"[a-z0-9_]+(?:'[a-z]+)?")
STOP = frozenset("a an and are as at be but by for if in into is it no not of on or such that the their then there these they this to was will with".split())


def stem(w):
    if len(w) <= 3:
        return w
    for suf, rep in (("ization", "ize"), ("ational", "ate"), ("fulness", "ful"), ("ements", "ement"), ("ies", "y"), ("sses", "ss"), ("ing", ""), ("edly", ""), ("ed", ""), ("es", ""), ("ly", ""), ("s", "")):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            if suf == "s" and w.endswith("ss"):
                continue
            w = w[: len(w) - len(suf)] + rep
            break
    if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "lsz":
        w = w[:-1]
    return w


def tokenize(text, keep_stop=False):
    """Return [(stem, position)] for every token. Positions count all tokens, so phrases survive stop-word removal."""
    out = []
    for pos, m in enumerate(TOKEN.finditer(text.lower())):
        t = m.group().split("'")[0]
        if not keep_stop and t in STOP:
            continue
        out.append((stem(t), pos))
    return out
