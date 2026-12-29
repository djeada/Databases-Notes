"""Talk to OpenSearch: ask() sends one request, search() returns score, number and title.

The address comes from OPENSEARCH_URL. The answers to errors are JSON too, so they are
returned like all others.
"""

import json
import os
import urllib.error
import urllib.request


def ask(method, path, body=None):
    if isinstance(body, list):  # _bulk wants one JSON document per line
        body = "".join(json.dumps(line) + "\n" for line in body)
    elif body is not None:
        body = json.dumps(body)
    request = urllib.request.Request(
        os.environ.get("OPENSEARCH_URL", "http://localhost:9200") + path,
        body and body.encode(),
        {"Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(request) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        return json.load(error)


def search(index, words, kind="match", field="title", options="", **more):
    """Print the hits for a query, best first."""
    condition = {"query": words, **more} if kind == "match" else words
    answer = ask("GET", f"/{index}/_search?{options}", {"query": {kind: {field: condition}}})
    for hit in answer["hits"]["hits"]:
        print(f"{hit['_score']:.4f}  {hit['_id']:>4}  {hit['_source']['title']}")
    if not answer["hits"]["hits"]:
        print("nothing found")
