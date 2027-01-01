# Task 47: keep the milestones the copy filter rejects (2027-01-01)

Javier, literally: "Implementa A con B", on these options: **A**, give the model the rejected lines back, once, and check them again;
**B**, keep the milestone with date and links and mark the line for him to write. Not chosen: loosening the filter.

Evidence: third real drafts run, 5 milestones chosen, 3 rejected for copied words or an address, 2 left.

- The filter is unchanged, with its limits (a run of 8 words, or a whole line of 5 to 7; the sheet's lines for discarded candidates are only
  checked for addresses). It now decides who writes a line, not whether the milestone is there.
- One extra question per affair with rejections, only for those lines; any failure of it leaves them to be written.
- Only the unfit part (line or relation) is replaced; a fit one stays.
- A dossier with a line still to be written, in either language, is not publishable.
- The log gives numbers only.

Reviewed by Opus (not the author): no Critical, 4 Important, 6 Minor, all addressed; the fixes were not re-reviewed. Accepted limit: a
rewrite that swaps two milestones of the same date is only caught by the person who reviews.

Unmeasured: how many rewrites pass, and whether the extra question adds to the `LLMError`
failures (cause of those not logged).

After the first live run (4 lines asked, 0 recovered, no way to tell why), asked by Javier ("Agrega el registro"): the log also says how many
rewrites were used, copied again, badly shaped, not answered or ignored, and the type of a failed request. Numbers and type names only.
