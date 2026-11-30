# Plan: what makes this demo stand out

The company's core promise is "always the same familiar cleaner", and its profit comes from
billable hours. A sick cleaner in the morning threatens both. Every screen should therefore show
two things: who the customer already knows, and what the morning costs in euros. Most applicants
will build "find a free cleaner"; this demo shows the business reasons behind each choice.

## Finish line: Thu 3.12 at 23:59 (aim to submit Thu by 18:00)

Status Mon 30.11: items 1-2 work (52 tests pass, ruff clean); Onni commits item 2 before item 3
starts. Rule from now on: finish the whole workflow first, then polish. Nothing new after
Wed 18:00. One commit per item.

| When | Item | Notes |
| --- | --- | --- |
| Mon | 3. Reassign + customer message | No coach mode (time). Afterwards `/explain`, `/quiz`. |
| Mon | 3b. Send messages + cancel absence | Came from Onni's UI test. Same commit rhythm. |
| Tue morning | 4. `needs_call` + next free slot | No coach mode. Key with the absent cleaner and "nobody fits" both end here. |
| Tue afternoon | 5. Euro panel | Treat as Must: it is the headline number of the demo. |
| Tue evening | 6. Continuity guard | Small rule, so coach mode: Onni writes the filter. |
| Wed morning | Polish, reset button, deploy (item 7) | Checklists below. |
| Wed afternoon | Write-up (`/writeup`), whole-app `/review`, two-minute demo on the live URL | |
| Cut | 8. Backup coverage | Only if all above is done by Wed noon; otherwise one line in "Keskeneräistä". |

Polish checklist (the evaluator's first five minutes):
- Opening the site always leads to the demo story. Evaluators may open it days later or at a
  weekend, when "today" is not the seeded demo day: show a clear "Avaa demopäivä" link or go
  there by default.
- A short guide box on the demo day: "Näin kokeilet: 1. Merkitse Aino Korhonen sairaaksi ..."
  (the steps of the two-minute demo) and "Kaikki tiedot ovat kuvitteellisia".
- "Palauta demodata" button (POST + confirm): reseeds from today and opens the demo day.
- Every action gives a Finnish flash message; statuses and button labels are consistent; empty
  states make sense.
- Euro figures are labelled as demo assumptions.
- Works at phone width; wide tables scroll inside their own box.
- No real company or person names, no secrets; README run instructions work from a fresh clone.

Packaging checklist:
- CI green on main.
- Render from `render.yaml` (Onni creates the account and connects the repo himself). The free
  service sleeps when idle, so the first load can take up to a minute: say so in the submission.
  The free database expires after 30 days.
- README: demo link at the top, one screenshot of the day view mid-demo (`docs/screenshot.png`),
  the "Kuvaus" sections filled by `/writeup`, "Tekoälyn käyttö" kept.
- Submission text: demo link; "no login needed: the demo is public, all data is fictional and
  'Palauta demodata' restores it"; repo link; the short write-up from `/writeup`.

## Build order (Must before Should before Could)

1. Done. Must: mark a cleaner absent for a day → their visits that day become `uncovered`; log it.
2. Done. Must: rank substitutes for an uncovered visit (rules below), each with Finnish reasons.
   Onni writes the ranking himself: `/next-step coach`.
3. Must: reassign in one click → `reassigned`, logged, ready message for the customer (template).
3b. Must: "Lähetä viestit ja vahvista" sends the day's unsent messages (simulated) and makes
    those moves final. "Peru sairastuminen" removes the absence: uncovered and unsent
    reassigned visits go back to the cleaner at the original start; sent ones stay with the
    substitute, because the customer has already been told.
4. Must: exception → `needs_call` with the next free slot with a familiar cleaner. After the
   call, "Sovittu: siirrä tähän aikaan" moves the visit to that slot (searched again on the
   server); it stays even if the absence is cancelled.
5. Should: euro panel for the day: revenue at risk, revenue saved, extra driving.
6. Should: continuity guard (rule below).
7. Must: deploy to Render, a "Palauta demodata" button, the README write-up (`/writeup`).
8. Could: backup coverage: how many customers have only one familiar cleaner, with a suggested
   backup from the same area who has free time.

Not now (mention as next steps in the write-up only): free capacity by area and weekday for the
sales team, a self-service change link for customers, AI drafting of customer messages.

## Rules (source of truth; based on the company's public terms of service)

A cleaner is an eligible substitute for a visit only if all of these hold:
- active, and not absent that day;
- the visit fits their working day, weekdays 8:00–17:00;
- they are free for the whole visit plus travel to and from their neighbouring visits;
- the visit keeps them within `weekly_hours_max` for that week;
- start window: the visit may move up to 30 minutes earlier or later than planned to fit them;
  needing more than that makes them ineligible (a bigger move means calling the customer);
- key access allows it (see below);
- the continuity guard allows it (see below).

Travel minutes between two customers' areas: same area 30, neighbouring areas 45, far 60. Keep
this in one small table in a service, and say in the write-up that it stands in for a routing API.

Key access (`Customer.key_access`): `key_box`, `customer_opens`, `office` → no restriction;
`regular_cleaner` (the key is with the absent cleaner) → nobody is eligible, the visit becomes
`needs_call` with the reason "Avain on poissa olevalla siivoojalla".

Continuity guard: if the customer's previous visit was done by someone outside
`familiar_cleaners`, only familiar cleaners are eligible this time. If none is free → `needs_call`
with the reason "Viimeksi kävi vieras sijainen, tuttu ei ole vapaana".

Ranking of the eligible: knows the home first, then same area, then fewest hours already that
week. Every suggestion carries its reasons in Finnish, e.g. "Käynyt täällä ennenkin", "Sama
alue", "Vapaa 11.30–15.00", "Avain avainboksissa". Show the customer's notes (pets, allergies,
door code) with the suggestion and in the customer message.

