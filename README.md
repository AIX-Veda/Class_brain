# 🧠 Class Brain

**Ask anything about your class. Get answers only from your own notes, with proof.**

"CN lab ka assignment 7 kya tha?" → *"TCP and UDP sockets, submission on 18 Dec"* · source: WhatsApp, 10 Dec

Class Brain reads your PPTs, PDFs, notes and class WhatsApp group, then answers your questions from them. If something isn't in your notes, it says **"This is not in your notes."** It doesn't make things up.

Made for the Instagram reel by [@aixveda](https://instagram.com/aixveda) 🎬

---

## How it works: 4 concepts = RAG

| # | Concept | What it does |
|---|---|---|
| 1 | **Chunking** | Every slide, PDF page and chat message becomes one small piece |
| 2 | **Embeddings** | Every piece becomes a list of numbers. Same meaning → close numbers |
| 3 | **Retrieval** | Your question becomes numbers too. The 3 closest pieces are found, by meaning **and** by exact words (hybrid search) |
| 4 | **Generation** | Only those 3 pieces go to the AI. It writes the answer from them and shows the source |

Put all 4 together and you get **RAG: Retrieval-Augmented Generation.** First find, then write.

Bonus: it also turns your class chat into an **assignment table**, so "kitne assignments pending hain?" gets a real list.

---

## Option A: Run it yourself (about 10 minutes)

**1. Install Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). On Windows, tick **"Add Python to PATH"** during install.

**2. Download this project:** click the green **Code** button above → **Download ZIP** → unzip it. Open a terminal in that folder.
*(Windows: open the folder, click the address bar, type `cmd`, press Enter.)*

```bash
pip install -r requirements.txt
```

**3. Get a free Gemini API key** at [aistudio.google.com/apikey](https://aistudio.google.com/apikey).
Copy `.env.example` to a new file named `.env`, and paste your key after `GEMINI_API_KEY=`.
⚠️ Never share your `.env` file or post your key anywhere.

**4. Try it on the demo class first.** The demo is made-up data for a 3rd-year AI&DS class, set on 27 Dec 2026.

```bash
python classbrain.py build
python classbrain.py ask "CN lab ka assignment 7 kya tha?"
python classbrain.py ask "Fees kab bharni hai?"
python web/server.py
```

The last command starts the web app. Open **http://localhost:8000** in your browser.

**5. Now use YOUR class.** Put your files in the `my_notes/` folder:
- PPTs (`.pptx`), PDFs, Word files (`.docx`), notes (`.txt`, `.md`)
- Your class WhatsApp group: open the group → ⋮ → More → **Export chat** → **Without media** → save the `.txt` file in `my_notes/`

Then run `python classbrain.py build` again. Done. It now answers from your class.

> Tip: put your teachers' names in `.env` as `CB_TEACHERS=Prof,Sir,Ma'am` so the assignment table only reads teachers' messages.

### Learn it step by step

```bash
python classbrain.py 1                  # Concept 1: chunking
python classbrain.py 2                  # Concept 2: embeddings (see the numbers)
python classbrain.py 3 "ACID kya hai?"  # Concepts 3 + 4: plain RAG
python classbrain.py 4 "assignment 7"   # keyword vs meaning vs hybrid search, side by side
python classbrain.py 5                  # chat → assignment table
```

---

## Option B: No coding? Let AI build it with you

Copy this prompt into Claude, ChatGPT or Gemini:

```
Build me a "Class Brain": a small RAG app for my college notes, in Python, step by step for Windows.
1. Read every file in a folder "notes/" (PDF, PPTX, TXT, WhatsApp chat export).
2. Chunking: split into small pieces (one slide / one message / ~300 words), keep source + date.
3. Embeddings: turn each piece into numbers with the Gemini embedding API. Key comes from a .env file; never print it.
4. Save them locally.
5. Retrieval: for each question, find the 3 closest pieces by meaning (cosine similarity) AND by exact words (hybrid).
6. Generation: send only those 3 pieces to Gemini. Answer only from them, show source + date. If the answer isn't there, say "This is not in your notes."
7. A simple web page with a question box.
Explain each concept in one line as you build it.
```

---

## Good to know

- **Privacy:** your files stay on your computer, but the text pieces and your questions are sent to Google's Gemini API to make the embeddings and answers. Read Google's terms for the free tier, and don't add anything you wouldn't want to share.
- **Cost:** it runs on Gemini's free tier. If you hit a limit, the app waits and tries again.
- **It can still be wrong.** In our test it got most answers right, but not all. Always check the source it shows.
- Change the model in `.env` with `GEMINI_MODEL=...` if Google renames it.

## Files

```
classbrain.py      the whole system (chunking, embeddings, hybrid search, answers, assignment table)
web/               the web app (python web/server.py)
demo_class/        made-up demo class: 2 PPTs, syllabus, timetable, class WhatsApp group
my_notes/          put your own files here
.env.example       copy to .env and add your key
```

---

Made with 🧡 by **AIxVeda**: AI concepts, explained in the easiest way possible.
Instagram [@aixveda](https://instagram.com/aixveda) · YouTube [@aix_veda](https://youtube.com/@aix_veda)

MIT License: use it, change it, share it.
