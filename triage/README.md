# The triage

Reading the inbox shows what kinds of messages arrive ([Cleaning the inbox](../00_cleaning_the_inbox.ipynb), *The categories*). Eight kinds cover them, and the assistant sorts every message into one: the category decides what happens next (a question about the regulations goes on to the search for articles; anything else goes to a person), and, once a model sorts the messages, its category is the answer that can be checked most simply.

## Files

| File | Content |
| --- | --- |
| `categories.json` | The eight categories, each with an id, a name, a description and examples; and the rules for borderline cases |
| `category_labels.jsonl` | The category of each of the 120 labelled messages of the inbox, one JSON object per line: `id`, `category` |

The labels were given by reading each message against the descriptions and the rules. Like any labels, they can be wrong: check them before trusting a number computed on them.

## The categories

| Id | What it covers |
| --- | --- |
| `sittings` | How many times a module can be assessed, renouncing a sitting, extraordinary sittings |
| `assessment` | How modules are assessed and graded |
| `company_training` | The period of training in a company |
| `recognition` | Having modules recognised from other studies or from accredited competences |
| `access` | Requirements to enter a cycle or a specialisation course, admission, enrolling in single modules, how many years one can stay enrolled |
| `certificates` | Which title a course leads to, certificates, free exams for a title, what a title gives access to |
| `organisation` | Duration and structure of the studies, modalities, ratios, tutoring |
| `other` | Anything that is not a question about the regulations |

`categories.json` holds the full descriptions and the borderline rules, which the instructions given to a model that sorts the messages can quote.
