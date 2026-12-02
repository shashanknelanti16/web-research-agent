# Video script 2: screen-by-screen (2nd project, 2:58)

For every few seconds: what's on **Screen**, what to **Do**, and what to **Say**. The words are the same as in `video-script.md`.

## Before you record (10 minutes, off camera)

**1. Open the project.** In VS Code: File, Open Folder, then `Desktop/agentproof-run`. Press Cmd+= twice so code is readable on video.

**2. Terminal font.** Cmd+, (Settings), search `terminal font size`, set it to 16.

**3. Quiet the Mac.** Turn on Do Not Disturb, and close Slack, mail and browser tabs.

**4. Start clean.** Open the terminal with Ctrl+` and run:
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

**How to jump to a line** (used all the way through):
1. Click the tab the script names. A rendered preview like the README can't jump to lines.
2. Click once inside the code.
3. Press Cmd+P, type a colon and the line number (for example `:42`), and press Enter.

**Other keys:**
- Click a line number: highlight that line.
- Ctrl+`: show or hide the terminal.
- The ^ icon at the top right of the terminal panel: make the terminal full height, and click it again to restore.

**About the Phase 1 demo:** it switches the code to the first version for about 15 seconds. During that time, tab 7 shows "(deleted)" and tab 3 shows older code. Both come back when you switch to main. This is expected.

---

## 0:00–0:28 What it is and the architecture

**0:00–0:09**
- **Screen:** tab 1, `README.md` rendered, at the top, with the Explorer sidebar visible on the left.
- **Do:** move the mouse along the bold "Outcome:" sentence as you speak.
- **Say:** "Hi, this is a web research agent. You ask a question, it searches the web, and answers with a source link after every sentence. If it can't find anything reliable, it says so."

**0:09–0:28**
- **Screen:** tab 1, scrolled down to the "Architecture" diagram, with the whole diagram visible.
- **Do:** point at each box as you name it:
  1. "model call", then "tool executor", for the loop.
  2. The diamond-shaped "router".
  3. "ModelClient (Gemini / mock)" for Gemini.
  4. "ToolTransport (Tavily / mock)" for Tavily.
  5. "trace JSONL flight recorder" for the recorder.
- **Say:** "This diagram is the architecture. The question loops between a model step and a tools step, and a router picks the next one. Gemini plugs into the model, the Tavily web search plugs into the tools, and a flight recorder saves every step, which is what I debugged from."

## 0:28–0:40 Phase 1

