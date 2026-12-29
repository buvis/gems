## 1: Add the inbox and decision calls and a request limit to the API client

- A closing call that gets status 200 with a page or an empty object fails with the present text for an unreadable answer.
- A failed envelope with status 200 and the sentence of a changed request is a plain ApiError.
- No request sets a cache option.
- ChangedError keeps the inherited name "ApiError", so callers use instanceof.

## 2: Write the still-list rule and the inbox store

- "The first one before it" is the first open item from the top of the group, not the nearest one.
- A group whose last item is marked as done leaves the live list; the tap on the bar without a list does nothing.
- A read that fails while an action comes rejects its callers and is not repeated; only an old answer is read again.
- A call between two runs shares the run that waits.
- The count of the server is the number of its items.

## 3: Render agent text as safe Markdown

- A refused address is shown as markdown-it resolves it: letters that are not ASCII are readable, encoded ASCII (`%3C`, `%20`) stays encoded.
- A refused link does not show its title. A web link keeps its title as an attribute.
- A refused reference link is shown in the inline form `[x](address)`.
- Strikethrough is a normal part of the Markdown (`<s>`).
- The description of an image keeps the text of a code span, without its backticks.

## 4: Keep drafts, show ages and measure the keyboard

- A refused write keeps the draft that was there before.
- `saveDraft` with an empty text gives false when the device refuses to remove the old draft.
- After a sleep of the phone, the ages are right at the next step of the clock (30 seconds or less).
- A browser without `visualViewport` gives a keyboard height of 0.

## 5: Follow the server's events and show the connection note

- The first stream of the first caller opens without a question to `/api/session`: the layout has just asked it.
- `reconnect()` sets `lost` before it returns and uses up no wait. A visible document starts a try without `lost`, so the note does not flash; `lost` comes only when the try fails.
- The end of the last caller sets the wait back to 1 second and forgets a 401.
- After a 401 the timer starts no more tries, but `reconnect()` or a visible document still can. The value of `lost` in that state is not fixed.
- A 200 answer to the question that is not JSON counts as a failure, as do all other answers except a 401.
- The note uses `--text` as background and `--bg` for its text. Its place at the end of a long page is measured in task 8.

## 6: Write the inbox page

- With an empty list on the screen, a new decision also waits behind the bar ("1 new"); "Nothing needs you." follows the live count and goes away.
- The reason of a failed later read is sticky above the bar, with no "Try again": the next change or return reads again.
- With no list on the screen, the reason and "Try again" show also while the connection is lost.
- A return after 10 minutes also clears an old reason, so "Loading..." shows until the read ends.
- A tap on the bar does not change the scroll position.
- `.main` has a transparent border of 1 px, so that it has the same size as `.plain`: each such button is 2 px taller than before.
- On a phone with a notch, the padding of a project heading also shows as space above a heading that is not at the top. Task 8 measures it.
- The test of the static first page in `error.svelte.test.ts` is gone; its checks are in `empty_inbox_says_nothing_needs_you`.

## 7: Write the decision page with reply, dismiss and the flow

- An empty reply goes to the server, which refuses it with a reason. The client has no rule of its own (design C1).
- The reply goes out without a change, with its outer spaces and all lines. The server trims it.
- A field with only spaces also "has a text": it holds back the reads.
- When the read after a refused send fails, its reason shows even while the connection is lost. Other later reads hide it then.
- The reason of a failed send stays until the next action or the end of the visit. A good read does not remove it.
- The list is also read when the read of the decision is left out, but not for the read that starts when the field becomes empty.
- After a refused send the page scrolls to the "New" line, which marks the first new message of the visit.
- The form stays off until the next page is open.
- A decision that was closed elsewhere shows its state and opens nothing by itself.
- A draft of a decision that is already closed shows below "Your text was not sent:".
- `tsc --noEmit` does not resolve `#lib/...` (Vite does), so it reports each test that imports it. The project has no type check in its gate; `svelte-check` is not installed.

## 8: Measure the inbox and the decision page in WebKit

- "No control lies in the lowest 53 px" does not count the rows of the inbox: they are links that scroll below the home bar.
- The measurement found three faults, fixed in this task: the connection note stood 16 px (with a home bar 53 px) above the bottom edge of the screen; the form had its free space twice at the end of a page; each project heading had the height of the notch as empty space above it.
- The fix of the heading: its padding is 1rem again, it sticks below the notch, and a fixed strip in the page colour (`.app::before`) covers the area of the notch on all pages. This changes C8 and C9 of the design, which put the inset into the padding of the heading.
- The fix of the form: a negative margin as large as its free space below. This adds to C11.
- Six tests more than C12: the note at the edge (short and long page), the form above the home bar and above the note, the heading below the notch.
- A lost connection is an `error` event with `readyState` 2 in the replaced `EventSource`.

## 9: Document the inbox, the decision page and what the app keeps

- The manual says "request", as the rest of the page does; the quoted texts of the app say "question".
- C13 says "no token" is kept on the device. The manual adds that the login cookie stays there. The cookie holds a random value and a keyed hash of it, not the token.
- The orchestrator changed four sentences after the agent: the names of the buttons, the text of the connection note and the login cookie.

## 10: Rework of review 1: an unreadable answer keeps the draft

- A decision is readable when it has the asked id and a known state; an inbox when it has a number `count` and a list `groups`. The other fields are not checked, because the server is part of the same package.

## 11: Rework of review 1: the warning about a refused storage

- An empty field shows no warning, also when the device refuses to remove the old draft: there is no text to lose.
- The warning goes away with the next write that the device takes, and at the next decision.
