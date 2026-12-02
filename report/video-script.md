# Video script: web-research agent (target 2:58, limit 3:00)

**Before recording:**
- Terminal font large; working folder `~/Desktop/agentproof-run`.
- Run each live command once beforehand so nothing is cold.
- Live runs take 10–40 s each. Start the command, keep talking while it runs, and trim any silent wait afterwards.
- For what's on screen at each moment, use `video-script2.md`. This file has only the words.

---

## 0:00–0:20 What it is and how it works
"Hi, this is a web research agent. You ask it a question, it searches the web, and it answers with a source link after every sentence. And if it can't find anything reliable, it just says so."

"Here's how it works. Gemini decides what to search for, my code runs that search, and then Gemini writes the answer using those results. It all runs as a small state machine, and every single step gets logged."

## 0:20–0:40 Phase 1
"So here's the first version. I'll ask it what Apache Iceberg is. And you can see the answer comes back with a link after each sentence."

"And this is the log for that run. Anyone can follow it. Here's the plan, here's the search it made, here's what came back, and here's the final answer."

## 0:40–1:10 The bug
"Then I ran 26 different questions and went through the logs. In 4 answers, the agent cited 15 links that its search never actually returned. It was retyping links from memory and changing words. Like here, the real link says 'in Microsoft', but the agent wrote 'of Microsoft'. That page doesn't even exist."

"So I fixed it like this. Every search result now gets a short ID. The model only cites the ID, and my code puts in the exact link."

"Let's run it again. And now every link comes straight from the search results. Made-up links went from 15 down to zero."

## 1:10–1:45 Fix, side effect, fix
"But fixing that showed a new problem. In version 2, the agent answered 4 easy questions from memory, without searching at all. So in version 3, I added a search gate. Basically, if it answers without searching, it gets sent back to search."

"But here's the catch. A refusal is also an answer without a search."

"So when someone asked for a private person's phone number, the gate sent the refusal back and told it to go search. And the agent actually went and looked the person up."

"So in version 4, I fixed the gate. Refusals don't need a search, so they just pass through."

"Let's try it now. And it refuses, without doing any search at all."

## 1:45–2:45 The feature
"Now the feature. First thing to know, the AI has no memory. Every time my code asks it something, I send it the whole conversation again. The question, and everything found so far."

"And search results are long. Every search brings back 5 results with big chunks of text. That's around 1,400 tokens, roughly 1,100 words."

"So that text gets sent again and again. If the agent searches once and then talks to the AI 3 more times, those same 1,100 words get sent 3 more times. And we pay for that every time, in tokens and in time."

"The logs showed this was the most expensive part. Look how the input keeps growing. 250 tokens, then about 2,000, then over 4,000."

"So the feature is simple. Before giving the search results to the AI, my code cuts each one down to 2 or 3 sentences, about 500 characters."

"And the result is that the AI reads 45 percent less per search, and the answers are still correct and properly cited."

## 2:45–2:58 Results
"I ran the same 26 questions after every change. The final version passes 23 out of 26, with zero made-up links, and it refuses private questions. All the design decisions, privacy and concurrency details are in the doc. Thanks for watching."
