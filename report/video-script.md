# Video script: web-research agent (target 2:58, limit 3:00)

**Before recording:**
- Terminal font large; working folder `~/Desktop/agentproof-run`.
- Run each live command once beforehand so nothing is cold.
- Live runs take 10–40 s each. Start the command, keep talking while it runs, and trim any silent wait afterwards.
- For what's on screen at each moment, use `video-script2.md`. This file has only the words.

---

## 0:00–0:28 What it is and the architecture
"Hi, this is a web research agent. You ask a question, it searches the web, and answers with a source link after every sentence. If it can't find anything reliable, it says so."

"This diagram is the architecture. The question loops between a model step and a tools step, and a router picks the next one. Gemini plugs into the model, the Tavily web search plugs into the tools, and a flight recorder saves every step, which is what I debugged from."

## 0:28–0:40 Phase 1
"Here's the first version answering what Apache Iceberg is, with a link after each sentence."

"And here's the log for that run. The plan, the search, what came back, and the answer."

## 0:40–1:10 The bug
"Then I ran 26 questions and read the logs. In 4 answers, the agent cited 15 links its search never returned. It retyped them from memory. The real link says 'in Microsoft', but the agent wrote 'of Microsoft'."

"So now every search result gets a short ID. The model cites the ID, and my code puts in the exact link."

"Running it again, every link now comes from the search. Made-up links went from 15 to zero."

## 1:10–1:45 Fix, side effect, fix
"But that fix showed a new problem. In version 2, the agent answered 4 easy questions from memory, without searching. So in version 3, I added a search gate that sends those answers back to search."

"But here's the catch. A refusal is also an answer without a search."

"So when asked for a private person's phone number, the gate sent the refusal back to search, and the agent actually looked the person up."

"So in version 4, refusals pass through the gate, because they don't need a search."

"Now it just refuses, with no search."

## 1:45–2:45 The feature
"Now the feature. The AI has no memory, so every time my code calls it, I send the whole conversation again."

"And search results are long. Each search brings back 5 results, around 1,400 tokens of text."

"So if the agent then calls the AI 3 more times, that same text gets sent 3 more times, and we pay for it each time."

"The logs showed this was the most expensive part. The input kept growing, 250 tokens, then about 2,000, then over 4,000."

"So the feature is simple. My code cuts each search result down to 2 or 3 sentences before the AI sees it."

"And now the AI reads 45 percent less per search, and the answers are still correct and cited."

## 2:45–2:58 Results
"I ran the same 26 questions after every change. The final version passes 23 of 26, with zero made-up links, and refuses private questions. Thanks for watching."
