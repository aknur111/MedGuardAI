"""A stand-in for Ollama's /api/chat for the end-to-end test (MED-38).

The real extraction runs a local model (MED-28, MED-34), which is too large for CI. This
server answers the extraction prompt in the same JSON schema, finding a few known words
in the note, so the doctor's flow can be tested in the browser. It is never used outside
tests. Other model calls (embeddings for explanations) get 404, and the backend falls
back to the rule text, as it does when the model is down.

Run: python3 e2e/fake_ollama.py  (listens on 127.0.0.1:11434, the default OLLAMA_URL)
"""

import json
import re
from http.server import BaseHTTPRequestHandler, HTTPServer

MEDICINES = ["ибупрофен", "парацетамол", "амоксициллин", "азитромицин", "омепразол", "метформин"]
CONDITIONS = ["острый тонзиллит", "орви", "гастрит", "острый бронхит"]
OBSERVATIONS = ["зев гиперемирован", "налёты на миндалинах", "хрипы"]


def entity(kind, text, dose=None, negated=False):
    return {"kind": kind, "text": text, "dose": dose, "frequency": None, "negated": negated}


def extract(note: str) -> dict:
    low = note.lower()
    found = []
    allergy = re.search(r"аллерги[яи] на (\w+)", low)
    allergen = allergy.group(1) if allergy else None
    for name in MEDICINES:
        at = low.find(name)
        if at < 0 or (allergen and allergen.startswith(name)):
            continue
        dose = re.match(r"\s*(\d+\s*мг)", low[at + len(name) :])
        found.append(entity("medication", note[at : at + len(name)], dose.group(1) if dose else None))
    if allergen:
        start = allergy.start(1)
        found.append(entity("allergy", note[start : start + len(allergen)]))
    if "аллергии отрицает" in low:
        found.append(entity("allergy", "аллергии", negated=True))
    for name in CONDITIONS:
        at = low.find(name)
        if at >= 0:
            found.append(entity("condition", note[at : at + len(name)]))
    for phrase in OBSERVATIONS:
        at = low.find(phrase)
        if at >= 0:
            found.append(entity("observation", note[at : at + len(phrase)]))
    return {"entities": found}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802 (the method name is fixed by http.server)
        if self.path != "/api/chat":
            self.send_error(404)
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        note = body["messages"][-1]["content"]
        content = json.dumps(extract(note), ensure_ascii=False)
        data = json.dumps({"message": {"role": "assistant", "content": content}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 11434), Handler).serve_forever()
