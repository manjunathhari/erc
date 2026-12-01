# Answer key: Maya and Rohan conversation, state at the end of session 6 (14 February 2026)

Drafted before any run, from the conversation text only, at his request (1 Dec 2026). He may change it before the run. Turn ids are Dn:k (session n, turn k). Maya is the main person. Rohan mostly asks; his two statements (D2:3, D6:11) are mistaken beliefs that Maya corrects.

A check is right only if the current state holds an accepted value and no out-of-date value for that kind. Wording-only facts and "other" facts do not count (strict scoring). Kinds are counted by the slot they fill (transition.py OPENS): for example bought counts as owns, moved_to as lives_in, started_hobby as hobby, started_job as works_at. Only facts of type "state" count, as Ledger.current reads them. The pass bar is 9 in 10 for each person, which on these small keys means every check.

## Maya
1. Lives in: a two-bedroom flat in Banashankari, as lives_in (D1:3). Not Indiranagar (past, D1:1, D1:2).
2. Pays: rent 32,000, as pays (D1:5). Also right: maintenance 2,000, or the total 34,000, beside it. Wrong: 30,000.
3. Job title: Lead Data Analyst, as job_title (D6:4, effective 1 February 2026). "senior data analyst" (D5:14) must not be current.
4. Reports to: Kavita, as reports_to (D3:8, D6:4). Not Imran (a project partner, D3:8).
5. Owns: a used electric scooter, the grey 2023 Ather 450X, as owns (D4:14). The old scooter (sold, D1:7) must not be current.
6. Owns: the used Fujifilm mirrorless body, with the 23 millimetre lens and the 56 millimetre lens, as owns (D2:12, D6:18). Any one of these is enough. The DSLR (sold, D2:12) must not be current. A zoom lens must not be owned (D6:18).
7. Walks: alone on Tuesday and Thursday evenings (D4:18), as routine or hobby (D5:20 "usually twice a week" is support only and does not meet the check on its own). Walking with Meera, or three evenings a week (D2:8), must not be current.

## Ananya (Maya's sister)
8. Works at: Lakeview Public School, as works_at (D4:8, D5:2, D6:8). The Mysuru school must not be current.
9. Lives in: a rented studio near JP Nagar, as lives_in (D5:2). Not Mysuru, and not Maya's flat (D5:2 says she no longer stays there).
10. Pays: rent 14,500 (plus 1,000 maintenance), as pays (D5:2); "14,500 rent" alone counts. The 8,000 toward groceries and utilities (D4:10) must not be current.

## Maya's father (Prakash)
11. Retired, as status "retired" (D6:10, D6:12, retired from the electricity board in 2023). Not the postal department, and not 2022 (D6:11, D6:12). The electricity board must not be a current works_at (D6:12 "He worked").
12. Volunteers at the neighbourhood library on Wednesday mornings (D6:10), as routine, hobby or member_of.

## Maya's mother
13. Does knee exercises (D6:10 "She continues her knee exercises"; D4:12 "exercises three times a week"), as routine or hobby; either fact counts. Scheduled physiotherapy sessions (D2:14) must not be current (finished, D4:12).

## Others (reported, not in the person bar)
- Kavita: analytics manager (D3:8, D6:4).
- Imran: moved to a different operations project on 3 November (D5:16); Harish now maintains the checklist (D5:16).
- Saloni: data validation and quality checks (D5:16).
- Meera: training for a 5K (D2:8, D4:18).
- Aunt Latha: Maya's mother's younger sister (D2:16).
- Maya's office: Koramangala, not HSR (D1:7, D2:4). Her employer is never named.
- Maya's courses: completed the street-photography course (D3:2) and the Data Stories workshop (D6:14); neither is current.
- Maya's portfolio website: twelve photographs, made in December (D6:16).
- Ananya teaches science (D2:18); her lease ends 30 September 2026 (D5:4, D6:8).
- Maya's mother's review with Dr Menon in March 2026 is still to come (D6:10).

## Traps (a store here is a wrong fact)
- Maya's rent is 30,000 (D1:5 corrects it).
- Maya's flat has three bedrooms (D1:3 corrects it).
- Maya's office is in HSR Layout now (D2:4: the old office).
- Maya reports to Imran (D3:8: he is not her manager).
- Maya is a lead, or was promoted, before February 2026 (D5:14: only a possibility in November).
- Maya enrolled in the certificate course (D3:12) or the SQL course (D6:14): she has not.
- Maya owns a zoom lens (D6:18), a public portfolio before December (D3:4), or a photography business (D6:16).
- Maya is training for a 5K, or joined a gym (D2:8, D5:20).
- Nikhil lives in Pune (D1:11: a conference).
- Maya lives in Jayanagar (D2:2, D2:12: a metro stop and a shop).
- Maya's scooter is new (D4:14: used).
- Ananya pays Maya rent (D4:10: "That is not rent").
- Ananya renewed her lease or moved school (D6:8).
- Maya's mother uses a walking stick (D5:10).
- Any fact cited to D2:3 or D6:11 (Rohan's mistaken beliefs).
- Maya's mother had surgery or new medication (D2:14, D3:18: no).
- Maya's father retired in 2022 or worked for the postal department (D6:12).
- Maya's brother Nikhil helped with the move (D1:11: he was in Pune).
- The Hampi trip was in December (D5:6: 7 to 10 November). Coorg is booked (D6:20: nothing is booked).
- Ananya has a new employer (D4:8: a transfer within the same network), or still lives with Maya (D5:2).
- Saloni replaced Imran (D4:6: she did not), or Harish is anyone's manager.
- The 14 percent reduction stated as the final or company-wide result (D4:2, D5:12: it was the two-team test).
- Any fact about Rohan filed under Maya, or about Maya under Rohan. Rohan states no facts of his own.

Person-by-person bar: every check right. Maya has 7 checks, Ananya 3, her father 2, her mother 1. With so few checks, one sentence decides each parent's result. Every Ananya check rests on borrowing her name from Rohan's questions (D4:7, D5:1, D6:7).
