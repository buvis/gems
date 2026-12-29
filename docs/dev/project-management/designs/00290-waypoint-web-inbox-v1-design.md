# Design: Waypoint 5 of 11, web app, inbox and decisions

PRD: `docs/dev/project-management/prds/wip/00290-waypoint-web-inbox-v1.md`. `FE` below stands for
`src/tools/waypoint/adapters/web/frontend`.

## Architecture fit

- The WebUI is an adapter of the waypoint tool. All work is in `FE` and in two documents. The server
  (PRDs 00287 and 00288) needs no change: `GET /api/inbox`, `GET /api/decisions/<id>`, the actions
  `decision_reply` and `decision_dismiss`, and `GET /api/events` exist.
- The rules live in `FE/src/lib` (pure functions and small `svelte/store` stores). A page calls them
  and holds markup and wiring only.
- `FE/src/routes/+layout.svelte` of PRD 00289 shows a page only after the session check. It now also
  holds the one event stream open for the whole time in which the person is logged in, so that a move
  between two pages does not close it. A browser opens about 6 connections to one host.

Facts proven on 2026-12-28:

- `markdown-it` 15.2.2 (MIT, own types) with the options and rules of C5 shows a script tag, an
  `<img onerror>` and a `javascript:` link as text (24 inputs tried in a scratch folder). This
  verifies the library claim of the PRD.
- SvelteKit 3.7.0 calls the `afterNavigate` callbacks after its own scroll step
  (`client.js`, `finish_navigation`), scrolls to the element that the hash of the address names
  (`scroll.js`, `restore_scroll`), and knows the link attribute `data-sveltekit-replacestate`
  (`client/utils.js`).
- The store refuses a reply to a request that is closed with the same sentence as a reply to a changed
  one (`_resolve` in `src/tools/waypoint/adapters/store.py`). So the page must read the decision
  again before it says what happened.
- jsdom 31.3.0 has no `EventSource`, no `visualViewport` and no `scrollIntoView`: the tests stub them.
- The desktop inbox keeps each line break of a question ("Agents write Markdown or plain lines").

## Module placement

New files below `FE/src`: `lib/reads.ts`, `lib/events.ts`, `lib/inbox.ts`, `lib/drafts.ts`, `lib/markdown.ts`,
`lib/age.ts`, `lib/keyboard.ts`, each with its `.test.ts`; `lib/components/InboxGroup.svelte`,
`InboxItem.svelte`, `NewBar.svelte`, `ConnectionNote.svelte`; `routes/page.svelte.test.ts`;
`routes/decision/[id]/+page.ts`, `+page.svelte`, `page.svelte.test.ts`.

`lib/keyboard.ts` and `lib/reads.ts` are not in the PRD's tree: the PRD wants no logic in a page, and the
measurement of the keyboard and the order of the reads are logic.

Edits below `FE`: `e2e/layout.ts`, `package.json`, `package-lock.json` (`markdown-it`), `src/lib/api.ts` and its test,
`src/lib/components/Busy.svelte` and `PageHeader.svelte` with their tests, `src/app.css`,
`src/routes/+layout.svelte` and `layout.svelte.test.ts` (it needs an `EventSource` stub),
`src/routes/+page.svelte`, `e2e/layout.spec.ts`.

Other edits: `docs/source/tools/waypoint.rst`, `CHANGELOG.md`.

## Interfaces & contracts

### C1. API client: `FE/src/lib/api.ts`

Added; the present exports stay as they are. One change in `send`: each request has a limit of 15 seconds
(`signal: AbortSignal.timeout(15_000)` around the call and the read of its body). After it the request
fails as `No connection.` with status null. Without a limit, one dead request would hold the queue of C3a
and the buttons of a page.

