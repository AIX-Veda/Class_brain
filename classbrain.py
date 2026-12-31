"""Class Brain: ask anything about your class, answered only from your own files.
A small RAG (Retrieval-Augmented Generation) system, built in 4 concepts:

  1. Chunking    -> every slide, page, message becomes one small piece
  2. Embeddings  -> every piece becomes a list of numbers (same meaning = close numbers)
  3. Retrieval   -> your question becomes numbers too; the closest pieces are found
                    (by meaning AND by exact words = "hybrid search")
  4. Generation  -> only those pieces go to the AI, which answers from them, with sources

Commands:
  python classbrain.py build          # steps 1 + 2 + 5 in one go (run again when you add files)
  python classbrain.py ask "question" # ask your Class Brain
  python web/server.py                # the same thing as a web page: http://localhost:8000

Learn it step by step:
  python classbrain.py 1              # read + chunk every file
  python classbrain.py 2              # embeddings: text -> numbers
  python classbrain.py 3 "q"          # plain RAG: vector search, top-3, answer
  python classbrain.py 4 "q"          # keyword search vs vector search vs hybrid
  python classbrain.py 5              # extraction: class chat -> assignment table
"""
import sys, re, os, json, time, datetime as dt
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"): sys.stdout.reconfigure(encoding="utf-8")   # emojis on Windows

HERE = Path(__file__).resolve().parent

# ---------- settings (from .env; your key never gets printed) ----------
def load_env(path=HERE / ".env"):
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
load_env()

GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_EMB = os.environ.get("GEMINI_EMBED_MODEL", "gemini-embedding-001")
GEMINI_LLM = os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite")
TOP_K = 3

MY_NOTES = HERE / "my_notes"
has_own = any(p.is_file() and not p.name.startswith(".") and p.name != "README.txt" for p in MY_NOTES.rglob("*"))
NOTES = Path(os.environ["CB_NOTES"]) if os.environ.get("CB_NOTES") else (MY_NOTES if has_own else HERE / "demo_class")
DEMO = NOTES.name == "demo_class"
STORE = HERE / ("store_demo" if DEMO else "store"); STORE.mkdir(exist_ok=True)
# the demo class data is set on 27 Dec 2026; your own notes use today's date
TODAY = dt.date.fromisoformat(os.environ["CB_TODAY"]) if os.environ.get("CB_TODAY") else (
        dt.date(2026, 12, 27) if DEMO else dt.date.today())
# who gives assignments in your class chat (comma separated, start of the name is enough)
TEACHERS = [t.strip() for t in os.environ.get("CB_TEACHERS", "Prof,Seminar" if DEMO else "").split(",") if t.strip()]


def need_key():
    if not GEMINI_KEY or GEMINI_KEY.startswith("paste"):
        sys.exit("No Gemini key found. Copy .env.example to .env and paste your free key from "
                 "https://aistudio.google.com/apikey  (see README, step 3).")


# ---------- the AI (Google Gemini API, plain HTTP, no extra library) ----------
def gemini(path, body, tries=6):
    import urllib.request, urllib.error
    need_key()
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/{path}",
                                 json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "x-goog-api-key": GEMINI_KEY})
    for n in range(tries):
        try:
            return json.loads(urllib.request.urlopen(req, timeout=120).read())
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 503) and n < tries - 1:      # free tier limit / busy: wait and retry
                wait = 5 * (n + 1); print(f"  [Gemini busy ({e.code}), trying again in {wait} s]"); time.sleep(wait); continue
            msg = e.read().decode(errors="ignore")[:300]
            sys.exit(f"Gemini error {e.code}: {msg}")


# ---------- 1. CHUNKING: read every file, cut it into small pieces ----------
def read_ppt(path):                       # one piece per slide (+ teacher's notes)
    from pptx import Presentation
    for n, s in enumerate(Presentation(path).slides, 1):
        text = "\n".join(sh.text for sh in s.shapes if sh.has_text_frame)
        if s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip():
            text += "\n(teacher's note) " + s.notes_slide.notes_text_frame.text
        if text.strip(): yield {"text": text.strip(), "source": f"{path.name}, slide {n}", "type": "slide"}

def read_pdf(path):                       # one piece per page
    from pypdf import PdfReader
    for n, page in enumerate(PdfReader(path).pages, 1):
        text = (page.extract_text() or "").strip()
        if text: yield {"text": text[:3000], "source": f"{path.name}, page {n}", "type": "page"}

def read_docx(path):                      # one piece per ~5 paragraphs
    from docx import Document
    paras = [p.text.strip() for p in Document(path).paragraphs if p.text.strip()]
    for n in range(0, len(paras), 5):
        yield {"text": "\n".join(paras[n:n + 5]), "source": f"{path.name}, part {n // 5 + 1}", "type": "doc"}

