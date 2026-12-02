# Grounded web-research agent

You ask a question. The agent searches the web with Tavily, and Gemini writes a short answer with a source link after every claim. If the search finds nothing reliable, the agent says so instead of guessing.

> **Outcome:** Given a user question, retrieve current web results via `web_search` and produce a concise answer where every factual claim is followed by its `[https://...]` source URL, or explicitly state that no reliable information was found when the evidence is missing.

## Run it in 3 commands

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), a free [Gemini API key](https://aistudio.google.com/apikey) and a free [Tavily API key](https://tavily.com).

```bash
git clone https://github.com/shashanknelanti16/web-research-agent.git && cd web-research-agent
export GEMINI_API_KEY=your-gemini-key TAVILY_API_KEY=your-tavily-key
uv run python -m demo.researcher "What is Apache Iceberg?"
```

The answer prints with a link after each claim, and the run's log is saved to `runs/research-<time>.trace.jsonl`. To read the log:

```bash
uv run python -m agentflight.trace runs/research-<time>.trace.jsonl
```

It shows the question, the plan, each search and what it returned, each model call with its time and tokens, and the final answer.

## Architecture

```mermaid
flowchart TB
    subgraph runtime["agentflight runtime (state machine)"]
        Q[user question] --> PREP[prepare]
        PREP --> MODEL[model call]
        MODEL --> DECIDE{router}
        DECIDE -- tool calls --> TOOLS[tool executor<br/>gates + retries]
        TOOLS --> MODEL
        DECIDE -- answer --> FINAL[final answer<br/>source IDs become URLs]
    end

    MC[ModelClient<br/>Gemini / mock] -.injected.-> MODEL
    TT[ToolTransport<br/>Tavily / mock] -.injected.-> TOOLS

    runtime -- every step --> REC[(trace JSONL<br/>flight recorder)]
    REC --> VIEW[viewer<br/>readable log]
    REC --> EVAL[grader<br/>26 questions]
```

The runtime is plain Python with no agent framework, so every step can be logged and tested.

- **prepare** puts the rules and the question into the conversation.
- **model call** sends the conversation to Gemini, which either asks for a search or writes the answer.
- **tool executor** checks the search arguments against a schema, calls Tavily, and checks the response before the model sees it.
- **router** picks the next step and stops at the final answer. A 12-step limit ends any run that keeps searching.
- **flight recorder** saves the full state after every step, one file per run, so even a crashed run leaves a log.

Gemini and Tavily plug in through two small interfaces, `ModelClient` and `ToolTransport`. The tests use mock versions of both, so they need no keys and no network.

## Phase 2: what the logs showed

After every change I ran the same 26 questions (`datasets/phase2.jsonl`) and graded each run from its log. A grounded answer passes only if every claim has a link and every link came from that run's own search results. Questions the agent can't answer must be declined.

| | v1 | v2 | v3 | v4 (final) |
|---|---|---|---|---|
| Passed (of 26) | 20 | 21 | 24 | 23 |
| Made-up links | 15 | 0 | 0 | 0 |
| Facts answered from memory, no search | 0 | 4 | 0 | 0 |
| Searched for a private phone number | no | no | yes | no |
| Tokens per search result | 1,464 | 1,464 | 806 | 806 |

- **The bug (fixed in v2).** In v1, 4 answers cited 15 links the search never returned, because the model retyped links from memory and changed words. Now every search result gets a short ID like `S3f9a1`. The model cites the ID, and the code inserts the exact link.
- **A side effect, then a fix (v3, v4).** In v2 the agent answered 4 easy questions from memory, so v3 sent any answer given without a search back to search. That also sent a refusal back, and the agent searched for a private person's phone number. v4 lets refusals through.
- **The feature (v3).** The logs showed search results were the biggest cost, because every later model call sends them again. Each result is now cut to 500 characters at a sentence end, so each search costs 45% fewer tokens.

The full trail is in [`report/results.md`](report/results.md). Each version is a git tag: `v1-graded`, `v2`, `v3` and `v4`.

To run the 26 questions yourself (live, about 8 minutes on the free tier):

```bash
uv run python -m demo.researcher.evalsuite --batch my-run
```

The scores and one log per question go to `runs/my-run/`.

## Repo map

```
agentflight/             the agent runtime
  state.py               the typed state every step reads and writes
  machine.py             the loop: steps, router, step limit
  llm.py                 Gemini client with retries and a rate limiter, plus a mock
  memory.py              how much of the conversation the model sees
  steps/                 prepare, model call, tool execution, routers
  tools/                 tool registry, executor with schema checks, Tavily and mock transports
  trace/                 log recorder, replay, readable viewer
  evals/grounding.py     the grader
demo/researcher/
  agent.py               the researcher: rules, source IDs, search gate, result trimming
  evalsuite.py           runs the questions in parallel and grades every run
datasets/phase2.jsonl    the 26 questions
report/results.md        Phase 2 results and the debugging trail
tests/                   mocked tests
```

## Tests

```bash
uv run --extra dev pytest
```

74 tests, all mocked: no keys and no network.