```ts
export interface Project {
	id: string; // "none" for items without a project
	repository: string | null;
	branch: string | null;
	name: string | null;
}

export interface Item {
	id: string; // "decision:<id of the decision>"
	kind: 'decision';
	title: string;
	created: number; // milliseconds since 1970
	project: string;
	decision: { id: string; revision: number };
}

export interface Inbox {
	count: number;
	groups: { project: Project; items: Item[] }[];
}

export interface Decision {
	id: string;
	title: string;
	messages: string[]; // the question, then each follow-up
	created: number;
	revision: number;
	state: 'pending' | 'answered' | 'dismissed';
	reply: string | null;
	project: Project;
}

/** The request got a follow-up, or it was closed, after the person read it. */
export class ChangedError extends ApiError {}

export function readInbox(): Promise<Inbox>;                                // GET /api/inbox
export function readDecision(id: string): Promise<Decision>;                // GET /api/decisions/<encoded id>
export function replyToDecision(id: string, revision: number, text: string): Promise<void>;
export function dismissDecision(id: string, revision: number): Promise<void>;
```

- `replyToDecision` and `dismissDecision` call `api.action` with `decision_reply` `{id, revision, text}`
  and `decision_dismiss` `{id, revision}`.
- `ChangedError` is thrown for status 422 with the error text
  `The request changed. Review the latest version before trying again.` and in no other case. A test
  compares this sentence with the constant `CHANGED` in `src/tools/waypoint/domain/decisions.py`.
- The client has no rule for the length of a reply: the server refuses a text that is empty or too
  long, and the page shows that reason.

### C2. Change events: `FE/src/lib/events.ts`

```ts
/** True from the loss of the event stream until it is open again. */
export const lost: Readable<boolean>;

/**
 * Follow the inbox. onChange runs after each change of the inbox and each time the stream opens.
 * The result ends this. All callers share one stream: the first opens it, the last closes it.
 */
export function connect(onChange: () => void): () => void;

/** An action got no answer: do not trust the open stream any more. Does nothing without a caller. */
export function reconnect(): void;
```

- One `new EventSource('/api/events')`. Its event `change` has `{"topics": [...]}`; only one with the
  topic `inbox` runs the callbacks.
- On `open`: the wait goes back to 1 second, `lost` becomes false, and each callback runs. This also
  covers a change between the first read of a page and the start of the stream.
- A caller that joins an open stream gets no call at once. A page reads by itself when it starts.
- On `error`: close the `EventSource` (its own retry has no growing wait), set `lost`, and try again
  after 1, 2, 4, 8, 15, 15, ... seconds.
- A try first asks `GET /api/session` through `api.get`, then opens a new stream. An `EventSource`
  does not tell its status, so without this question a login that ended would show "No connection."
  for ever; with it, the client of PRD 00289 opens the login page, and there are no more tries. Each
  other failure of the question counts as an `error`: `lost` stays true and the next wait follows.
- There is one try at a time. The start of a try stops the timer, closes the stream, and makes an earlier
  try void: after its `await`, and in each callback of its stream, a try first checks that it is still
  the present one. So `reconnect`, a visible document and the timer never lead to two streams.
- An `EventSource` that is not open 10 seconds after its start counts as an `error`, also the first one: a
  host that drops the packets gives neither for a long time. The question about the session has the limit
  of C1.
- `reconnect()` closes the stream, sets `lost`, and starts a try at once. An open stream to a dead host
  gives no `error` for a long time, and the PRD wants the note beside the reason of the failed send. Only
  the actions of C11 call it. A failed read does not: a try leads to a read, and the two would then
  run in a circle without a wait.
- When the document becomes visible again, the stream is closed and opened at once: iOS stops a page in
  the background, and a wait or a dead connection can be left over.
- The end of the last caller closes the stream, stops the timer, makes a running try void and sets
  `lost` to false. The next first caller starts like on the first day: with the wait of 1 second, also after a 401.

### C3. Inbox rules: `FE/src/lib/inbox.ts`

```ts
export type ShownItem = Item & { done: boolean };
export interface ShownGroup { project: Project; items: ShownItem[] }
export interface View {
	groups: ShownGroup[]; // the list on the screen
	fresh: number;        // new items that wait behind the bar
	live: Inbox;          // the last answer of the server
}

/** The still-list rule: the list to show, and the number of new items. */
export function reconcile(shown: ShownGroup[], live: Inbox): { groups: ShownGroup[]; fresh: number };

/** The next pending item of the same project, or null. */
export function nextInProject(shown: ShownGroup[], handledId: string, projectId?: string): ShownItem | null;

export const inbox: Readable<View | null>;     // null: nothing is read yet
export function refresh(): Promise<void>;      // read the inbox and apply the still-list rule
export function showLive(): void;              // the tap on the bar: the list becomes the live one
export function forget(): void;                // a fresh visit: the view becomes null
export function markDone(itemId: string): void; // after an own action
```

