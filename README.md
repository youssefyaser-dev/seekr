# Seekr

A small full-text search engine written in pure Python, with a web interface. No dependencies.

![Results](docs/screenshots/results.png)

## Features
- Inverted index with BM25 ranking and a title boost
- Light stemming and tokenizer
- Phrase queries (`"regular expression"`), required (`+word`) and excluded (`-word`) terms
- Field filters (`category:Network`) and facet counts
- Highlighted, HTML-escaped snippets
- Prefix suggestions, pagination, JSON save and load
- HTTP API and a responsive single-page UI with light and dark themes

The bundled corpus is built from the documentation strings of Python's standard library modules.

## Run
```
python -m seekr serve --port 8400
python -m seekr serve --dir ./my-notes     # index your own .txt and .md files
python -m seekr query "socket category:Network"
```

## API
| Route | Purpose |
|---|---|
| `GET /api/search?q=&limit=&offset=` | ranked hits with facets |
| `GET /api/suggest?q=` | term suggestions |
| `GET /api/stats` | document and term counts |
| `GET /api/doc/<id>` | one document |

## Tests
```
pip install pytest
python -m pytest -q
```

## Screenshots
![Home](docs/screenshots/home.png)
![Dark](docs/screenshots/results-dark.png)