# WhatsApp "Export chat" lines, Android:  01/12/26, 9:02 am - Name: text
#                                 iPhone: [01/12/26, 9:02:11 AM] Name: text
WA = re.compile(r"^\u200e?\[?(\d{1,2})[/.](\d{1,2})[/.](\d{2,4}),? ([\d:]+(?:[\s\u202f]?[apAP]\.?[mM]\.?)?)\]?(?: -)? ([^:]+): (.*)$")
def read_whatsapp(path):                  # one piece per message
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = WA.match(line)
        if not m or ("omitted" in m[6] and len(m[6]) < 25): continue
        y = int(m[3]); y = y + 2000 if y < 100 else y
        try: d = dt.date(y, int(m[2]), int(m[1]))
        except ValueError: continue
        yield {"text": f"{m[5].strip()}: {m[6]}", "source": f"WhatsApp, {d:%d %b} {m[4]}, {m[5].strip()}",
               "type": "message", "date": d.isoformat(), "sender": m[5].strip()}

def read_text(path):                      # one piece per paragraph
    for n, para in enumerate(path.read_text(encoding="utf-8", errors="ignore").split("\n\n"), 1):
        if para.strip(): yield {"text": para.strip()[:3000], "source": f"{path.name}, part {n}", "type": "doc"}