`reconcile` (pure; it changes none of its arguments):

- Groups and items keep their order and their number.
- An item that is not in `live` gets `done: true`. An item that is in `live` gets the fields of `live`
  and `done: false`.
- The project record of a group is the one of `live` when `live` has that group.
- `fresh` is the number of items of `live` whose id is not in `shown`, also those of a new group.

`nextInProject`: in the group that holds `handledId`, the first item after it that is not done; when
there is none, the first one before it that is not done; else null. When no group holds `handledId` (the
person opened the decision by its address, and the list was read after the answer), the first item that is
not done in the group with `projectId`; else null.

State:

- `refresh` reads with `readInbox()`. With `null` as view the result is the live list with `done: false`
  everywhere and `fresh: 0`; else `reconcile`. It rejects with the error of the read.
- `refresh` is `oneAtATime` of C3a around the read. An answer that was asked for before a `markDone` or a
  `forget` can be older than the action: it is dropped, and the same run reads again.
- `markDone(id)` takes the item out of `live`, and the group too when it was its last item (else the bar
  would lead to a project without items), sets `live.count` to the number of items that are left, and
  applies `reconcile`. `showLive` with `null` as view does nothing. An item that is not in `live` any more changes no count. With `null` as view
  it only has the effect on a running read.
- The list stays in memory while the person moves between the pages. This is what "Back returns at the
  scroll position" and "the handled item is marked as done" need.
- A **fresh visit** is: the app starts, or it comes back to the screen after 10 minutes or more while
  the inbox page is open. A home screen app is not loaded again on each opening, so without the second
  case the old list would stay for days. After a shorter time the still-list rule holds, so a look at
  another app moves nothing. The 10 minutes are this design's reading of "a fresh visit of the page"; at
  that moment they come before the kept scroll position and the still-list rule. A return to the inbox
  from a decision is never a fresh visit.

### C3a. Order of the reads: `FE/src/lib/reads.ts`

```ts
/**
 * Runs `read` one at a time. The calls during a run share one more run after it, however many come.
 * The promise of a call settles with the first run that starts at or after the call.
 */
export function oneAtATime(read: () => Promise<void>): () => Promise<void>;
```

Each run applies its own answer, so a slow server under many changes still shows something. There is never
more than one read of a kind on the way and one that waits, and each caller waits for two runs at most. A
failed run does not stop the one that waits.

### C4. Drafts: `FE/src/lib/drafts.ts`

```ts
export interface Draft {
	text: string;
	revision: number; // of the question that the text answers
}

/** Keep the draft. An empty text removes it. False when the device does not keep it. */
export function saveDraft(id: string, text: string, revision: number): boolean;
export function loadDraft(id: string): Draft | null; // null: no draft, or one that cannot be read
/** Remove the draft. With `sent`: only when the draft still has this text. */
export function clearDraft(id: string, sent?: string): void;
```

`localStorage`, one key for each decision, `waypoint.draft.<id>`, with the JSON of `Draft`. The revision
is an addition to the PRD's `saveDraft(id, text)`: iOS can drop the page while the person writes, and a
follow-up can come before the page opens again. No function throws: a browser can refuse the storage or
have no room. The page then shows "This device does not keep your text. Send it before you leave." below
the field, and all else works.

### C5. Safe text: `FE/src/lib/markdown.ts`

```ts
/** Markdown as HTML that is safe to put into the page. */
export function renderMarkdown(text: string): string;
```

`markdown-it` 15.2.2 as an exact `devDependencies` entry, like each other package of `FE` (the build
bundles it). One instance:

- `new MarkdownIt({ html: false, linkify: false, breaks: true })`. `breaks`: each line break stays one,
  as in the desktop inbox.
- `validateLink` accepts each address: the rules of the renderer decide, in one place, and they also see
  the empty address, for which `markdown-it` does not ask.