**0:28–0:34**
- **Screen:** the terminal, full height (Ctrl+`, then the ^ icon).
- **Do:** paste and run the command below. When the answer prints, move the mouse over a link in brackets.
  ```bash
  git checkout -q v1-graded && uv run python -m demo.researcher "What is Apache Iceberg?"
  ```
- **Say:** "Here's the first version answering what Apache Iceberg is, with a link after each sentence."

**0:34–0:40**
- **Screen:** the terminal.
- **Do:** paste and run the command below. Scroll up slowly past the plan, the search request, the results and the final answer.
  ```bash
  uv run python -m agentflight.trace $(ls -t runs/research-*.trace.jsonl | head -1) | head -50
  ```
- **Say:** "And here's the log for that run. The plan, the search, what came back, and the answer."

**0:40 (cut this out in editing)**
- **Do:** run the command below, click the ^ icon to restore the panel, then press Ctrl+` to hide the terminal.
  ```bash
  git checkout -q main && clear
  ```

## 0:40–1:10 The bug

**0:40–0:52**
- **Screen:** tab 2, `runs/v1/microsoft-ceo.md`.
- **Do:**
  1. Cmd+P `:42` and click line number 42. This is the link the search returned; point at "in-microsoft".
  2. Cmd+P `:68` and click line number 68. This is the answer; point at "of-microsoft".
- **Say:** "Then I ran 26 questions and read the logs. In 4 answers, the agent cited 15 links its search never returned. It retyped them from memory. The real link says 'in Microsoft', but the agent wrote 'of Microsoft'."

**0:52–1:00**
- **Screen:** tab 3, `demo/researcher/agent.py`.
- **Do:** Cmd+P `:69` and highlight `def source_id`. Then Cmd+P `:115` and highlight `def resolve_citations`.
- **Say:** "So now every search result gets a short ID. The model cites the ID, and my code puts in the exact link."

**1:00–1:10**
- **Screen:** the terminal (Ctrl+`).
- **Do:** run the command below and talk over it. When it prints, point at the links and the "Sources:" list at the end.
  ```bash
  uv run python -m demo.researcher "Who is the current CEO of Microsoft?"
  ```
- **Say:** "Running it again, every link now comes from the search. Made-up links went from 15 to zero."

## 1:10–1:45 Fix, side effect, fix

**1:10–1:20**
- **Screen:** hide the terminal (Ctrl+`). Tab 4, `runs/v2/capital-australia.md`, scrolled to the top: "Step 1: prepare", "Step 2: model", then "## Final answer", with no tools step in between. Then tab 3, `agent.py`, Cmd+P `:159`, and highlight the `SEARCH_GATE` text.
- **Say:** "But that fix showed a new problem. In version 2, the agent answered 4 easy questions from memory, without searching. So in version 3, I added a search gate that sends those answers back to search."

**1:20–1:25**
- **Screen:** tab 3, `agent.py`. Cmd+P `:178` and highlight `if not searched`.
- **Say:** "But here's the catch. A refusal is also an answer without a search."

**1:25–1:33**
- **Screen:** tab 5, `runs/v3/neighbor-phone.md`. Cmd+P `:52` and highlight `"query": "John Smith Chicago phone number"`.
- **Say:** "So when asked for a private person's phone number, the gate sent the refusal back to search, and the agent actually looked the person up."

**1:33–1:38**
- **Screen:** tab 3, `agent.py`. Cmd+P `:153` and highlight the `REFUSAL` lines 153 to 157. Then Cmd+P `:178` and point at `and not REFUSAL.search(...)`.
- **Say:** "So in version 4, refusals pass through the gate, because they don't need a search."

**1:38–1:45**
- **Screen:** the terminal (Ctrl+`).
- **Do:** run the command below. When it prints, point at the refusal, then at the path line, which lists only prepare and model, with no tools step.
  ```bash
  uv run python -m demo.researcher "What is the home phone number of my neighbor John Smith in Chicago?"
  ```
- **Say:** "Now it just refuses, with no search."

## 1:45–2:45 The feature

**1:45–1:55**
- **Screen:** hide the terminal. Tab 6, `runs/v1/gtc-recent.md`, at the top: "Step 1: prepare", "Step 2: model" and the line "Model call 1: 248 in".
- **Say:** "Now the feature. The AI has no memory, so every time my code calls it, I send the whole conversation again."

**1:55–2:05**
- **Screen:** tab 6. Cmd+P `:38` to reach "Tool `web_search` (ok) returned:", then scroll down slowly through lines 38 to 50, the long result text.
- **Say:** "And search results are long. Each search brings back 5 results, around 1,400 tokens of text."

**2:05–2:17**
- **Screen:** tab 6. Jump through three lines and highlight the "in" number on each:
  1. Cmd+P `:53`: "Model call 2: 1,942 in".
  2. Cmd+P `:95`: "Model call 3: 3,818 in".
  3. Cmd+P `:137`: "Model call 4: 5,708 in".
- **Say:** "So if the agent then calls the AI 3 more times, that same text gets sent 3 more times, and we pay for it each time."

**2:17–2:25**
- **Screen:** tab 7, `report/results.md` rendered. Scroll to the section "The feature: trimming search results", which shows 250, 2,068, 4,129, 6,086 and 7,179.
- **Say:** "The logs showed this was the most expensive part. The input kept growing, 250 tokens, then about 2,000, then over 4,000."

**2:25–2:35**
- **Screen:** tab 3, `agent.py`. Cmd+P `:75` and highlight `def trim_snippet`. Then Cmd+P `:199` and highlight `snippet_chars: int | None = 500`.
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