def step1():
    chunks = []
    for p in sorted(NOTES.rglob("*")):
        if not p.is_file() or p.name == "README.txt": continue
        s = p.suffix.lower()
        if s == ".pptx": chunks += read_ppt(p)
        elif s == ".pdf": chunks += read_pdf(p)
        elif s == ".docx": chunks += read_docx(p)
        elif s == ".txt" and "whatsapp" in p.name.lower(): chunks += read_whatsapp(p)
        elif s in (".txt", ".md"): chunks += read_text(p)
    if not chunks: sys.exit(f"No readable files in {NOTES}. Supported: .pptx .pdf .docx .txt .md, WhatsApp export .txt")
    for i, c in enumerate(chunks): c["id"] = i
    json.dump(chunks, open(STORE / "chunks.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    by = {}
    for c in chunks: by[c["type"]] = by.get(c["type"], 0) + 1
    print(f"Concept 1, Chunking: {len(chunks)} pieces from {NOTES.name}/  ->  {by}")
    for c in chunks[:2]: print(f"  [{c['source']}]  {c['text'][:100].replace(chr(10), ' · ')}")


# ---------- 2. EMBEDDINGS: text -> numbers ----------
def embed(texts, kind):
    import numpy as np
    task = "RETRIEVAL_QUERY" if kind == "query" else "RETRIEVAL_DOCUMENT"
    out = []
    for i in range(0, len(texts), 50):
        r = gemini(f"models/{GEMINI_EMB}:batchEmbedContents", {"requests": [
            {"model": f"models/{GEMINI_EMB}", "content": {"parts": [{"text": t}]}, "taskType": task} for t in texts[i:i + 50]]})
        out += [e["values"] for e in r["embeddings"]]
    V = np.array(out, dtype="float32")
    return V / np.linalg.norm(V, axis=1, keepdims=True)

def step2():
    import numpy as np
    chunks = json.load(open(STORE / "chunks.json", encoding="utf-8"))
    V = embed([c["text"] for c in chunks], "passage")
    np.save(STORE / "vectors.npy", V)
    print(f"Concept 2, Embeddings ({GEMINI_EMB}): {V.shape[0]} pieces -> {V.shape[1]} numbers each")
    print("  first piece:", " ".join(f"{x:+.3f}" for x in V[0][:6]), "...")
    a, b, c = embed(["ACID properties are asked every year in the end-sem",
                     "kaunsa question pakka aayega exam mein",
                     "bring your laptops to the lab"], "query")
    print(f"  same meaning, close numbers:  'asked every year' vs 'pakka aayega' = {a @ b:.2f}")
    print(f"                                'bring laptops'    vs 'pakka aayega' = {c @ b:.2f}")


# ---------- 3. RETRIEVAL: find the closest pieces ----------
def load():
    import numpy as np
    if not (STORE / "vectors.npy").exists(): sys.exit("Run  python classbrain.py build  first.")
    return json.load(open(STORE / "chunks.json", encoding="utf-8")), np.load(STORE / "vectors.npy")

def vector_search(q, chunks, V, k=TOP_K, keep=None):        # by meaning
    s = V @ embed([q], "query")[0]
    order = [i for i in s.argsort()[::-1] if keep is None or keep(chunks[i])]
    return [(chunks[i], float(s[i])) for i in order[:k]]

def keyword_search(q, chunks, k=TOP_K, keep=None):          # by exact words (BM25)
    from rank_bm25 import BM25Okapi
    tok = lambda t: re.findall(r"[a-z0-9]+", t.lower())
    bm = BM25Okapi([tok(c["text"]) for c in chunks]); s = bm.get_scores(tok(q))
    order = [i for i in s.argsort()[::-1] if keep is None or keep(chunks[i])]
    return [(chunks[i], float(s[i])) for i in order[:k]]

def hybrid_search(q, chunks, V, k=TOP_K, keep=None, pool=20):   # both, fused (reciprocal rank fusion)
    score = {}
    for hits in (vector_search(q, chunks, V, pool, keep), keyword_search(q, chunks, pool, keep)):
        for rank, (c, _) in enumerate(hits): score[c["id"]] = score.get(c["id"], 0) + 1 / (60 + rank)
    best = sorted(score, key=score.get, reverse=True)[:k]
    return [(chunks[i], score[i]) for i in best]

def show(name, hits):
    print(f"\n{name}")
    for c, s in hits: print(f"  {s:6.3f}  [{c['source']}]  {c['text'].replace(chr(10), ' · ')[:80]}")


# ---------- 4. GENERATION: answer only from the found pieces ----------
def llm(prompt, schema=None):
    cfg = {"temperature": 0}
    if schema: cfg.update(responseMimeType="application/json", responseSchema=gemini_schema(schema))
    r = gemini(f"models/{GEMINI_LLM}:generateContent", {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": cfg})
    try: return r["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (KeyError, IndexError): return "(no answer from the model)"

def gemini_schema(s):                     # JSON schema -> Gemini's schema format
    if "enum" in s: return {"type": "STRING", "enum": s["enum"]}
    if s.get("type") == "object":
        return {"type": "OBJECT", "properties": {k: gemini_schema(v) for k, v in s["properties"].items()},
                "required": s.get("required", [])}
    return {"type": s.get("type", "string").upper()}

def answer(q, hits):
    ctx = "\n".join(f"[{n}] ({c['source']}) {c['text']}" for n, (c, _) in enumerate(hits, 1))
    return llm(f"""You are Class Brain, a study assistant. Today is {TODAY:%A %d %b %Y}.
Answer the student's question using ONLY the numbered notes below. Cite like [1].
If the notes do not contain the answer, say exactly: "This is not in your notes."
Start directly with the answer. Reply in the student's language (Hinglish is fine), in at most 3 sentences.

Notes:
{ctx}

Question: {q}""")

def step3(q):
    chunks, V = load()
    hits = vector_search(q, chunks, V)
    show(f"top-{TOP_K} by meaning for: {q}", hits)
    print("\nANSWER:", answer(q, hits))

def step4(q):
    chunks, V = load()
    show("keyword search (exact words, BM25)", keyword_search(q, chunks))
    show("vector search (meaning)", vector_search(q, chunks, V))
    show("hybrid (both, fused)", hybrid_search(q, chunks, V))


# ---------- 5. EXTRACTION: class chat -> assignment table ----------
TASK = {"type": "object", "properties": {
    "type": {"enum": ["new_task", "deadline_change", "other"]},
    "subject": {"type": "string"}, "task": {"type": "string"}, "due": {"type": "string"}},
    "required": ["type", "subject", "task", "due"]}

def extract(c):                           # one teacher message -> one table row
    return json.loads(llm(f"""Read one message from a college class WhatsApp group (sent {c['date']}).
type = "new_task" if it gives students something to submit, "deadline_change" if it changes the date of an
earlier task, else "other". subject = the course (e.g. DBMS, CN, AI, Seminar). task = what to submit, short.
due = the due date as YYYY-MM-DD (the first such date on or after the message date), or "" if none.

Message: {c['text']}""", schema=TASK))

MON = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
def dates_in(text, sent):                 # every date the message really mentions, e.g. "18 Dec", "2 Jan"
    out = set()
    for day, mon in re.findall(r"\b(\d{1,2})(?:st|nd|rd|th)? (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*", text, re.I):
        try:
            d = dt.date(sent.year, MON[mon[:3].lower()], int(day))
            if d < sent - dt.timedelta(days=60): d = d.replace(year=sent.year + 1)   # "2 Jan" said in December
            out.add(d.isoformat())
        except ValueError: pass
    return out

def check(r, c):                          # never trust the model blindly: a due date must be written in the message
    real = dates_in(c["text"], dt.date.fromisoformat(c["date"]))
    same_day = [d for d in real if r["due"][5:] and d[5:] == r["due"][5:]]
    r["due"] = same_day[0] if same_day else (min(real) if len(real) == 1 and r["type"] != "other" else "")
    if r["type"] == "deadline_change" and not re.search(r"extend|moved|postpone|chang|shift|deadline", c["text"], re.I):
        r["type"] = "new_task"
    if r["type"] == "new_task" and not r["due"]: r["type"] = "other"
    return r

TASK_WORDS = re.compile(r"assignment|submit|submission|deadline|due|lab|practical|project|report|ppt|presentation|journal|exam|test|quiz", re.I)
def step5():
    import numpy as np
    chunks = json.load(open(STORE / "chunks.json", encoding="utf-8"))
    msgs = [c for c in chunks if c["type"] == "message" and
            (c["sender"].startswith(tuple(TEACHERS)) if TEACHERS else TASK_WORDS.search(c["text"]))]
    if not msgs:
        json.dump([], open(STORE / "assignments.json", "w")); print("Extraction: no class-chat messages found, skipped."); return
    tasks = []
    print(f"Extraction: reading {len(msgs)} messages for assignments...")
    for c in msgs:
        r = check(extract(c), c)
        if r["type"] == "new_task":
            tasks.append({**r, "from": c["source"]})
        elif r["type"] == "deadline_change" and r["due"] and tasks:     # attach to the most similar earlier task
            same = [t for t in tasks if t["subject"].lower() == r["subject"].lower()] or tasks
            sims = embed([t["task"] for t in same], "passage") @ embed([c["text"]], "query")[0]
            t = same[int(np.argmax(sims))]; t["due"] = r["due"]; t["changed_by"] = c["source"]
    json.dump(tasks, open(STORE / "assignments.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"{len(tasks)} assignments in the table:")
    for t in sorted(tasks, key=lambda t: t["due"] or "9"):
        print(f"  {t['due'] or '????-??-??'}  {'PENDING' if (t['due'] or '9') >= TODAY.isoformat() else 'past   '}  {t['subject']:<8} {t['task'][:50]}")


# ---------- THE FULL CLASS BRAIN ----------
def date_filter(q):                       # "kal / yesterday / aaj / today" -> only that day's messages
    ql = q.lower()
    if re.search(r"\b(yesterday|kal ka|kal ke|kal ki|last day)\b", ql): d = TODAY - dt.timedelta(days=1)
    elif re.search(r"\b(today|aaj)\b", ql): d = TODAY
    else: return None, None
    return d, (lambda c: c.get("date") == d.isoformat())

def route(q):                             # list/count questions go to the table, not to top-3
    return "table" if re.search(r"how many|kitne|pending|list all|saare|all (my )?assignments", q.lower()) else "search"

def rewrite(q):                           # Hinglish question -> short English search query
    return llm("Rewrite this student's question as a short English search query for class notes. "
               f"Keep subject names, numbers and dates. Reply with the query only.\n\nQuestion: {q}").strip('" ')

def brain(q):
    chunks, V = load()
    if route(q) == "table" and (STORE / "assignments.json").exists():
        tasks = json.load(open(STORE / "assignments.json", encoding="utf-8"))
        todo = sorted([t for t in tasks if (t["due"] or "") >= TODAY.isoformat()], key=lambda t: t["due"])
        return {"route": "table", "total": len(tasks), "pending": todo}
    d, keep = date_filter(q)
    sq = rewrite(q)
    hits = hybrid_search(sq, chunks, V, k=5 if keep else TOP_K, keep=keep)
    return {"route": "search", "query": sq, "filter": str(d) if d else None,
            "hits": [{"source": c["source"], "text": c["text"]} for c, _ in hits], "answer": answer(q, hits)}

def ask(q):
    r = brain(q)
    if r["route"] == "table":
        print(f"route: TABLE  ({r['total']} assignments, {len(r['pending'])} pending on {TODAY:%d %b})")
        for t in r["pending"]: print(f"  due {t['due']}  {t['subject']}: {t['task']}")
        return
    print(f"route: SEARCH  query: {r['query']!r}  filter: {r['filter'] or 'none'}  (hybrid, top-{len(r['hits'])})")
    print("\nfound")
    for h in r["hits"]: print(f"  [{h['source']}]  {h['text'][:90]}")
    print("\nANSWER:", r["answer"])

def build():
    print(f"Notes folder: {NOTES.name}/" + ("  (demo data; put your own files in my_notes/)" if DEMO else ""))
    step1(); step2(); step5()
    print('\nReady. Try:  python classbrain.py ask "Kal kya assignment diya?"   or   python web/server.py')


if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    step, arg = sys.argv[1], " ".join(sys.argv[2:])
    simple = {"build": build, "1": step1, "2": step2, "5": step5}
    if step in simple: simple[step]()
    elif step in ("3", "4", "ask"):
        if not arg: sys.exit(f'Add a question:  python classbrain.py {step} "your question"')
        {"3": step3, "4": step4, "ask": ask}[step](arg)
    else: sys.exit(__doc__)