- The rule `link_open`: an address that matches `/^https?:\/\//i` gives the `<a>` with
  `target="_blank"` and `rel="noopener noreferrer"`. Each other address gives the text `[`, and its
  `link_close` gives `](<escaped address>)`; for a link of the form `<address>` they give `&lt;` and
  `&gt;`. So the person can read a path such as `[plan](docs/plan.md)` and code such as
  `handlers[name]()`. A list in the `env` of the call holds the open links, so that `link_close` knows
  its partner.
- The rule `image` gives the escaped plain text of the image's description, or its escaped address when
  the description is empty, for each address. No `<img>` is ever made.

This is the only text that goes through `{@html ...}`. Titles, replies, repository and branch names go
through plain `{...}`.

### C6. Age: `FE/src/lib/age.ts`

```ts
/** "12 min", "3 h" or "2 d". */
export function age(created: number, now: number): string;
/** The time now, new every 30 seconds while something reads it. */
export const now: Readable<number>;
```

Rounded down; under 60 minutes `min`, under 24 hours `h`, else `d`. A time in the future gives `0 min`.

### C7. Keyboard: `FE/src/lib/keyboard.ts`

```ts
/** The height in px that the keyboard of the phone covers at the bottom of the page. */
export const keyboardHeight: Readable<number>;
```

`max(0, round(innerHeight - visualViewport.height - visualViewport.offsetTop))`, measured at the start
and on `resize` and `scroll` of `visualViewport`. 0 while the person has zoomed in
(`scale > 1.01`) and in a browser without `visualViewport`.

### C8. Components

`Busy.svelte` gets one more prop: `kind?: 'main' | 'plain'`, default `main`; its class is
`tap {kind}`. `app.css` gets `.plain`: the size of `.main`, no fill, a border in `--line`, the text in
`--text`.

`PageHeader.svelte`: the Back link gets `data-sveltekit-replacestate`. Without it, the swipe
back of iOS goes from the inbox to the decision that the person just left. With it, the swipe can go
from the inbox to the same inbox once; the app has its own Back control, so that is accepted.

```ts
// InboxGroup.svelte
{ group: ShownGroup }
// InboxItem.svelte
{ item: ShownItem }
// NewBar.svelte
{ count: number; onclick: () => void }
// ConnectionNote.svelte: no props
```

- `InboxGroup`: `<section id="project-<project id>">` with an `<h2>` that is sticky at the top of the
  screen and has the background of the page: "repository (branch)", the repository alone without a
  branch, "No project" without a repository; one line with an ellipsis. Then a `<ul>` with one
  `InboxItem` in each `<li>`, keyed by the item id.
- `InboxItem`: a line with "Decision" and the age, then the title as plain text. Pending: one
  `<a class="tap">` to `/decision/<encoded id of the decision>`. Done: a `<div>` of the same size with
  "Done" in place of the age, in `--muted`, and no link.
- `NewBar`: `<button class="tap">` with "<count> new". It sticks to the bottom of the screen at
  `calc(var(--bottom) + 0.5rem)`, after the list in the document, so that it moves no item.
- `ConnectionNote`: `<p class="connection-note" role="status">No connection. Trying again.</p>` while
  `lost` is true, else nothing. It sticks to the bottom of the screen with the height
  `calc(2.5rem + var(--covered))` and the padding `var(--covered)` below its text.
- `app.css`, on `:root`: `--keyboard: 0px` (the layout sets it, C9);
  `--covered: max(env(safe-area-inset-bottom), var(--keyboard))`, the part of the screen that the home
  bar or the keyboard covers; `--bottom: var(--covered)`, and with `:root:has(.connection-note)`
  `calc(2.5rem + var(--covered))`. All that sticks to the bottom keeps `--bottom` free, so no control lies
  under the home bar, the keyboard or the note, and the note is above the keyboard.

### C9. Layout: `FE/src/routes/+layout.svelte`

- In the phase `in`, an effect calls `connect(() => {})` and its end closes it. Comment: the layout
  holds the stream open while the person moves between pages. The login page and the failed check hold
  no stream.
- `<ConnectionNote />` after `<main>`, in the phase `in` and not on the login page.
- An effect writes `keyboardHeight` of C7 to `--keyboard` of the root element in px
  (`document.documentElement.style.setProperty`).

### C10. Inbox page: `FE/src/routes/+page.svelte`

