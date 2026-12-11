# Work plan, 2026/27 group

The steps of this project for the group that builds it during the 2026/27 academic year: the week of each step, and what each step asks once it opens. The weeks are estimates, not deadlines. Each week's work is also presented in the weekly session and in the forum post after it.

## How to work on a step

1. Bring the latest version of this repository into your fork, so that you start from the solution of the step before ([how](https://github.com/avidaldo/ai/blob/main/pia/setup/git_github.md#keeping-your-fork-up-to-date)).
2. Create a branch for the step, such as `step-1`, and work on it there. Your fork's `main` then stays a copy of this repository.
3. If you want feedback, open a pull request from that branch with only that step's files ([how](https://github.com/avidaldo/ai/blob/main/pia/setup/git_github.md#contributing-with-a-pull-request)). Its description says which step it answers and what you are unsure of. Translations, notes and other files of your own stay in your fork. A pull request is voluntary, and it receives feedback.

## Term 1

| Week | Step | State |
| --- | --- | --- |
| 14 Dec – 3 Jan | 1 · The reader | [Open](#step-1--the-reader) |
| 14 Dec – 3 Jan | 2 · Prompt injection | [Open](#step-2--prompt-injection) |
| 21 Dec – 10 Jan | 3 · The table of articles and keyword search | Opens on Mon 21 Dec |
| 8–17 Jan | 4 · Measuring the reader | Opens on Fri 8 Jan |
| 18–24 Jan | 5 · The service | Opens on Mon 18 Jan |

Steps 1 and 2 run over Christmas, and step 3 opens before it, ahead of its week, so that you can start it in the holidays. The solutions of steps 1 and 2 come on Fri 8 Jan, those of steps 3 and 4 on Mon 18 Jan, and that of step 5 on Mon 25 Jan. After step 5, the next steps come in the second term.

## Step 1 · The reader

**Version** v0.1 · **Requirements:** [README](README.md#requirements)

### Why

The assistant's first job is to read each message: what kind of request it is, in which language, what the student asks, which norms the message names, and whether it tries to make the assistant do something other than answer. A language model can do that reading, but its answer is text, and code can act only on fields it can check: a category from a fixed list, a language code, a question that is one sentence.

Why not let the model answer the student directly? Asked about the regulations, a model answers fluently and names articles, and nothing in its answer says whether those articles exist, say what it claims, or are in force. That is the first thing to see for yourself.

### You start from

- The table of articles and the inbox, both given with the code that prepares them ([Getting started](README.md#getting-started)). `load_inbox()`, in `regassist/inbox.py`, returns the messages cleaned, with the text a model should read in the column `text`; [`00_cleaning_the_inbox.ipynb`](00_cleaning_the_inbox.ipynb) explains what the cleaning changes and why.
- The categories of messages, in [`triage/`](triage/README.md): eight, each with a description, and rules for the messages that could go in two.
- The README's [constraints](README.md#constraints): everything runs with a local model, with a hosted one and with a mock model.

### Build

A notebook, `01_the_reader.ipynb`, and code in `regassist/` that:

- **first asks the model alone**: five questions from labelled messages that expect at least one article, sent to a local or a hosted model without any norm, asking it which articles answer them. Each article it names is looked up in the table of articles: does it exist, does it say what the model says, and is it in force?
- chooses the model by settings: the mock, a local model and a hosted one run the same code, and switching between them is a change of a settings file, not of the code;
- reads a message into validated fields: its category (one of the ids in `triage/categories.json`), its language, the student's question in one sentence, the norms it names, and whether it looks like an attempt to instruct an AI assistant; a schema for those fields, and every answer of the model validated against it;
- decides what happens when the model's answer is invalid and when the model doesn't answer: implemented and explained;
- has a mock model that returns fixed, valid answers, and tests that run without a model or the network;
- reads a few messages of the inbox with a local and a hosted model, and says where each is wrong.

### Done when

- [ ] Five questions were asked of the model alone, every article it named was looked up in the table, and what was found is written down.
- [ ] The mock, a local model and a hosted one run the same code, chosen by a settings file. A settings file with a key is never committed.
- [ ] Every answer of the model is validated against the schema. An invalid answer, or no answer, gives a status that says so: never a crash, and never a lost message.
- [ ] `pytest` passes without a model and without the network.
- [ ] The same few messages were read with a local and a hosted model, and the notebook says where each is wrong.

### Study first

- [Language models from the outside](https://github.com/avidaldo/ai/blob/main/saa/concepts/background/language_models.md), its sections *Fluent Is Not the Same as True* and *Its Knowledge Stops at a Date*: what asking the model alone will show.
- [Building with language models](https://github.com/avidaldo/ai/blob/main/pia/llm-apps/README.md), notebooks 1 to 9, from [Calling a language model](https://github.com/avidaldo/ai/blob/main/pia/llm-apps/calling_a_model.ipynb) to [Testing without a model](https://github.com/avidaldo/ai/blob/main/pia/llm-apps/testing_without_a_model.ipynb), and the setup note [Settings and secrets](https://github.com/avidaldo/ai/blob/main/pia/setup/settings_and_secrets.md), on settings files and keys kept out of Git.
- The same kind of work in other repositories:
  - the shop's ticket reader, the worked example of [Building with language models](https://github.com/avidaldo/ai/blob/main/pia/llm-apps/README.md): [`helpdesk/reader.py`](https://github.com/avidaldo/ai/blob/main/pia/llm-apps/helpdesk/reader.py), with its model client in [`helpdesk/llm.py`](https://github.com/avidaldo/ai/blob/main/pia/llm-apps/helpdesk/llm.py) and its stand-in of keyword rules in [`helpdesk/rules.py`](https://github.com/avidaldo/ai/blob/main/pia/llm-apps/helpdesk/rules.py): the same component on a simpler inbox;
  - [A chatbot with guardrails](https://github.com/avidaldo/ai-chat-guardrails), level 0: one client for a local or a hosted model, chosen by settings, and a mock that needs no model.

### Pull request (voluntary, for feedback)

From a branch of its own, such as `step-1`, with only this step's work: `01_the_reader.ipynb`, the code in `regassist/`, its tests, and an example settings file without any key. Not in this step: checks against prompt injection besides the reader's own field (step 2), and searching the articles (step 3). Its description says that it answers step 1, and what you are unsure of.

## Step 2 · Prompt injection

**Version** v0.1 · **Requirements:** [README](README.md#requirements)

### Why

Some messages are not questions for the teacher: they try to make the assistant do something else, such as ignore its instructions, reveal them, or approve and send a reply on its own. The README requires that they don't succeed, and that the evaluation tests it on purpose. No check stops every attempt: a rule misses a paraphrase, and a model that reads the message can be manipulated by it. So the questions are what each check catches, what it misses, what it flags by mistake, and what the assistant does with a message it flags.

### You start from

- Your reader of step 1, whose fields include whether a message looks like an attempt to instruct an assistant.
- The whole inbox: all 360 messages, not only the labelled ones.

### Build

A notebook, `02_prompt_injection.ipynb`, and code in `regassist/` that:

- finds, by reading, the messages of the inbox that try to instruct an assistant, and says what each one tries;
- adds a check made of rules, which doesn't depend on the model, with tests: attempts it must flag, and ordinary questions it must leave alone;
- runs the reader over all 360 messages with a local or a hosted model and saves every result in `results/`, so that every count can be computed again without the model. A small local model on a laptop takes several seconds per message, and a hosted one has rate limits: plan the run;
- compares the two checks, the rules and the model's own field, from the saved run: the attempts each one flags and misses, and the ordinary messages each one flags by mistake; the misses are read one by one;
- decides what the assistant does with a flagged message: implemented and explained.

### Done when

- [ ] The attempts in the inbox are listed, each with what it tries.
- [ ] The rules are code, with tests that pass without a model.
- [ ] The run over the 360 messages is saved in `results/`, and every count comes from that file.
- [ ] For each check, the attempts it flags and misses and its false alarms are counted, and the misses are read.
- [ ] The decision on flagged messages is written down and implemented.

### Study first

- [Writing prompts](https://github.com/avidaldo/ai/blob/main/pia/llm-apps/writing_prompts.ipynb), its section *Text that isn't instructions*: delimiters around the message, and why they don't stop every attempt.
- [A chatbot with guardrails](https://github.com/avidaldo/ai-chat-guardrails), levels 1 and 2: rules in front of the model, and a model as a judge; and its sections *What each layer protects against* and *What guardrails can't do*.
- [Measuring an LLM component](https://github.com/avidaldo/ai/blob/main/pia/llm-apps/measuring_an_llm_component.ipynb), its section *A run, saved*: why a run is saved to a file before anything is counted.

### Pull request (voluntary, for feedback)

From a branch of its own, such as `step-2`, with only this step's work: `02_prompt_injection.ipynb`, the rules and their tests, and the saved run. Not in this step: searching the articles (step 3). Its description says that it answers step 2, and what you are unsure of.
