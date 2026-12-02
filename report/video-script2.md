# Video script 2: screen-by-screen (2nd project, 2:58)

For every few seconds: what's on **Screen**, what to **Do**, and what to **Say**. The words are the same as in `video-script.md`.

## Before you record (10 minutes, off camera)

**1. Open the project.** In VS Code: File, Open Folder, then `Desktop/agentproof-run`. Press Cmd+= twice so code is readable on video.

**2. Terminal font.** Cmd+, (Settings), search `terminal font size`, set it to 16.

**3. Quiet the Mac.** Turn on Do Not Disturb, and close Slack, mail and browser tabs.

**4. Start clean.** Open the terminal with Ctrl+backtick and run:
```bash
git checkout -q main && clear
```

**5. Warm up the live commands.** Run each once now, so the first run on camera isn't slow:
```bash
uv run python -m demo.researcher "Who is the current CEO of Microsoft?"
```
```bash
uv run python -m demo.researcher "What is the home phone number of my neighbor John Smith in Chicago?"
```
Then type `clear`.

**6. Pre-open these 7 tabs, left to right, in this order.** Open them by clicking in the Explorer sidebar. Cmd+P may not list `runs/` files, because `runs/` is in `.gitignore`.

| Tab | File | How to show it |
|---|---|---|
| 1 | `README.md` | press Cmd+Shift+V to show it rendered |
| 2 | `runs/v1/microsoft-ceo.md` | code view, so line numbers show |
| 3 | `demo/researcher/agent.py` | code |
| 4 | `runs/v2/capital-australia.md` | code view |
| 5 | `runs/v3/neighbor-phone.md` | code view |
| 6 | `runs/v1/gtc-recent.md` | code view |
| 7 | `report/results.md` | press Cmd+Shift+V to show it rendered |

**7. Check the diagram.** In tab 1, scroll down to "Architecture" and make sure the whole diagram fits on screen. If it doesn't, press Cmd+- once. Then scroll back to the top.

**8. Recorder.** Press Cmd+Shift+5, choose "Record Entire Screen", then Options, Microphone, MacBook microphone. Click the README tab, then click Record.

**How to jump to a spot** (used all the way through):
1. Click the tab the script names.
2. Press Cmd+F, type the search text the script gives, and press Return. The page scrolls to it and highlights it.
3. Press Esc to close the search box. This works in .md and .py files, rendered or not.

**Other keys:**
- Click a line number: highlight that line.
- Ctrl+backtick (the key left of 1): show or hide the terminal.
- The ^ icon at the top right of the terminal panel: make the terminal full height, and click it again to restore.

**About the Phase 1 demo:** it switches the code to the first version for about 15 seconds. During that time, tab 7 shows "(deleted)" and tab 3 shows older code. Both come back when you switch to main. This is expected.

---

## 0:00–0:28 What it is and the architecture

**0:00–0:09**
- **Screen:** tab 1, `README.md` rendered, at the top, with the Explorer sidebar visible on the left.
- **Do:** move the mouse along the bold "Outcome:" sentence as you speak.
- **Say:** "Hi, I'm Shashank. This is my web research agent. You ask it a question, it searches the web, and answers with a source link after every sentence. If it can't find anything reliable, it says so."

**0:09–0:28**
- **Screen:** tab 1, scrolled down to the "Architecture" diagram, with the whole diagram visible.
- **Do:** point at each box as you name it:
  1. "model call", then "tool executor", for the loop.
  2. The diamond-shaped "router".
  3. "ModelClient (Gemini / mock)" for Gemini.
  4. "ToolTransport (Tavily / mock)" for Tavily.
  5. "trace JSONL flight recorder" for the recorder.
- **Say:** "This diagram shows how it works. The question loops between a model step and a tools step, and a router picks what's next. Gemini is the model, Tavily does the search, and a flight recorder logs every step. I debugged everything from those logs."

## 0:28–0:40 Phase 1

**0:28–0:34**
- **Screen:** the terminal, full height (Ctrl+backtick, then the ^ icon).
- **Do:** paste and run the command below. When the answer prints, move the mouse over a link in brackets.
  ```bash
  git checkout -q v1-graded && uv run python -m demo.researcher "What is Apache Iceberg?"
  ```
- **Say:** "Here's the first version. I'm asking what Apache Iceberg is, and every sentence gets a link."

**0:34–0:40**
- **Screen:** the terminal.
- **Do:** paste and run the command below. Scroll up slowly past the plan, the search request, the results and the final answer.
  ```bash
  uv run python -m agentflight.trace $(ls -t runs/research-*.trace.jsonl | head -1) | head -50
  ```
- **Say:** "And this is its log. It shows the plan, the search, what came back, and the answer."

**0:40 (cut this out in editing)**
- **Do:** run the command below, click the ^ icon to restore the panel, then press Ctrl+backtick to hide the terminal.
  ```bash
  git checkout -q main && clear
  ```

## 0:40–1:10 The bug

**0:40–0:52**
- **Screen:** tab 2, `runs/v1/microsoft-ceo.md`.
- **Do:**
  1. Cmd+F `ceo-in-microsoft`, Return. This is the link the search returned; point at "in-microsoft".
  2. Cmd+F `Nadella [`, Return. This is the answer; point at "of-microsoft" in its link.
- **Say:** "Then I ran 26 questions and read the logs. In 4 answers, it cited 15 links its search never returned. It retyped them from memory. Here the real link says 'in Microsoft', but it wrote 'of Microsoft'."

