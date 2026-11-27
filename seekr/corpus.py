"""Build a searchable corpus from the documentation strings of Python's standard library modules."""
import importlib
import inspect
import sys

SKIP = ("idlelib", "test", "tkinter", "turtledemo", "lib2to3", "this", "antigravity", "__main__", "ensurepip", "distutils")


def category(name):
    top = name.split(".")[0]
    groups = {
        "Text": "string re textwrap difflib unicodedata codecs html shlex gettext locale".split(),
        "Data": "json csv sqlite3 pickle shelve array collections heapq bisect statistics decimal fractions dataclasses enum copy pprint".split(),
        "Network": "http urllib socket ssl smtplib email imaplib ftplib xmlrpc ipaddress asyncio selectors socketserver".split(),
        "Files": "os pathlib shutil tempfile glob fnmatch zipfile tarfile gzip bz2 lzma io fileinput".split(),
        "System": "sys subprocess multiprocessing threading signal logging platform sched queue concurrent time datetime calendar".split(),
        "Tools": "argparse unittest doctest pdb cProfile timeit trace dis inspect ast typing functools itertools operator contextlib".split(),
    }
    for g, mods in groups.items():
        if top in mods:
            return g
    return "Other"


def build(index, limit=None):
    n = 0
    for name in sorted(sys.stdlib_module_names):
        if name.startswith("_") or any(name == s or name.startswith(s + ".") for s in SKIP):
            continue
        try:
            mod = importlib.import_module(name)
        except Exception:
            continue
        doc = inspect.getdoc(mod)
        if not doc or len(doc) < 80:
            continue
        funcs = [f"{k}: {(inspect.getdoc(v) or '').splitlines()[0]}" for k, v in vars(mod).items()
                 if not k.startswith("_") and inspect.isfunction(v) and getattr(v, "__module__", None) == name and inspect.getdoc(v)][:25]
        body = doc + "\n" + "\n".join(funcs)
        index.add(name, f"{name} module", body, category=category(name), size="long" if len(body) > 4000 else "short")
        n += 1
        if limit and n >= limit:
            break
    return n