| State | Shows |
|---|---|
| view is null, no error | `<p role="status">Loading...</p>` |
| view is null, error | the reason with `role="alert"`, and `<Busy run={read}>Try again</Busy>` in `.bottom` |
| view | one `InboxGroup` for each group; below the list "Nothing needs you." when `live.count` is 0; `NewBar` when `fresh` is above 0 |

- The title of the page and of the document has the count of the live list: "Inbox (3)", and "Inbox"
  for 0 or before the first answer.
- `read()` calls `refresh()`. A rejection sets the reason, a success clears it. It runs when the page starts and as the callback of `connect`.
- A failed read with a list on the screen: the list stays, and the reason stands at the bottom above
  `NewBar`, except while `lost` is true (the note already says it).
- When the document is hidden, the page keeps the time. When it is visible again after 10 minutes or
  more, the page calls `forget()`, scrolls to the top and calls `read()` itself, so that a failure shows
  its reason and "Try again" also without a stream.
- A tap on the bar calls `showLive()`.
- Scroll position: `beforeNavigate` keeps `scrollY` in a variable of the module, and `afterNavigate`
  scrolls back to it, unless the address has a hash (C11 uses it to name a project).

### C11. Decision page: `FE/src/routes/decision/[id]/`

`+page.ts`: `load` returns `{ id: params.id }` and reads nothing. A read in `load` would run while the
address is still the old one, and a 401 would then keep the wrong page for after the login.

SvelteKit keeps the component when only the id changes, so an effect starts each visit with empty
state, and the end of a visit makes its running reads and its flow void. The effect reads `data.id` and
nothing else: all other work runs in `untrack`, else each key press would start a new visit.

Each visit has its own record `{ id, over: false }`. The end of the visit sets `over`. All code after an
`await` (a read, a send, the read after a refused send, their errors) first looks at the record of the
visit in which it started, and stops when that is over. So a late answer for one decision never changes
the page of another one. Only `clearDraft(id, sent)` and `markDone` with the id of the record run in each
case: the server has the answer. `sent` is the text of the field at the time of the send, so a newer text
that the person wrote meanwhile in a second visit of the same decision stays.

Shows:

- `<PageHeader back="/" title place>`: the title of the decision ("Decision" before it is read), and as
  place the repository and the branch, or "No project". The document title is "<title> - Waypoint".
- Before the first answer "Loading...". When that read fails: the reason, and "Try again".
- The age. Then one block for each message, `{@html renderMarkdown(message)}`. The line "New" stands
  above the first message that is new to the person (see "New messages").
- Pending: a form with the background of the page that sticks to the bottom of the screen, with the
  padding below `max(0.5rem, var(--bottom))`: the label "Your reply", a `<textarea class="tap">` of two
  lines that grows to 8rem, the notice, the error, and the buttons Dismiss (`kind="plain"`) and Reply
  (`type="submit"`). `method="post"`, so that no text gets into the address.
- Not pending: "Answered." with the recorded reply as plain text, or "Dismissed.", and no field. When
  the field held a text that, trimmed, differs from the recorded reply (the server trims it), it stands below "Your text was not sent:",
  so that the person can copy it.

Reads:

- When the visit starts, and as the callback of `connect`. A read by the callback is left out, and its
  answer is dropped, when the decision is on the screen and the field has a text: the question does not
  change under a person who writes. The send then finds the change (next list). With an empty field, a
  follow-up shows by itself; when the field becomes empty after a read was left out, the page reads.
- The read after a refused send (step 4) is not left out: from the refusal until this read ends, the rule
  above does not apply. `oneAtATime` gives step 4 the result of a read that started after the refusal.
- The visit also calls `refresh()` of C3 at the same moments, so that the next item is one that still
  waits. Its failure has no message: the list only serves the flow.
- A decision that is seen as not pending: `clearDraft(id)`.
- The reads of one visit go through its own `oneAtATime` of C3a.
- A later read that fails while the decision is on the screen: the decision stays, and the reason stands
  in the place of the error, except while `lost` is true.

New messages: `append` adds one message and one to the revision, so `messages.length` is the revision
and `messages[n]` is the first message after revision `n`. When a read brings a higher revision than
the one on the screen, or when the visit starts with a draft of a lower revision, the page marks the
first new message with "New" and shows a notice in the form, beside the buttons, until the visit ends
or an action succeeds. With further follow-ups the mark stays at the first one. The notice is "The agent
added to its question.", or the longer one of step 4 after a refused action. So a reply never goes to a
text that came without a sign.