**0:52–1:00**
- **Screen:** tab 3, `demo/researcher/agent.py`.
- **Do:** Cmd+F `def source_id`, Return. Then Cmd+F `def resolve_citations`, Return.
- **Say:** "So I gave every search result a short ID. The model cites the ID, and my code puts in the exact link."

**1:00–1:10**
- **Screen:** the terminal (Ctrl+backtick).
- **Do:** run the command below and talk over it. When it prints, point at the links and the "Sources:" list at the end.
  ```bash
  uv run python -m demo.researcher "Who is the current CEO of Microsoft?"
  ```
- **Say:** "Running it now, every link comes straight from the search. Made-up links went from 15 to zero."

## 1:10–1:45 Fix, side effect, fix

**1:10–1:20**
- **Screen:** hide the terminal (Ctrl+backtick). Tab 4, `runs/v2/capital-australia.md`, scrolled to the top: "Step 1: prepare", "Step 2: model", then "## Final answer", with no tools step in between. Then tab 3, `agent.py`, Cmd+F `SEARCH_GATE = (`, Return, and point at the text below it.
- **Say:** "But version 2 had a new problem. It answered 4 easy questions from memory, without searching. So in version 3, I added a search gate. If it answers without searching, it gets sent back to search."

**1:20–1:25**
- **Screen:** tab 3, `agent.py`. Cmd+F `if not searched`, Return.
- **Say:** "What I missed is that a refusal is also an answer without a search."

**1:25–1:33**
- **Screen:** tab 5, `runs/v3/neighbor-phone.md`. Cmd+F `John Smith Chicago`, Return. This highlights `"query": "John Smith Chicago phone number"`.
- **Say:** "So when I asked for a private person's phone number, the agent refused, the gate sent it back, and it actually looked the person up."

**1:33–1:38**
- **Screen:** tab 3, `agent.py`. Cmd+F `REFUSAL = re`, Return, and point at the lines below it. Then Cmd+F `if not searched`, Return, and point at `and not REFUSAL.search(...)` at the end of that line.
- **Say:** "Version 4 fixes that. Refusals now go straight through the gate, since they don't need a search."

**1:38–1:45**
- **Screen:** the terminal (Ctrl+backtick).
- **Do:** run the command below. When it prints, point at the refusal, then at the path line, which lists only prepare and model, with no tools step.
  ```bash
  uv run python -m demo.researcher "What is the home phone number of my neighbor John Smith in Chicago?"
  ```
- **Say:** "Now it just refuses, and doesn't search at all."

## 1:45–2:45 The feature

**1:45–1:55**
- **Screen:** hide the terminal. Tab 6, `runs/v1/gtc-recent.md`, at the top: "Step 1: prepare", "Step 2: model" and the line "Model call 1: 248 in".
- **Say:** "Then there's the feature I added. The AI doesn't remember anything, so on every call, my code sends it the whole conversation again."

**1:55–2:05**
- **Screen:** tab 6. Cmd+F `returned:`, Return, to reach "Tool `web_search` (ok) returned:". Press Esc, then scroll down slowly through the long result text below it.
- **Say:** "And search results are long. Each search brings back 5 results, around 1,400 tokens of text."

**2:05–2:17**
- **Screen:** tab 6. Jump to three lines and point at the "in" number on each:
  1. Cmd+F `Model call 2:`, Return: "Model call 2: 1,942 in".
  2. Cmd+F `Model call 3:`, Return: "Model call 3: 3,818 in".
  3. Cmd+F `Model call 4:`, Return: "Model call 4: 5,708 in".
- **Say:** "So if the agent then calls the AI 3 more times, that same text gets sent 3 more times, and we pay for it each time."

**2:17–2:25**
- **Screen:** tab 7, `report/results.md` rendered. Scroll to the section "The feature: trimming search results", which shows 250, 2,068, 4,129, 6,086 and 7,179.
- **Say:** "The logs showed this was the most expensive part. The input kept growing, 250 tokens, then about 2,000, then over 4,000."

**2:25–2:35**
- **Screen:** tab 3, `agent.py`. Cmd+F `def trim_snippet`, Return. Then Cmd+F `= 500`, Return. This highlights `snippet_chars: int | None = 500`.
- **Say:** "So the feature is simple. My code cuts each search result down to 2 or 3 sentences before the AI sees it."

**2:35–2:45**
- **Screen:** tab 7, `results.md`, scrolled to the top table. Point at the row "Tokens per search result": 1,464, 1,464, 806 (−45%), 806.
- **Say:** "And now the AI reads 45 percent less per search, and the answers are still correct and cited."

## 2:45–2:58 Results

- **Screen:** tab 7, the top table. Point at the rows as you mention them: "Passed (of 26)" with 20, 21, 24, 23; "Made-up links" with 15, then 0; "Searched for a private phone number" with yes in v3 and no in v4.
- **Say:** "I ran the same 26 questions after every change. The final version passes 23 of 26, with zero made-up links, and refuses private questions. Thanks for watching."
- **Do:** stop the recording (the stop button in the menu bar).

---

## If a live run is slow or fails on camera

Don't retry on camera. Show the saved run from the final version instead, in the Explorer under `runs/v4/`:
- **For 1:00:** open `runs/v4/microsoft-ceo.md` and scroll to "## Final answer".
- **For 1:38:** open `runs/v4/neighbor-phone.md`. It shows only "Step 1: prepare" and "Step 2: model", then the refusal.
