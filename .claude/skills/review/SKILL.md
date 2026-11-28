---
name: review
description: Review the current changes the way the employer's evaluator would, before Onni commits.
disable-model-invocation: true
---

Review the uncommitted changes (`git diff` and `git status`; new files included) against how the
pre-assignment is judged: usefulness, working, clarity and technical quality.

Check in this order:
1. Works: does the workflow do what the roadmap item says? Try edge cases in your head: a cleaner
   absent twice, a visit at the end of the day, nobody free, a visit already reassigned.
2. Useful: would a supervisor on a busy morning understand the screen and the next click? Is the
   Finnish UI text clear and consistent?
3. Clear code: names, small functions, routes thin, rules in `app/services/`.
4. Technical quality: tests cover the rule and the failure case; one transaction per user action;
   no query per row in loops; no PostgreSQL-only SQL; POST → redirect → GET.
5. Explainable: is there anything Onni probably couldn't explain yet?

Report at most 5 findings, most important first, each with file:line, why it matters and a
concrete fix. Say plainly if it's ready to commit. Don't edit files.
