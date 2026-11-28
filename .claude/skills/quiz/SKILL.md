---
name: quiz
description: Interview drill. Ask Onni questions about recent changes or a topic in this repo, one at a time, and grade his answers.
argument-hint: "[topic or file]"
disable-model-invocation: true
---

Quiz Onni on $ARGUMENTS. If no topic is given, use the latest change: run `git diff` (uncommitted)
or, if that is empty, `git show --stat HEAD` and read the changed files.

- Ask 3 questions, one at a time, and wait for his answer before the next. Mix: one "what does
  this line do", one "why this way and not X", one "what breaks if…" (an edge case or failure).
- Questions should be the kind a developer would ask in an interview about this code. Ask in
  Finnish if Onni answers in Finnish.
- After each answer: say what was right, what was missing or wrong, and give a short model answer
  with a file:line reference. Be honest; don't inflate.
- At the end: a score out of 3 and the one thing he should reread before an interview.
- Don't change any code.
