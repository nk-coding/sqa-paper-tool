# Verifying citations

Every statement the tool makes about a paper points to an item address such as
`doi:10.1145/1234567#s:412` and a position on a page.

- **In the browser**, a citation pill opens the reader at that page and highlights the
  sentence, figure or table.
- **After each chat answer** a second pass checks every sentence that cites a source: a
  fast model judges it against the cited text, and every number in the sentence must appear
  there (otherwise “supported” becomes “partly supported”). A *Citations checked* step below
  the answer counts the verdicts (supported, partly, not supported, unchecked) and expands to
  each sentence with its verdict and reason. Citation pills take the colour of the worst
  verdict of the sentences citing them, and sentences judged not supported are struck through
  in the answer. If the judge is unavailable the answer stays as it is and the sentences show
  as unchecked; an administrator can switch the pass off with `CHAT_VERIFY=0`.
- **External agents** can call `verify_claim(paper, claim)`. The answer is *supported*,
  *partially*, *refuted* or *not found*, with the evidence sentences and a link into the
  reader so a person can check. A slow check returns a job id after about a minute.

Claims in the manuscript (a sentence ↔ its evidence) are checked by a person in the Verify mode, with
an automatic checker beforehand: see [Verifying claims](./verifying-claims).
