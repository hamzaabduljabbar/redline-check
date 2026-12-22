# Known limits

What Redline Check gets wrong or cannot do yet, and how we would know it got better. The weekly review picks from the top.
Scores come from `python tests/scorecard.py` (see `tests/sets.json`). Never trade a false "done" for a better score.

| # | Limit | What happens today | Measured by |
|---|---|---|---|
| 1 | Revised PDF returned with the reviewer's comments still on it, over a table pasted in as a picture | The red box itself is read as an edit: EDIT FOUND - CHECK on untouched areas (5 of 5 on Madison sheet P31B) | check `madison-markup.pdf` against itself: all 11 should be NO EDIT FOUND |
| 2 | Changes left for a person on redlines-as-revised | 4 of 30 on the Seattle 18-sheet set are EDIT FOUND - CHECK although the change was made | `seattle-done` |
| 3 | Full Seattle set: 23 flagged, 10 REVIEW, 2 not found of 180 | Some are real (struck text still on the published sheet); nobody has sorted all 35 into real and tool error. Lead: 5 flags (sheets 422f, 422g, 422k, 430a, 430b) disappear when words that exist in the PDF but are lost by a page copy are left out; check whether those are hidden-layer words the tool should ignore | `seattle-full-done`, after sorting them by hand |
| 4 | Tables pasted in as pictures | No linework to compare, so a single changed digit can be missed | needs a new known-answer set |
| 5 | Marks larger than about 2.8 x 2.8 in | Always "- CHECK" unless the content only moved | needs a new known-answer set |
| 6 | Drawing-only changes with no text ("arrows removed") | REVIEW | count of REVIEW in `seattle-full-done` |
| 7 | Unchanged area inside the drafter's own revision cloud | The cloud can be read as an edit | needs a new known-answer set |
| 8 | Comments with no target ("updated grading") | Verdict is CAN'T TELL | cannot be fixed by the tool |
| 9 | Scanned hand markups | Not supported | needs a public scanned example |

## Not tested
- Review files from a real firm. The "edited" sets use edits we made on public drawings.
- The Claude verdict step (`--verify`) is not in the weekly check: it needs a signed-in Claude. The scorecard covers status and note check only.
- The scorecard was built on Windows. Tesseract versions differ between machines, and two sets depend on OCR.
