---
name: next-step
description: Implement the next unchecked item on the README roadmap, in small reviewed steps.
argument-hint: "[roadmap item] [coach]"
disable-model-invocation: true
---

Implement the next unchecked item in the README "Roadmap" section (or the item in $ARGUMENTS).

1. Say which item you're taking and outline the plan in 3–5 bullets: models, service function,
   route and template changes, tests. Wait for Onni's OK.
2. Coach mode: if $ARGUMENTS contains "coach", or the item's core is a business rule (ranking
   replacements, the no-replacement exception), offer it. In coach mode, write the failing tests
   and the function signature with a docstring, then stop and let Onni write the body. When he
   says he's done, run the tests and review his code: what's good, what's wrong, one hint at a
   time. Don't write the solution unless he asks for it.
3. Otherwise write the test first, then the code to make it pass. Keep each change small and
   keep routes thin: the rule goes in `app/services/`.
4. Run `ruff check . --fix`, `ruff format .` and `pytest`; fix anything that fails.
5. Tick the roadmap checkbox in README.md.
6. Finish with a short explanation Onni could give in an interview: what it does, why it's
   built this way, one alternative and its trade-off, and one question an interviewer might ask.
7. Suggest a commit message. Don't commit.
