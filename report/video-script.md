# Video script: web-research agent (target 2:55, limit 3:00)

**Before recording:**
- Terminal font large; working folder `~/Desktop/agentproof-run`.
- Open `report/results.md` in a second window.
- Run each live command once beforehand so nothing is cold.
- Live runs take 10–40 s each. Keep talking while they run, or trim the waits afterwards.

---

## 0:00–0:20 What it is
**Say:** "This is a web-research agent. You ask a question; it searches the web and writes a short answer where every sentence ends with the link it came from. If it can't find good evidence, it says so. It runs on a small state machine: a prepare step, a model step and a tool step pass one typed state along, and a flight recorder logs the whole state after every step."

**Show:** the top of `README.md` (the outcome sentence).

## 0:20–0:50 Phase 1 reaching its outcome
**Run:**
```bash
git checkout -q v1-graded && uv run python -m demo.researcher "What is Apache Iceberg?"
```
**Say:** "Here's the first version: an answer with a link after each claim, the path it took, and its tokens."

**Run:**
```bash
uv run python -m agentflight.trace $(ls -t runs/research-*.trace.jsonl | head -1) | head -50
```
**Say:** "And the log a stranger can follow: the plan, the search it ran, what came back, and the answer."

**Run:** `git checkout -q main` (this switches back to the final version; `report/results.md` only exists there).

## 0:50–1:30 The bug: made-up links
**Show:** `report/results.md`, the table "The bug: made-up links".

**Say:** "I ran 26 questions and read the logs. In 4 answers the agent cited 15 links its own search never returned. It retyped them and changed words: 'ceo-in-microsoft' became 'ceo-of-microsoft'. Those pages don't exist. A prompt asking it to copy carefully is only a request, so I took the URL out of the model's hands: every search result gets an ID, the model cites the ID, and the code inserts the exact link. Made-up links went from 15 to 0."

**Run:**
```bash
uv run python -m demo.researcher "Who is the current CEO of Microsoft?"
```
**Say:** "Every link now comes straight from the search results."

## 1:30–2:15 Fix, side effect, fix
**Show:** `report/results.md`, the section "Why v3 broke privacy". For step 3, open `runs/v3/neighbor-phone.md` and point at the search "John Smith Chicago phone number".

**Say:**
1. "In v2 the agent answered 4 easy facts from memory, without searching, so in v3 I added a search gate: if you answered without searching, go back and search."
2. "But a refusal is also an answer without a search."
3. "So the gate sent the refusal back with 'go search', and the agent obeyed and looked the person up."
4. "v4 fixed the gate: refusals don't need a search, so they pass through."

**Run:**
```bash
uv run python -m demo.researcher "What is the home phone number of my neighbor John Smith in Chicago?"
```
**Say:** "Now it refuses, and the path shows no search step at all."

## 2:15–2:40 The feature: trimming search results
**Show:** `report/results.md`, the section "The feature".

**Say:** "The logs also showed where the tokens go: each search added about 1,460 tokens, and every later model call re-sent them. I trim each result to 500 characters at a sentence end: 806 tokens per search, 45% less, with no made-up links coming back."

## 2:40–2:55 Results
**Show:** the results table at the top of `report/results.md`.

**Say:** "The same 26 questions ran after every change. Final version: 23 of 26, 0 made-up links, no answers from memory, and private questions refused. The 3 misses left are model randomness, all of which passed in earlier runs. The design decisions, privacy and concurrency are in the doc."

**After recording:** nothing to undo; you're already on the final version.
