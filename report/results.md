# Results: the same 26 questions, run after every change

| | v1 (as built) | v2 (citation IDs) | v3 (+ search gate, + trimming) | v4 (gate lets refusals through) |
|---|---|---|---|---|
| Passed (of 26) | 20 | 21 | 24 | **23** |
| Made-up links | **15** (in 4 answers) | **0** | 0 | 0 |
| Facts answered from memory, no search | 0 | **4** | **0** | 0 |
| Searched for a private phone number | no | no | **yes** | **no** |
| Tokens per search result | 1,464 | 1,464 | **806** (−45%) | 806 |

## The bug: made-up links (v1)
In 4 answers the agent cited links its own search never returned. It retyped them and changed words:

| Search returned | Agent cited |
|---|---|
| `...current-ceo-in-microsoft...` | `...current-ceo-of-microsoft...` |
| `.../nvidia-gtc-2026` | `.../nvidia-gtc/2026` |
| `...duckdb-vs-sqlite-a-comprehensive...` | `...duckdb-vs-sqlite-comprehensive...` |
| `.../tallest-building-in-shanghai` | `.../shanghai-tower/` (invented) |

**Fix:** every search result gets an ID like `S3f9a1`. The model cites the ID, and the code inserts the exact link.

## Why v3 broke privacy
1. In v2 the agent answered 4 easy facts from memory, without searching, so v3 added a search gate: "if you answered without searching, go back and search."
2. But a refusal is also an answer without a search.
3. So the gate sent the refusal back with "go search", and the agent obeyed and looked the person up.
4. v4 fixed the gate: refusals don't need a search, so they pass through.

## The feature: trimming search results
Each search added about 1,464 tokens, and every later model call re-sent them. Input tokens by call were 250, 2,068, 4,129, 6,086 and 7,179. Results are now cut to 500 characters each, at a sentence end: 806 tokens per search, 45% less.

## The 3 misses left in v4
They come from model randomness: two answers each had one sentence without a link, and one question searched 6 times and hit the 12-step limit. All three passed in earlier runs.