Actions (Reply and Dismiss run the same function; a `<fieldset disabled>` holds the field and both
buttons while one runs):

1. Dismiss first asks `confirm('Dismiss this question? The agent gets no answer.')`. No: nothing
   happens.
2. Send with the revision that is on the screen.
3. Success: `clearDraft(id, sent)`, `markDone('decision:' + id)`. When the person has left the page
   meanwhile, stop here: the app opens nothing by itself. Else,
   when the view of the inbox is null, wait for one `refresh()` (its failure changes nothing). Then
   `goto(address, { replace: true })`, where the address is `/decision/<id>` of
   `nextInProject(groups, 'decision:' + id, <project id of the decision>)`, or `/#project-<project id>` when that is null.
   SvelteKit then scrolls to the section with this id. When the list never held the project, there is no
   such section, and the inbox shows from its top.
4. `ChangedError`: read the decision again. Still pending: show it, scroll its first new message into
   view, and show the notice "The agent added to its question. Read it, then send again." (for Dismiss: "The
   agent added to its question. Read it, then dismiss again."). Closed: show its state. The text stays
   in both cases. When this read fails: its reason.
5. Another error: its reason with `role="alert"`. The text stays, in the field and on the device. With the
   status null (no answer) also `reconnect()`, so that the note about the connection shows.

The field calls `saveDraft(id, text, <revision on the screen>)` on each `input`. A visit starts with `loadDraft(id)`.

### C12. Layout test: `FE/e2e/layout.spec.ts`

- Before each case, `page.addInitScript` replaces `EventSource` by one that opens and stays open, or by
  one that fails for a case with `connection: 'lost'`.
- The case `first page` becomes `empty inbox` (the page now reads `/api/inbox`). New cases:
  `inbox with a long title` (120 characters without a space, and a branch name of 100), `decision with
  a long word and a long code line` (a word of 120, a code line of 300, 4 controls), `answered
  decision` (1 control), and `decision without a connection` (the same 4 controls, none covered by the
  note). Each has the two tests of PRD 00289 at each width.
- `checkLayout(page, path, ...texts)` waits for each of its texts, so that the last case is measured with
  the form and the note on the screen. Its present measurement `blocked` finds a control that the note
  covers: it asks for the element at four points of each control.
- The test `the page keeps clear of the notch and the home bar` also opens the long decision and an
  inbox with 30 items and one new item, at the top of the page: with the replaced insets, no control lies
  in the lowest 53 px.

### C13. Documents

- `waypoint.rst`: the text that says that the app shows no decisions and the warning about "Nothing
  needs you." go. New section "Answer from the phone": the inbox, what "Done" and "2 new" mean, reply
  and dismiss, the changed request, what happens after an answer, the lost connection, and what the app
  keeps on the device (the draft of each reply in the storage of the browser, until it is sent or the
  decision is seen as closed; no token).
- `CHANGELOG.md`, `[Unreleased]`, Added: the present line of the web app loses "it does not show the
  decisions yet" and its "empty first page"; one new line for the inbox and the decision page.

## Data flow

1. The layout checks the session, then opens the stream. The inbox page reads `/api/inbox` and shows it
   as it is.
2. A change on the server: the event `change`, a new read, `reconcile`. Items change in place, new ones
   are counted in the bar.
3. A tap on an item opens `/decision/<id>`. The page reads the decision and the kept draft.
4. Reply: `POST /api/actions/decision_reply` with the revision on the screen. 200: the draft goes, the
   item is marked, and the app opens the next item of the project or the inbox at that project.
5. A follow-up came while the person wrote: 422, a new read, the notice; the next send has the new
   revision.
6. The answer of the server got lost after it stored the reply: the reason shows and the text stays. The
   next send gets 422, the new read shows "Answered." with the reply.
7. The login ended: each call and each try of the stream opens the login page with the present page as
   `next`; the draft is still on the device.

## Reuse inventory

- `FE/src/lib/api.ts` (`api.get`, `api.action`, `ApiError`), `Busy`, `PageHeader`, the tap rule in
  `touch-targets.ts` (it reads each new `.svelte` file by itself), `checkLayout` in `e2e/layout.ts`:
  used as they are, except the two props of C8.
- `src/tools/bim/commands/serve/frontend/src/lib/sse.ts`: an `EventSource` wrapper. Not reused: tools
  do not import each other, and it has no lost state and no growing wait.
- `src/tools/postup/adapters/web/frontend/src/lib/done.js`: `localStorage` with an own key. Same idea,
  other tool.
- `src/tools/bim/.../MarkdownEditor.svelte` uses `marked` with no filter: the fault that the discovery
  tells us not to copy.
- Age text: nothing found, greps tried: `ago`, `age`, `humanize`, `relative`, `timeAgo`, `formatAge` in
  `src`. `Intl.RelativeTimeFormat` gives "12 min. ago", not the text of the PRD.
- Keyboard: nothing found, grep tried: `visualViewport`.

## Alternatives considered

1. **Smallest diff: each page opens its own `EventSource`, with the browser's own retry, and the list
   lives in the page.** Rejected. The list and its scroll position are lost on each move, the stream
   opens again on each page, and the browser does not try again after an answer that is not 200.
2. **Chosen: one shared stream and one inbox store in `lib`, pages with wiring only.** About 100 lines
   more. They buy the still list across pages, the marks of handled items, and one place for the note.
3. **The layout reads all data and gives it to the pages through the context.** Rejected: more plumbing,
   and each page test then needs the layout.

Smaller choices: `confirm()` and not an own dialog (native, holds the focus, and a double tap on
Dismiss cannot pass it). A hash address for "the inbox at this project" and not a variable (SvelteKit
already scrolls to it). The page of a decision stays still while the field has a text: showing the
follow-up live would make the revision check useless, because the app would send the new revision for a
question that the person has not read.

## Risks & edge cases

- **Rollback**: the change adds no data and no state on the server. The previous version of the package
  brings back the shell. Drafts stay in the browser as unused keys.
- **Owner and observability**: the person runs the server alone. Each failure of a read or an action has
  a text in the app; the server logs its side.
- **The keyboard of iOS covers the field**: C7 is the usual formula and no test here has a device. The
  PRD puts this first in the person's first run on the phone.
- **A draft for a decision that was answered elsewhere and is never opened again** stays on the device.
  The inbox does not remove drafts: an empty answer of a server with another store would delete texts
  that the person still needs.
- **The first read runs twice** (page start and `open` of the stream). It closes the gap between the
  two; the answers are small.
- **Links inside a question** are running text and not controls, so the 44 px rule does not cover them.
- **An answer that never comes**: the request ends after 15 seconds (C1). The server can have stored the
  reply all the same: data flow 6 covers it.
- **Drafts have no backup, accepted.** A draft is text on its way to the server and not a record: the
  record is the reply in the store of the server, which keeps its own rules. The PRD names `localStorage`
  as its place. A second copy in the same browser goes away together with the first one, and a copy on the
  server is a new feature. The worst loss is all replies that the person began and did not send, when the
  data of the site is deleted in the browser. The person sees the empty fields, and the questions still
  wait.
- **5 seconds from a change to the screen**: the server looks each second, and a read of the local store
  takes milliseconds. A server that needs seconds for one read misses it; to cancel the slow read would
  only make the wait longer.
- **Zoomed in with the keyboard open**: the form then stays at the bottom of the page and not above the
  keyboard. The person can still move the page to it. It is part of the first run on the phone.
- **Next change, PRD 00296**: more kinds of items (`InboxItem` gets a branch for each kind, `Item`
  becomes a union), more topics (`connect` filters on `inbox` in one line, a topic argument fits), and
  tabs at the bottom (they join `--bottom`). `nextInProject` counts items of each kind
  already.

## Test strategy outline

- `inbox.test.ts`: the six tests of the PRD; plus an order kept over groups, a new group counted, an
  argument not changed, the next item before the handled one, a read that is
  older than `markDone`, `showLive`, `forget`, a handled item that no group holds.
- `reads.test.ts`: ten calls during a run give one more run; a caller settles although more calls come; an
  error reaches the callers of its run only and does not stop the next one.
- `markdown.test.ts`, `drafts.test.ts`, `age.test.ts`: the six tests of the PRD, the hostile inputs of
  the trial and `[x]()` (each result is also put into a DOM and searched for `script`, `img` and `on*`), an empty
  draft, a storage that refuses and one with broken JSON, the borders 59/60 minutes and 23/24 hours, the 30 second step.
- `keyboard.test.ts`: a stubbed viewport that shrinks, moves, and is zoomed.
- `api.test.ts`, `events.test.ts`: the four tests of the PRD; the sentence of the Python constant; the
  waits 1, 2, 4, 8, 15, 15 with fake timers; one stream for two callers; no try after the last caller
  left; a login that ended opens the login page; a new stream when the document becomes visible; a
  request that ends at its limit; a send without an answer while the stream is open shows the note;
  three failed questions about the session, then an open stream; `reconnect` and a visible document during
  a try and during a wait give one stream.
- `page.svelte.test.ts`: the five tests of the PRD ("lost_connection_shows_note" renders the layout with
  the page in it); plus done items without a link, the count, a failed read with and without a list,
  the scroll position after Back, a return after a short and after a long time.
- `decision/[id]/page.svelte.test.ts`: the eight tests of the PRD; plus a double press, a person who
  leaves while the send runs (success, changed request and failure, each with the next decision open), a closed request with an unsent text, a kept draft after a new render, a
  follow-up with an empty field (it shows with "New" and the notice) and with a text, a draft of an older
  revision, two follow-ups at once, an unsent text that differs only by a space, no read for a key press,
  the second decision in the same component, a newer text of a second visit after a late success, a refused
  send during a read of the callback.
- `layout.svelte.test.ts`: one stream while logged in, none on the login page, the note.
- `e2e/layout.spec.ts` in WebKit, in CI and in the sandbox. Then a run of the built app against a real
  `waypoint serve` with a scratch store: two projects, reply, follow-up while writing, server stopped.

## Review log

dispatch 1 (claude): cardinal-sin 0, blocker 3, non-blocker 8, question 1

- Blockers of dispatch 1, all fixed: a follow-up or an old draft without a sign (C4, C11 "New messages"),
  `forget` without a defined effect (C3, C10), controls under the home bar (C8 `--bottom`, C11, C12).
- Non-blockers fixed in the same edit: the trimmed reply, `[x]()`, the result of a void read, `markDone` on
  a null view, a limit for each try, `untrack`, the texts of `checkLayout`. Question answered in C11 "Reads".
- Non-blocker, accepted: the swipe back can go from the inbox to the same inbox once (C8 says it).

dispatch 2 (codex): cardinal-sin 2, blocker 4, non-blocker 3, question 1

- Cardinal sin "reads without a limit": fixed, one read at a time and a limit for each request (C1, C3a).
- Cardinal sin "drafts without a backup": closed by a recorded acceptance with its reason ("Risks").
- Blockers of dispatch 2, all fixed: one record for each draft and a storage that refuses (C4), a direct
  visit without the handled item in the list (C3 `nextInProject`, C11 step 3), a late answer for another
  decision (C11, the record of a visit), the note after a failed send (C2 `reconnect`, C11 step 5).
- Non-blockers: a late 401 of a try that is over still opens the login page, which is right because the
  login has ended; zoom together with the keyboard (Risks); a control below the note is already found by
  `blocked` (C12). Question: the 10 minutes are recorded as this design's reading (C3).

dispatch 3 (codex): cardinal-sin 2, blocker 5, non-blocker 5, question 0

- Cardinal sins of dispatch 3, both fixed: a caller waits for two reads at most (C3a); the accepted loss of
  drafts names all of them ("Risks").
- Blockers of dispatch 3: fixed are the failed question about the session and the overlapping tries (C2),
  the newer draft (C4 `clearDraft`, C11), the read after a refused send (C11 "Reads"). Rejected is the
  limit of 5 seconds for a slow read, with the reason in "Risks".
- Non-blockers fixed in the same edit: the description of each image (C5), a read that was left out
  (C11), the note above the keyboard (C8). Recorded: `loadDraft` does not tell a refused storage from no
  draft; a 401 to a question from before a new login opens the login page once more.
- Open cardinal sins and blockers after dispatch 3: none.