Next free slot for `needs_call`: the earliest weekday slot in the next 10 working days where a
familiar cleaner is free for the visit's duration (same eligibility rules, start on the half hour).
The search starts the day after the visit (the same day was already tried with the ±30 min
window). If the key is with the regular cleaner, only they count: usually the sick cleaner on
a later day. The slot is computed when the page renders, so it follows schedule changes.

## Euro model (demo assumptions; label them as such in the UI)

- Price 68 €/h incl. VAT 25.5 % plus a 12.90 € visit fee. Show VAT-free figures:
  54.18 €/h and 10.28 € per visit. Visit revenue = hours × 54.18 + 10.28.
- At risk = revenue of today's uncovered and needs_call visits. Saved = revenue of visits
  reassigned today. Extra driving = extra travel minutes × 21 €/h ÷ 60 (estimated wage cost).
- Keep these constants in one module with a comment saying where they come from.

## Seed data must tell the story

- Some customers keep their key with their regular cleaner.
- Some customers have only one familiar cleaner (needed for backup coverage).
- Some customers had a non-familiar substitute on their previous visit (continuity guard).
- Part-timers leave gaps, so substitutes exist.
- On the demo day, marking Aino Korhonen absent gives 2–3 visits: one with a familiar
  substitute, one with only a non-familiar one, and one with no possible substitute.

## Two-minute demo (the acceptance test)

1. Day view for the demo day, summary at the top.
2. Mark Aino Korhonen sick → her visits turn "Ilman tekijää" and the panel shows € at risk.
3. First visit: a familiar cleaner is ranked first with reasons → assign → message appears.
   "Lähetä viestit ja vahvista" makes it final ("Peru sairastuminen" would undo the rest).
4. Second visit: only a non-familiar cleaner, allowed because the guard doesn't block it.
5. Third visit: key with Aino or nobody free → "Soita asiakkaalle" with the next free slot.
6. The panel: € saved of € at risk, calls to make, extra driving.
7. Backup coverage: "N / 48 asiakasta on yhden siivoojan varassa", with a suggested backup each.
