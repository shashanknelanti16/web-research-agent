# Video script: web-research agent (target 2:58, limit 3:00)

**Before recording:**
- Terminal font large; working folder `~/Desktop/agentproof-run`.
- Run each live command once beforehand so nothing is cold.
- Live runs take 10–40 s each. Start the command, keep talking while it runs, and trim any silent wait afterwards.
- For what's on screen at each moment, use `video-script2.md`. This file has only the words.

---

## 0:00–0:28 What it is and the architecture
"Hi, I'm Shashank. This is my web research agent. You ask it a question, it searches the web, and answers with a source link after every sentence. If it can't find anything reliable, it says so."

"This diagram shows how it works. The question loops between a model step and a tools step, and a router picks what's next. Gemini is the model, Tavily does the search, and a flight recorder logs every step. I debugged everything from those logs."

## 0:28–0:40 Phase 1
"Here's the first version. I'm asking what Apache Iceberg is, and every sentence gets a link."

"And this is its log. It shows the plan, the search, what came back, and the answer."

## 0:40–1:10 The bug
"Then I ran 26 questions and read the logs. In 4 answers, it cited 15 links its search never returned. It retyped them from memory. Here the real link says 'in Microsoft', but it wrote 'of Microsoft'."

"So I gave every search result a short ID. The model cites the ID, and my code puts in the exact link."

"Running it now, every link comes straight from the search. Made-up links went from 15 to zero."

## 1:10–1:45 Fix, side effect, fix
"But version 2 had a new problem. It answered 4 easy questions from memory, without searching. So in version 3, I added a search gate. If it answers without searching, it gets sent back to search."

"What I missed is that a refusal is also an answer without a search."

"So when I asked for a private person's phone number, the agent refused, the gate sent it back, and it actually looked the person up."

"Version 4 fixes that. Refusals now go straight through the gate, since they don't need a search."

"Now it just refuses, and doesn't search at all."

## 1:45–2:45 The feature
"Then there's the feature I added. The AI doesn't remember anything, so on every call, my code sends it the whole conversation again."

"And search results are long. Each search brings back 5 results, around 1,400 tokens of text."

"So if the agent then calls the AI 3 more times, that same text gets sent 3 more times, and we pay for it each time."

"The logs showed this was the most expensive part. The input kept growing, 250 tokens, then about 2,000, then over 4,000."

"So the feature is simple. My code cuts each search result down to 2 or 3 sentences before the AI sees it."

"And now the AI reads 45 percent less per search, and the answers are still correct and cited."

## 2:45–2:58 Results
"I ran the same 26 questions after every change. The final version passes 23 of 26, with zero made-up links, and refuses private questions. Thanks for watching."
