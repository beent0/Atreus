"""An in-memory stand-in for the parts of CouchDB the app uses, revisions included."""
from urllib.parse import unquote

import requests

BASE = "http://couch/atreus"


class Response:
    def __init__(self, status_code, body):
        self.status_code, self._body, self.text = status_code, body, str(body)

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(response=self)


class FakeCouch:
    RequestException = requests.RequestException

    def __init__(self):
        self.docs = {}

    def _id(self, url):
        return unquote(url.removeprefix(BASE + "/"))

    def get(self, url, **kwargs):
        if url == BASE + "/_all_docs":
            return Response(200, {"rows": [{"doc": dict(d)} for d in self.docs.values()]})
        doc = self.docs.get(self._id(url))
        return Response(200, dict(doc)) if doc else Response(404, {})

    def put(self, url, json, **kwargs):
        assert "/" not in url.removeprefix(BASE + "/"), f"unescaped document id: {url}"
        doc_id = self._id(url)
        current = self.docs.get(doc_id)
        if json.get("_rev") != (current or {}).get("_rev"):
            return Response(409, {"error": "conflict"})
        if json.get("_deleted"):
            self.docs.pop(doc_id, None)
        else:
            rev = int(current["_rev"]) + 1 if current else 1
            self.docs[doc_id] = {**json, "_id": doc_id, "_rev": str(rev)}
        return Response(201, {"ok": True})

    def post(self, url, json, **kwargs):
        assert url == BASE + "/_find", url
        found = [dict(d) for d in self.docs.values()
                 if all(matches(d, key, wanted) for key, wanted in json["selector"].items())]
        return Response(200, {"docs": found[:json.get("limit", 25)]})


def matches(doc, key, wanted):
    if isinstance(wanted, dict):  # as in Mango, $ne does not match a missing field
        return key in doc and doc[key] != wanted["$ne"]
    return key in doc and doc[key] == wanted
