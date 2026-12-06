# Changelog

Versioning is `MAJOR.MINOR.PATCH`. While Ledgerline is a personal tool still
gaining features it stays in the `0.x` line; `1.0.0` marks the first release
intended to hand to someone else. The running version is shown in the app
header and under **Help → About**, so a downloaded copy always identifies
itself.

## 2.2.0 — split transactions, notes, category trends, learned rules, and Clippy Doug

- **Bank-reported balance tracking & optional auto-sync (`finfore/store.py`, `scripts/plaid_broker.py`, `finfore/bank_feed.py`, `finfore/ui/bank_pilot.py`, `finfore/account_view.py`, `finfore/ui/accounts.py`).**
  Adds the `bank_balances` table and requests `/accounts/get` during Plaid syncs so **Accounts → Balances** reports bank sync freshness (`Synced today`, etc.) and compares Doug's posted balance against Plaid's reported current/available balances without altering posted anchors by default. `UpdateBalanceDialog` adds a one-click **Use bank balance** fill button and an opt-in per-account `auto_sync_balance:{account_id}` setting that records bank balances as snapshots during sync (handling credit-card sign conversion cleanly).
- **Automatic linked bank ledger startup on Windows (`run.py`).**
  Adds **File → Open linked bank ledger on startup** (persisted via `QSettings`) when `wsl.json` is configured, launching straight into `--plaid-wsl` when no explicit `--db` or pilot flag is passed, along with **File → Open local ledger…** inside the linked window.
- **Goal-to-account allocation empty-state signpost (`finfore/ui/goals_page.py`).**
  Displays a **Goal allocation by bank account** card listing cash accounts ready for allocation until the first savings goal exists, replacing silent omission of `GoalFundingMap`.
- **Multi-category transaction splits & searchable notes (`finfore/store.py`, `finfore/categorize.py`, `finfore/recurrence.py`, `finfore/bank_feed.py`, `finfore/ui/split_dialog.py`, `finfore/ui/transactions.py`).**
  Migrates `transactions` with `note TEXT NOT NULL DEFAULT ''` and adds the `transaction_splits` table. `personal_transactions(tx, expand_splits=True)` expands split rows idempotently for all spending analytics, budgets, reports, and forecasts while keeping the bank ledger untouched (`recurrence.detect` passes `expand_splits=False`, and `bank_feed.py` protects split transactions alongside reimbursements and goal activity). `TransactionsPage` supports searching notes/splits, filtering by split categories, inline note & split dialogs, and full `Ctrl+Z` undo.
- **Learned category rules manager (`finfore/store.py`, `finfore/ui/rules_dialog.py`, `finfore/ui/transactions.py`, `finfore/ui/main_window.py`).**
  Adds `Store.learned_rule_rows()`, `set_learned_rule()`, `forget_learned_rule()`, and `apply_learned_rule()` (skipping split rows and preserving reviewed rows unless opted in) behind `LearnedRulesDialog`, reachable from **Edit → Learned category rules…** and **Transactions → Tools**.
- **CSV ledger export (`finfore/export.py`, `finfore/ui/main_window.py`).**
  Adds **File → Export transactions to CSV…**, atomically writing a UTF-8-BOM spreadsheet with account names, categories, notes, reimbursements, and expanded split rows.
- **Multi-month category trends & year-over-year spending comparisons (`finfore/insights.py`, `finfore/ui/spending_charts.py`).**
  Adds `category_monthly_trend()` and `period_spending_comparison()` (`yoy` exact matching calendar months, `quarter`, `month`) plus two collapsible cards on **Home → Spending**: a 6/12/24-month category trend bar chart with average line and hover readout, and a color-coded comparison table sorted by largest dollar swing.
- **Clippy Orangutan Doug & harmless Easter eggs (`finfore/ui/doug_clippy.py`, `finfore/ui/doug_says.py`, `finfore/ui/main_window.py`, `finfore/ui/forecast_page.py`, `finfore/ui/transactions.py`, `finfore/ui/review_dialog.py`).**
  Adds opt-in **View → Doug assistant** (animated `QPainter` cartoon orangutan wearing thick spectacles with blinking, cursor-tracking eyes, draggable positioning, page-aware quips, and Dark/Light theme support), restores the version-click *Doug says* quote deck, and adds falling cartoon bananas (`BananaRainOverlay`), triple-click Net Worth in Cavendish bananas, 5-click Casino Mode toggle, Doug's 2024 `$7.00` model dialog, and Inbox Zero / serial Undo quips.
- **Tests (`tests/test_improvements.py`, `tests/test_usability.py`, `tests/test_account_view.py`, `tests/test_bank_feed.py`).**
  Verified across 257 unit, integration, appearance, and UI usability tests.

## 2.1.0 — net worth history, spending periods, and what-if events

- Show a Qt splash screen before importing the ledger and main window. Defer
  Overview's 90-day forecast until the outlook is opened. Keep the history chart,
  reconciliation notices, and balance breakdown together.
- Apply the selected calendar-month window to spending composition, scoring,
  suggestions, and transaction detail. Exclude the current partial month and
  retain the existing recency weighting. The donut can display expenses in a
  period without income. Save the window choice in app preferences.
- Keep the monthly budget equation and result visible during editing. Show a
  shortfall even before a Goals allowance is chosen, and count the missing
  monthly amounts when a budget is entered manually.
- Open Forecast's event editor first. Report the recurring schedule source,
  available spending history, and applied budget and Goals settings from the
  forecast result. The bank sync tooltip also explains when posted purchases
  become available in the ledger.
- Store custom graph line colors in app preferences and apply them to the
  corresponding plot lines, bands, legends, and history readouts across themes.

## 2.0.0 — automatic bank syncing, loan activity tracking, and category dropdown stability

- **Plaid bank syncing (`finfore/bank_feed.py`, `finfore/ui/bank_pilot.py`, `finfore/ui/bank_review.py`, `scripts/plaid_*.py`).** Adds cursor-based transaction sync, CSV overlap matching and review staging (**File → Review bank changes…**), undoable review decisions, login renewal, and account mapping for USD checking, savings, CD, money market, credit card, and loan accounts.
- **Direct per-computer family setup (`.fwdinvite`, `scripts/plaid_direct.py`).** Windows installer registers `.fwdinvite` files; opening a direct setup file encrypts credentials and exchanged bank tokens per OS user (Windows DPAPI on Windows, owner-only Fernet on POSIX). Sandbox setup opens a separate test ledger; Production setup syncs directly into the normal ledger on launch and every 30 minutes. Also supports invitation-only family host testing (`scripts/plaid_family.py`) and Windows snapshots of an existing WSL bank ledger (`scripts/plaid_windows.py`).
- **Loan balance and activity history (`finfore/history.py`, `finfore/ui/dashboard.py`).** Applies posted USD loan activity on its posted date, spreads remaining balance deltas between recorded observations, and marks posted loan activity on the Dashboard chart.
- **Category dropdown bounds and crash fixes (`finfore/ui/theme.py`, `finfore/ui/widgets.py`, `finfore/ui/transactions.py`, `finfore/ui/review_dialog.py`, `finfore/ui/merchant_review.py`, `finfore/ui/input_behavior.py`, `run.py`).** Switches combo popups to scrollable lists (`combobox-popup: 0`) clamped inside window/screen bounds (`BoundedComboBox`), reuses live row editors across categorization refreshes, hardens global event-filter teardown, and disposes of `MainWindow` cleanly before `QApplication` exit.
- **Adaptive window sizing (`finfore/ui/main_window.py`).** Sizes initial and minimum window dimensions against the screen's available work area and compacts the sidebar on narrower widths.

## 1.22.0 — five places, a first day that leads, and a light theme

The navigation reorganisation and a series of design passes (distill, clarify,
onboard, harden, polish, extract, colorize), each checked at the window's
smallest size, and from this release in both themes. The full suite is 633
tests; `tests/test_core.py` passes.

- Delete a goal activity entry. Goal activity has **Delete activity…** for the
  selected entry (confirmed, undoable). `funding.delete_activity` reverses the
  entry's effect on Still saved and Purchases and refuses when later activity
  depends on it (any account location, the unlocated remainder, saved or spent
  would go below zero). Each activity is now explained in one sentence under its
  name (and as its tooltip) from `funding.ACTION_HELP`, instead of a paragraph
  further down, and the dialog writes dates the app's way. Tests in
  `tests/test_goal_activity_delete.py`.
- Add the user manual. **Help → User manual (PDF)** opens
  `docs/manual/financing_with_doug_manual.pdf` (revision 1.9, 71 pages: setup,
  task chapters, worked examples, the calculation methods, troubleshooting and
  maintenance) in the system's PDF reader; `finfore/ui/manual.py` finds it in a
  source checkout and in a frozen build, and says where the file is if no reader
  opens. Its worked examples are regenerated from Doug's own calculations on
  temporary fictional databases (`make` in `docs/manual`), with the version,
  commit and SHA-256 of every inspected source file recorded in
  `generated/provenance.json`. `packaging/doug.spec` bundles the PDF and stops if
  it is missing, so rebuild it before packaging a changed edition.
- Rewrite the Track record video (`assets/progress.mp4`,
  `scripts/video/progress.py`) for a nontechnical adult and keep it under two
  minutes: one question per scene, an example, and time to read a plain
  explanation. It drops the permutation-test and bootstrap mechanics, explains a
  checkpoint as a saved record of balances, score and forecast, and says the
  minimum of four complete weeks on each side.
- Add a light theme (colorize). **View → Appearance** offers Dark (still the
  default), Light and Match my computer, and the choice is remembered. Light is the
  same instrument in daylight ("Cool Daylight"): a cool off-white page, white cards,
  slate text, and the five data hues darkened to read at 4.5:1 or better on white,
  each keeping its one job. The switch repaints the open window in place, so the
  page, an open drawer, typed text and the scroll position all stay. Every text pair
  is checked at 4.5:1 and every edge at 3:1 in both themes. The View menu also
  carries the Simple / Everything choice. Along the way: the today cell on the
  calendar and the highlighted item in drop-down lists keep ordinary text instead of
  the white meant for the strong selection green; the possible-spending-change cards
  no longer draw a box around each label inside them; and the forecast's comparison
  line is called "dashed" rather than "white dashed", which was only true in the dark.
  A checkbox whose caption wraps (such as "Re-estimate paydays and bills too") is no
  longer squeezed three pixels shorter than its own box under the app stylesheet.
- Polish both themes. The possible-spending-change entries are one list parted by
  hairlines instead of a card inside a card. Number fields' steppers sit inside the
  rounded edge, are marked with the way they go and light up on hover; they were a
  blank slab over the corner. A date with a calendar is drawn like a drop-down list.
  The import dialog keeps its rows together at the top before a file is chosen,
  instead of spreading them down the window.
- Put every colour in one place (extract), the groundwork for a light theme.
  `theme.py` now holds a `Palette` with a named role for each colour the app uses,
  including the sixteen hover, pressed and wash shades that were written straight
  into the stylesheet; the stylesheet, Qt's palette and the chart defaults are all
  built from it, and `apply(app, palette)` takes a different one. The stylesheet
  it produces for the dark theme is byte-for-byte the one before. The screens no
  longer write any hex value of their own (the comparison line, two goal colours,
  the spending-donut colours and five grey captions now come from the palette), and
  the headline style is one `QLabel#headline` rule instead of nine inline copies.
  Nothing looks different.
- Keep the product's own rules where the second critique found them broken
  (clarify). Reset all data and Delete pattern now ask with named buttons ("Delete
  everything" / "Keep my data", "Delete pattern" / "Keep it") and Keep is what Enter
  and Esc do; they were bare Yes/No boxes that defaulted to Yes. Needs a look says
  "need a look" on every row instead of three verbs. Dates read one way everywhere
  ("Oct 20, 2026", or "Tue, Oct 20" in the calendar list) instead of five, ISO dates
  included. With no allowance chosen, Monthly budget says what it leaves ("$796.56 /
  month available for goals and extra debt") instead of "$0.00 left unassigned"
  measured against its own figure, and names the different amount Goals plans with
  until one is chosen. The spending donut's legend says its percentages are shares
  of spending (the score beside it speaks in shares of income). Forecast's high-risk
  headline and Track record's "Outside the range" are amber, like every other
  "look closer", instead of coral and violet.
- Let Forecast lead with its answer in Simple view (distill). The page used to open
  on about seventeen controls to the left of a one-line verdict. It now opens on
  the verdict and the cash chart at full width, with one **Try a change** button
  that opens the controls (and **Hide changes** that closes them); Home's "See
  what could change this" opens them directly. In the drawer the Refresh forecast
  button is gone, since changes apply as they are made, only the three biggest
  spending categories are offered (any other one that is set away from 100% stays
  visible), and the chart omits the $1,000 starter buffer line, whose label sat on
  top of the $0 label on a short chart. Everything view is unchanged. "Review
  recurring patterns" on the forecast history card now says "Review detected bills
  and pay", and the two copies of the add-account command are one.
- Smooth the first account and the first import (onboard, second pass). Every
  "Add an account" (Home's first step, the empty-page cards, the Monthly budget
  button, and header Import CSV… when there is no account) now opens the dialog
  directly; they used to go to Accounts, which had another "Add your first account"
  button. The balance field says under itself that digits fill in from the cents
  (type 320000 for $3,200.00, or paste $3,200.00). The import dialog opens on
  "What Doug read": the number of transactions, their dates, money out and in, and
  the first three rows as they will be saved, with a warning when nearly every row
  reads as money in (a common bank layout). The separator, date order, amount signs
  and column choices moved behind "Adjust how the file is read", which opens by
  itself when a file cannot be read, and the dialog says an import can be undone
  with Ctrl+Z. With one account on Home the figures lead and the next step sits
  under them instead of floating mid-page; the keyboard starts on the step to
  take; and the demo banner has a Return to my own data button.
- Make the keyboard reach everything and stop headlines outrunning their data
  (harden). Tab from the sidebar no longer gets stuck on Accounts and Forecast in
  Simple view (their hidden tab bars had left a stop in the Tab order), and Tab now
  leaves the Calendar, Detected bills, Track record and Monthly budget tables
  instead of walking their cells for ever. Sliders, tabs and chosen View/range
  buttons show where focus is; charts and page scroll areas are no longer
  invisible Tab stops; amount fields that cannot be edited look disabled; and the
  calendar arrows, tables and chart pickers have names a screen reader can read.
  Home and Forecast now say "Too early to say where your cash is headed" with
  under four weeks of statements (bad news is never held back), and "Going by
  older statements" with "Based on statements through Jul 17 · 92 days ago" when
  the newest transaction is over a month old; demos, which are fictional and
  fixed, are exempt. Track record draws the balance after the last transaction
  dashed and says it is carried forward, and a flat line no longer prints the same
  axis label down its side.
- On Home the chart now comes before Needs a look, which moved to the bottom so the
  graph leads. The Monthly cash flow chart's vertical axis is locked, so only time
  moves. The Calendar rings today, whichever day is selected.
- Final polish across the program, checked at the smallest window (980 by 620)
  in both views. The Spending donut's legend is no longer cut off (the card keeps
  room for it). The Calendar drops its empty "Choose an account" balance card, shows
  In, Out and Balance without a sideways scrollbar by letting the Account column
  give way on a narrow table (the item's tooltip names the account), and says what
  its short headers mean when pointed at. The Forecast data quality line is one
  tidy line again: the page was sizing it as if it were a stacked card, which
  made it twice as tall as its text. Clear checkpoints and Delete goal are
  compact danger buttons matching the buttons beside them. The result line of
  each page (Home's verdict, Spending, Monthly budget, Forecast) is one size, and
  the Forecast first-run title matches Home's. The first-run video button reads
  Watch the video, as in the Explain menu.
- Make the first day easier to follow (onboard). Spending, the calendar and
  Detected bills & pay no longer open as a ghost donut, an empty month and an
  empty table on a new database: each says what it will hold and shows one button
  for the next step (Add an account, then Import a CSV…, then look again), with
  Explore with a demo first beside it. The sidebar dims Bills & payday and Forecast,
  in italics, until statements exist, and says why when pointed at. The header's
  Import CSV… with no account now goes to Accounts instead of stopping at a
  message, and the first import ends on Home, where the answer is. The Monthly
  budget tab says once that it is waiting for a complete month (and offers Add an
  account or Import a CSV…), and Review under Needs a look explains why those
  transactions are flagged. Messages that still sent people to "Recurring
  patterns" now say Detected bills & pay.
- Say each thing once, in one word (clarify). Home's saved-from-income card now
  uses the same typical-month figures as the Spending score and the Goals
  allowance, so Home and Spending both say 22% where Home used to say 33% from
  the raw last 90 days; the card names its basis ("A typical month") and falls
  back to the last 90 days, labelled as such, until a complete month exists. The
  header's one Simple view / Everything button, which read as an action named
  after the state it was in, is a two-part View switch with the current view lit.
  Spending groups are Needs, Wants, Giving and Uncategorized on every screen (not
  Essential, Frivolous, Necessities or Unknown), and the donut's second slice
  reads "Other wants" beside Subscriptions so its figures add up to the wants in
  the score. Goals calls its rows goals (columns Goal and Type: Loan payoff,
  Savings goal, Cash milestone, Net worth milestone; Edit goal…; Goal amount),
  keeping "target" for target dates. Plain wording replaces Closing posted
  balance (Balance at end of day), "can be overdrawn" (Allow this account to go
  below $0), the Off the map status (Outside the range) and P50 in chart legends
  (middle outcome). Detected bills & pay, Months & exclusions and Inspect income
  & spending transactions… showed no ampersand and claimed Alt+Space as a
  shortcut; they now display it and claim nothing. British spellings in the
  interface are American.
- Take clutter off the screen without taking anything away (distill). Home now
  shows one chart; Monthly cash flow and Spending by category moved, still
  folded, to the bottom of the Spending tab, and a category bar still opens that
  category's transactions. Forecast and Track record each keep one **Explain**
  menu (the video, the written explanation, and on Track record what a
  checkpoint is) in place of two or three separate buttons. The Forecast data
  quality card is a single line that turns into an amber strip only when
  something needs review; the detail is in its tooltip and the Review data
  dialog. The header no longer carries a tagline. In Simple view the Goals table
  hides its Kind and Total columns and the split-the-money choice unless a
  non-default split is in use. An opened Monthly cash flow card no longer
  squeezes its chart away, and the data quality warning's text no longer sits
  against its border.
- Fix the missing date axis on every chart. The Reset axes strip made each chart's
  viewport 30px shorter than the plot drawn into it, so the bottom edge, the date
  axis included, fell outside the visible area; Home, Forecast, Track record and
  Goals charts now show their dates. Minimum chart heights count the axis so
  charts keep their data area. Money axis labels also add precision only when ticks
  would otherwise repeat, so Track record no longer prints "$22k" three times.
- Finish the navigation reorganisation (stage 4). Simple view now hides the
  Transactions and Track record tabs; a section left with one tab shows no tab
  bar, so Accounts and Forecast read as plain pages. Any link that leads to a
  hidden tab (Review under Needs a look, View transactions on a balance, a data
  check) shows it and keeps it until the view is switched, and switching to
  Simple while on a hidden tab lands on the visible one. Progress is renamed
  Track record and Recurring patterns is renamed Detected bills & pay (the old
  names still open them). The README, the getting-started guide, the methodology
  notes and PRODUCT.md now describe the five sidebar sections, the single
  allowance and the header Import button; the screenshots under docs/images still
  show the old sidebar.
- Make Home answer first (stage 3 of the navigation reorganisation). Dashboard
  is now Home in the sidebar (the old name still opens it). The Overview leads
  with the 90-day verdict, then a Needs a look card, then the net worth figures,
  with the history chart below at a more compact 280–300px (Expand still gives
  it the whole page). Needs a look lists at most three things from across the
  program, each with a link to where it is fixed: accounts that need a look,
  transactions that need attention, and forecast checks that need review. It is
  absent on a first run and when there is nothing to list. An Import CSV button
  now sits in the header on every page, next to Undo.
- Merge Transactions into Accounts (stage 2 of the navigation reorganisation).
  Accounts opens on Balances, with Transactions as its second tab, so the
  sidebar is down to five items. Selecting an account on Balances now offers
  "View transactions", which opens that account's ledger with every other filter
  cleared. Every earlier page name still opens the right tab, and the Import and
  Add account entry points are unchanged.
- Merge Plan and Goals into one Plan item in the sidebar (stage 1 of the
  navigation reorganisation). Plan opens on Goals, with Monthly budget as its
  second tab, so the monthly-planning loop is one sidebar change plus a tab
  instead of three. There is now one monthly allowance: it is typed on Goals and
  saved as you type, and the budget tab shows it, shows what the budget leaves
  available, and offers "Use $X as my allowance" instead of keeping a second,
  differently-saved field. Saving a budget keeps a chosen allowance and otherwise
  adopts the budget's. The selected tab now has an underline as well as colour.
  Every earlier page name (Goals, Plan, Progress and so on) still opens the
  right page.
- Make the Getting there sooner calendar reachable. The By field opens its
  calendar from a click anywhere on it and from Alt+Down or F4 (it used to open
  only from a sixteen-pixel arrow, and not from the keyboard), the popup's text is
  larger, the field offers this month to thirty years out instead of 1752 to 9999,
  and the By and Target labels are tied to their fields for screen readers.
- Bound the Goals projection so it is hard to get lost in. The vertical axis is
  held to 0–100% (with 8 points of headroom) and cannot be zoomed past a tenth of
  that, the time axis ends just past the last point instead of a chart-width
  beyond it, and the chart re-frames whenever the plan changes. Money charts keep
  their unbounded y axis.
- Polish Goals. Loans are drawn coral and dashed in the projection (teal means
  good), the delete confirmation's destructive button is coral like the other
  confirmations, Edit and Delete explain themselves for a loan, the amount
  shortcut sits in the tab order between the table and the row actions, and the
  goal and emergency-fund dialogs are wide enough for their own text.
- Make Goals first runs say what is missing. Without a monthly amount, goals read
  "Needs a monthly amount" with one sentence and an Enter an amount shortcut,
  instead of "Not within 30 yrs" and two 30-year warnings; the rollover and
  Getting there sooner panels wait with them. The start card previews an
  emergency fund and how long the detected spare money would take, from the
  person's own history, and offers the demo when there are no accounts. The map
  explains itself until an account exists, a freed loan payment with no goal
  waiting says so, and adding a goal reports its finish month in the status bar.
- Distill the Goals page. Each verb now has one home: the map owns Goal
  activity and Locate savings, the ladder owns Add goal, Add emergency fund and
  the four actions on the selected row (Higher, Lower, Edit, Delete). The map
  appears once a savings goal exists, lists balance milestones in one sentence
  instead of repeating the ladder, and shows the investment caveat only when goal
  money is held in an investment. The ladder table is sized to its rows, the
  plan sentence sits under it, and "Getting there sooner" leads with the verdict
  for the chosen date. An empty ladder shows a start card in place of the empty
  table, chart and panels. The chart folds in Simple view, keeps its key under
  the plot, and nothing on the page scrolls except the page.

## 1.21.0 – 1.21.2 — goal planning, CSV overlap and account balance debugging

- Use Posting Date for bank-ledger imports when available; retain Transaction
  Date and bank Reference. Review exact legacy date corrections before updating
  older rows, preserving IDs, categories, reimbursements and goal links. Block
  ambiguous matches and keep approved imports atomic and undoable.
- Keep pending/unposted authorizations outside settled balances and forecast
  inputs; show the latest export snapshot under Transactions tools. Report
  excluded rows and stop invalid/malformed imports instead of silently dropping rows.
- Request closing posted balances rather than available balances. Add an
  account overdraft setting, flag negative daily closes and discrepancies between
  dated observations, and stop treating normal credit-card debt as an error.
- Qualify unverified intraday running balances, filter negative daily closes,
  and add an optional seven-day duplicate comparison for posting delays without
  preselecting those wider matches for removal.

- Connect Forecast curves to the Goals funding allowance, priority and payment
  allocations. Add a saved Use Goals funding plan choice, shared by Dashboard
  outlooks, reports and new checkpoints. Keep savings earmarks in household cash
  and apply actual loan repayments once; preserve historical backtest cut-offs.
- Keep recurring payments without a loan account in Calendar, consistent with
  Forecast. Clarify that the payday/bill subtotal is before loans and investing.

- Keep Accounts totals, Dashboard, Goals, new checkpoints and Forecast starting
  balances consistent after later transactions and balance snapshots. Respect
  explicit balance corrections when a snapshot already exists on the same date.
- Preserve unsaved spending-plan edits when the shared Goals allowance changes.
  Refresh header Undo controls after recurring, goal-plan, event and checkpoint edits.

- Reuse ledger reads, balance histories, plans and seeded forecasts until data
  changes. Bound cached results in memory and invalidate after edits, imports,
  external writes, Undo/Redo and a new day; bypass caching inside transactions.
- Calculate Forecast sensitivity/backtesting only when requested. Reuse fitted
  schedules and spending weeks across scenarios, calculate percentile bands
  together, and batch Progress resampling and duplicate-posting checks.
- Avoid loading an intermediate page when following a sub-tab link. Calculate
  transaction review indicators once per displayed batch instead of per row.
- Add a repeatable fictional-data benchmark and cache correctness regressions.

- Simplify Transactions around search, filters and the review queue. Move
  diagnostics/export/help into Tools, show review state beside descriptions,
  wrap long descriptions and retain readable columns through horizontal scrolling.
- Restore keyboard traversal out of the ledger and focus after category edits.
  Require an explicit category choice; closed selectors and scrolling do not save.
  Mark reviewed confirms only selected entries; remembering category changes is opt-in.
- Clear the negative-balance filter with the other filters. Open help separately
  to avoid small-window overlap, and show merchant-review counts before saving.

- Record category provenance and explicit human review state. Add review
  filters, source explanations, confirmations and one-off versus remembered
  corrections, with atomic feedback writes and protection from later automatic
  reclassification. Preserve legacy labels without inventing verification.
- Preview merchant-review transactions, require explicit suggestion acceptance,
  and make changes outside the selected period opt-in. Apply only chosen rows.
- Export a local dataset of current human-reviewed transaction labels with
  transaction/review dates and merchant groups for later evaluated ML work.
  Exclude unverified predictions, business reimbursements and future records.

- Add a monthly Plan page with editable income/spending assumptions, regular
  debt and investment commitments, extra reserves, a shared Goals allowance,
  transaction evidence, and an explicit unassigned/over-budget result.
- Record goal contributions, account assignments, purchases and released
  savings with an activity history and monthly actual contributions. Prevent
  new earmarks exceeding available cash or reusing an imported transaction;
  preserve progress after goal purchases and support atomic Undo/Redo.

- Make net worth history the Dashboard's leading view, with a protected chart
  height and consolidated controls. Fold supporting charts by default and move
  balances and cash outlook below history. Keep reconciliation notices compact,
  with full evidence available through Details.

- Add repeat intervals and optional end dates to Forecast what-if purchases or
  income. Apply each occurrence consistently to cash paths, net worth, Calendar
  and shortfall attribution, with anchored month-end and leap-year handling.
- Add Edit, Save changes and Cancel edit for saved events. Preserve IDs and
  on/off state, support Undo/Redo, retain failed-save entries, and guard against
  overwriting changed events or writing through rows from another ledger.

- Add purchase/reserve savings goals with editable money already set aside;
  preserve existing cash and net worth milestones and their progress rules.
- Include active linked recurring loan payments in Goals, with the account
  payment as fallback. Show existing payment plus extra allocation and total;
  retain recorded payments within spending when detecting spare income.
- Reallocate unused final payments and contributions within the same month.
  Cost deadlines by replaying loan interest, priorities and payment rollovers.
  Keep purchase schedules on Goals rather than treating total cash as saved.

- Match overlapping imports by transaction content and occurrence counts as
  well as stored hashes. Preserve existing corrections and reimbursements;
  retain removed-row identities across description case and whitespace changes.
- Fix same-day timestamp hashing so identical purchases at different times do
  not share a hash. Keep input order stable within tied dates.
- Add optional running account balances, exact amounts, negative-balance
  filtering, oldest-first ordering, and account-scoped duplicate review to
  Transactions. Calculate balances before applying table filters.
- Add separate account lines and saved account selection to Dashboard history.
  Keep chart filtering separate from household totals and the financial Undo
  stack; clear stale curves and hover data for empty selections.
- Add independent overlap, migration, balance-anchor, snapshot, and desktop
  workflow regressions.

## 1.20.0 — forecast explanations, history controls, and spending evidence

- Bundle silent Manim Forecast and Progress videos, generated from seeded,
  fictional examples using the application engine. Include both in the Windows
  installer and open them through the system video player.
- Trace recency-weighted monthly spending to categories and individual ledger
  entries in the Spending help window. Share month selection and grouping with
  the score; preserve signed refunds, group-level zero floors, original bank
  amounts, and reimbursement exclusions.
- Add saved forecast history selection and optional re-estimation of recurring
  patterns from the chosen period. Keep scenario and analysis inputs aligned.
- Exclude reimbursable business purchases and marked paycheck reimbursements
  from personal analytics while retaining the original bank ledger.
- Correct and explain goal surplus calculations using complete-month income,
  categorized spending, giving, and debt-payment inputs.
- Improve Transactions, Accounts, Dashboard, and Forecast layouts, responsive
  controls, labels, and first-run guidance. Keep the cash verdict visible and
  show scenario adjustments in dollars.
- Harden event validation, atomic undo, database switching, and forecast failure
  recovery. Correct video playback from the Forecast setup screen.
- Add independent arithmetic, history-selection, business reimbursement, account
  presentation, and desktop workflow regressions.

## 1.19.0 — simpler workflows and visible data-quality checks

- Show a data-quality check beside the forecast, including in Simple view.
  Review dated balances, recent cash transactions, short histories, quiet
  months, unclassified amounts, unassigned calendar outflows and unusual dates.
  Link each check to the relevant page. Do not treat these reminders as an
  accuracy score or infer missing statements from an inactive month.
- Match category keywords at word boundaries, retaining explicit bank
  abbreviations and normalizing punctuation and accents. Distinguish fuel at
  wholesale stores, theme parks, subscription charges, and interest paid.
- Keep purchase and refund corrections separate in merchant similarity. Require
  a clear lead over conflicting categories and do not propagate Transfer labels.
- Require transfer/payment evidence before pairing equal opposite amounts;
  exclude known purchases and earned income, and preserve manual corrections.
- Use corrected ledger categories when identifying recurring loan payments.
- Label older matching uncategorized entries from the review queue without
  changing known categories. Record incoming corrections with a positive amount.
- Undo a transaction category and its learned correction as one action.
- Add hand-labeled synthetic categorization regressions. No pretrained classifier,
  cloud API, or additional runtime dependency is introduced.
- Ignore SQLite WAL and shared-memory sidecars so they are not staged as source.
- Start directly in the main window; remove the delayed splash and version-number trivia.
- Use one account-aware CSV import command and one goal editor on the Goals page.
  Forecast goal estimates remain available, with a link to manage goals.
- Open the forecast video from **Watch explanation** using the computer's
  default player. Bundle the video without Qt Multimedia. Keep **How this works**
  available for the written explanation.
- Reduce the sidebar to six sections. Put Spending under Dashboard, recurring
  patterns under Bills & payday, and Progress under Forecast.
- Add a bills and payday calendar, with account filters and scheduled balances.
  Keep items without a confirmed payment account separate from account balances.
- Use fixed-decimal currency entry: typing `1234` enters `$12.34`. Percentages
  keep normal decimal entry. Pasted formatted amounts keep their dollar value.
- Shorten explanations and rewrite the setup guide in direct language.
- Keep chart keys compact and move visibility switches into **Layers**.
  Remove duplicate legends inside charts that already have a separate key.
- Wrap goal action buttons and give the goal detail panels the page width,
  so controls remain readable on smaller windows.
- Re-run forecasts after slider releases and paused control edits. Make
  **Reset scenario** available in Simple view, and show exact event dates.
- Clear forecast scenarios and cached results when switching databases.
- Add **File → Back up data…**, using SQLite snapshots and an atomic save.
- Keep setup actions available after adding accounts until transactions are imported.
- Add backup and workflow regression checks to the release test suite.

## 1.18.2 — a button you don't have to hunt for, and a front page for the family

Both of these are about the same thing from opposite ends: what happens when
somebody who did not write this is handed it.

- **Check for updates is its own button on the menu bar.** It was an item
  inside **Help**, which is fine if you already know menus. It is the one
  control a non-technical user gets *told* to go and press, and "open Help,
  then look down the list" is two steps more than "click that". It is now a
  bare action on the bar beside *File*, *Edit* and *Help*: one click, no menu
  drops down, and it still always answers — including "you're up to date". The
  test suite now asserts both halves of that, since a bare menu-bar action is
  easy to nudge back into a submenu without noticing every instruction that
  names it has stopped being true.
- **The README is written for the people being handed the program.** It opened
  on a paragraph about pyqtgraph and percentile bands and ran to 42 KB of
  methodology — accurate, and the wrong document to give a relative who has
  been told this will help with their money. The front page now answers four
  questions in order: what it is and why it isn't just another spending
  tracker, how to install it, how to get a CSV out of your bank and into it,
  and what each of the eight pages is for. Nothing was deleted: the maths moved
  to [`docs/methodology.md`](docs/methodology.md), and running from source,
  building a release and the project layout moved to
  [`docs/development.md`](docs/development.md), both linked from the bottom of
  the README. The README also now carries commented-out `PICTURE:` placeholders
  at each spot a screenshot belongs, so adding one is dropping a file into
  `docs/images/` and deleting two lines — and a comment renders as nothing, so
  the page reads correctly with none of them filled in yet.

## 1.18.1 — the last frame stays up

- **The Explain me video holds its final frame.** The explainer ends on a card
  of text, and the player was blanking the instant the stream ended — the one
  moment the video is asking to be read is the moment it disappeared. The
  dialog now keeps its own copy of the frames in the last 1.5 seconds and puts
  the final one up as a still when playback ends, with **Pause** becoming
  **Replay**. Copying only the tail, rather than every frame, is the difference
  between a few conversions and two thousand of them for a 69-second video.
  Keeping our own copy rather than asking the backend to leave the last frame
  on screen is the point: whether it does is up to ffmpeg, AVFoundation or
  GStreamer, and they do not agree. Scrubbing off the end drops the hold and
  carries on from wherever it was dragged.
- **More for the version-number easter egg.** Doug's facts now run to a field
  guide — orangutans, Highland cattle and bananas, each dragged back to
  something Doug has an opinion about. Also fixed: two facts had been written
  without the comma between them, so Python concatenated the pair and one of
  them could never appear.
- **The test suite no longer reads the developer's own preferences.** Settings
  live under `("Doug", "Financing with Doug")` — on a dev machine, that is the
  real registry key the real app writes to. So the test asserting that Simple
  view is the default was asserting whatever had last been clicked in the UI,
  and the suite wrote its own values back over it. Since `build.ps1` refuses to
  build on a failing test, using the header toggle could block a release. Every
  call site now goes through `finfore.ui.prefs.app_settings()`, which the suite
  redirects to a scratch ini — and then checks that the redirect took, because
  a settings leak shows up as a test that passes or fails depending on what
  someone clicked yesterday. QSettings' own hooks are no use here:
  `setDefaultFormat` applies only to the constructor that names no
  organisation, and every call site names one. One function also means the
  org/app pair is written once rather than three times, where a typo would
  quietly open a second, empty store of settings.
- **The README describes the program people are actually handed.** It opened on
  `pip install -r requirements.txt`, three releases after the installer landed,
  and said nothing about the app updating itself. Installing now comes first
  and running from source is a section for whoever is editing it.

## 1.18.0 — a warning you can put down, and debts that did not always exist

Both of these came from people actually using it.

- **The "this history doesn't add up" warning can be acknowledged.** A **Got
  it** button on the dashboard strip puts it away. A warning that cannot be
  dismissed stops being read — it becomes part of the furniture, and so does
  the next one, about a different account, for a different reason.
- **Dismissing it is about the discrepancy, not the account.** The
  acknowledgement is recorded against the implied opening balance as it stands,
  so importing another partial export moves the figure and the warning returns.
  "I know about that one" must never quietly become "never mention this account
  again". **Accounts → Check my balances** always lists every account
  regardless — a page opened on purpose should not hide a finding — and carries
  a **Show dashboard warning again** button, so "Got it" is never a one-way
  door. Ctrl+Z undoes it too.
- **A loan or an investment now reads $0 before its first recorded day.** A car
  loan taken out in March 2025 was not a debt in 2023, and a brokerage account
  opened last year held nothing the year before. The history line used to
  back-fill the earliest known balance instead, which drew a $28,000 loan
  stretching across the whole chart and subtracted it from net worth for years
  in which it did not exist. Because the chart spans the union of every
  account's history, this hit any account whose records start later than the
  oldest one — in practice, most of them.
- **Where there is no first recorded day, nothing changes.** An account with no
  dated balances at all is still held flat across the chart. Zeroing it instead
  would show a manually entered loan at nothing for three years and then have
  it appear at full size on the day it was typed in — a debt materialising out
  of thin air, which is a worse lie than the one being fixed.
- **The assumption is changeable, because it is an assumption.** Snapshots… on a
  loan or investment offers *"Before the first snapshot, assume the balance was
  $0"* or *"the first known balance, held flat"* — the second for a mortgage
  moved from another lender, or a brokerage account transferred in already
  holding something. It is per account, and only appears once there are
  snapshots for it to be earlier than.

## 1.17.0 — Ctrl+Z

Every change to the database can now be taken back.

- **Undo and redo.** `Ctrl+Z` steps back, `Ctrl+Shift+Z` or `Ctrl+Y` steps
  forward again, both are on a new **Edit** menu, and an **Undo** button appears
  in the header the moment there is something to undo. All three name the step:
  *Undo Import CSV*, *Undo Delete account*, *Undo Reset all data*. Naming it is
  most of the value — the question someone actually has is not whether they
  *can* undo but *what disappears* if they do, and a control that answers that
  is one they will use.
- **One gesture is one press.** The unit of undo is the whole database file, and
  steps are recorded at action boundaries rather than at each SQL statement. An
  import writes transactions, a saved column mapping, re-categorisations,
  recurring patterns and a checkpoint — five tables — and comes back in a single
  press. Same for removing duplicate rows, labelling a batch of merchants on the
  review queue, and adding a goal (which also writes the plan order).
- **A step that changed nothing is never recorded.** The file is compared before
  and after, so a dialog opened and cancelled, or an edit that re-saved
  identical values, does not push an entry. Ctrl+Z that visibly does nothing is
  worse than no Ctrl+Z at all: the user presses it again, and again, straight
  past the change they wanted back.
- **Reset all data is undoable**, and its confirmation now says so — along with
  the limit, which is that the undo history lives in memory and does not survive
  closing the app.
- Every writing `Store` method carries an `@undoable("…")` marker, and a test
  asserts they all do, so a mutator added later either has a label or is
  visibly the odd one out. Recording is off unless `enable_undo()` is called, so
  the demo builder, the test suite and scripted imports pay nothing for it.
  Switching to a demo dataset starts a fresh stack — undo restores a *file*, and
  carrying steps across databases would let Ctrl+Z overwrite the real ledger
  with a demo snapshot.

## 1.16.0 — an installer, and a program that can update itself

Doug can now be handed to somebody who has never seen a terminal.

- **A real Windows installer.** `packaging/installer.iss` (Inno Setup) wraps the
  PyInstaller bundle into `FinancingWithDoug-<version>-Setup.exe`: double-click,
  Next, Next, Finish, Start-menu and desktop shortcuts, an entry in Add/Remove
  Programs. It installs **per-user**, into `%LOCALAPPDATA%`, so there is no
  administrator prompt — which for a program handed to family is the difference
  between "double-click it" and "ring me". The uninstaller deliberately leaves
  `~/.ledgerline` alone and says so in the confirmation: uninstalling a program
  is not the same as asking it to destroy your financial records.
- **`packaging/build.ps1` does the whole thing in one command.** Tests, then
  PyInstaller, then Inno Setup, then a `SHA256SUMS.txt`. It refuses to build if
  a single test fails — a broken build that auto-installs itself onto five
  other machines is the one outcome worth engineering against. The version is
  read from `finfore/__init__.py`, so it is written once and cannot drift from
  what the app reports. It also works out *which interpreter* to build with by
  probing for PyInstaller rather than trusting `python` on PATH, because the
  PATH one here is a different Python from the one the app runs on, and
  PyInstaller silently bundles whichever it is given.
- **Help → Check for updates…** asks GitHub for the newest release, shows the
  notes, and offers to install it. It downloads to a temp folder, verifies the
  published SHA-256, closes the app, and hands over to the installer — in that
  order, because Windows cannot replace a running executable. There is also a
  background check at startup: once a day at most, on a worker thread so it
  cannot stall the window, and silent unless there is genuinely something new.
  A laptop opened on a train gets no network error.
- **The updater is deliberately small and readable.** `finfore/update.py` uses
  nothing but the standard library, holds no Qt, and does not install anything
  — it answers "is there something newer?" and downloads a file when asked.
  Running it is the caller's code. It refuses any URL that is not HTTPS to a
  known GitHub host, treats an unparseable tag as "no update" rather than "some
  update", and deletes the part-file if a download is cancelled or fails its
  checksum. Something that can fetch and execute code should be readable in one
  sitting.
- **`docs/releasing.md`** covers the whole loop: bump, build, tag, publish; what
  the SmartScreen warning is and why it is unavoidable without a certificate;
  and the three ways to share a private repo with family, with a recommendation.

One thing the updater now refuses to get wrong: GitHub answers **404** both for
"this repository has no releases yet" and for "you cannot see this repository",
and the first draft treated them the same. On a **private** repo that means
every installed copy is told *"You're up to date"* — for ever, silently, with no
way for anyone to notice. It now asks a second question when the first one
404s, and says plainly that a private repository cannot be reached anonymously.

Also fixed, found while reviewing the last release:

- **A deactivated loan payment no longer vanishes from "What's causing this?"**
  Switching the detected pattern off does not stop the projection amortising
  the loan — it falls back to the account's own monthly payment — but the
  attribution list treated the account as covered and dropped the largest fixed
  outflow of the month.
- **A double-click no longer restores a stale view.** The analysis panel draws
  a tornado and a backtest into the same widget, and `unlock_view` was leaving
  the previous chart's home range behind.
- **A corrupt numeric column can no longer stop the ledger opening.** The dtype
  coercion added in 1.14.0 now falls back to floats rather than raising if a
  file carries a null where the schema says it cannot.

## 1.15.1 — the button nobody could find, and a dashboard that folds

- **"What's causing this?" is now actually reachable.** It shipped gated to
  short, self-correcting dips on the reasoning that a structural shortfall has
  no nameable cause — which confused an argument about *framing* with one about
  usefulness and hid the button on three of the five demo profiles and on every
  real ledger in trouble, i.e. exactly the people asking the question. It now
  appears whenever the cash line goes under at all. What changes with the
  verdict is the dialog: a timing problem gets the run-up and a **Move** button
  per bill, while a structural one gets the same list of commitments — knowing
  what leaves is useful either way — and no Move buttons, because offering to
  reschedule a payment to somebody spending more than they earn is the app
  recommending a fix it knows will not work. It says so, and points at the
  sliders and the sensitivity panel instead.
- **The two lower dashboard charts fold away.** Monthly cash flow and Spending
  by category are references you glance at; the net worth history is the one
  people sit and read, and a divider could give it most of the page but never
  all of it, because two cards will not shrink past their own minimum height.
  Both now carry the same ▾ chevron the Forecast scenario cards use, and
  folding them hands the freed height straight to the history rather than
  leaving two title strips floating in a full-height pane.

## 1.15.0 — a bill that went up, a squeeze you can move, and a page to hand over

Four new things and a chart that stops fighting back.

- **Doug notices when a bill goes up on its own.** Nobody spots a subscription
  going from $15.49 to $19.49 — it is four dollars on a statement with forty
  other lines, and by the time it is obvious it has been running a year. A new
  `alerts.py` compares every active recurring pattern against **its own
  history**, and a strip appears on the dashboard when something moved. The
  hard part is not spotting a change, it is *not* spotting one: a bill that
  varies by nature — electricity in August, a phone bill with roaming — differs
  every month, and an alert that fires on all of them is one nobody reads. So a
  charge has to move by more than **three times its own median absolute
  deviation** before it is mentioned, and clear a dollar and $24 a year on top.
  A subscription that has been $9.99 eleven times running has a deviation of
  zero and a two-dollar rise is enormous; a power bill that swings $60 either
  way has to move a very long way. Pay rises and price *cuts* are reported the
  same way, as good news. Two demo profiles now carry quiet price rises,
  because a demo with perfectly constant bills cannot show the app noticing one.
- **"What's causing this?" on the forecast.** A dated warning immediately
  provokes *caused by what?*, and the page could not answer — it knew the low
  point was in August and nothing else. The projection has always known: it
  replays every bill and pay cheque by name to build the path, then throws the
  names away. Now it keeps them, and the button lists what is scheduled to
  leave in the run-up, when the next money lands, and offers to **move one
  payment past payday** — modelled as the pair of offsetting one-off events it
  really is, so it appears in the what-if list where it can be undone. Offered
  only for a *bounded* dip: ask this of a ledger three years under water and
  the honest answer is "every rent payment since 2026", which is true, is not a
  cause, and is not something anyone can move.
- **A "Simple view / Everything" switch in the header, and it starts simple.**
  The app has grown controls that are genuinely useful to the person who built
  it and pure noise to the person who was handed it: a Monte Carlo path count,
  a backtest panel, a table of every checkpoint, a red Clear button in front of
  somebody still working out what a checkpoint *is*. Simple view puts them
  away. It hides no findings — the cash chart, the verdict, the grade and every
  For nerds panel stay exactly where they were — only the apparatus for
  interrogating them. The choice is remembered. **It defaults to simple**,
  because a default that has to be discovered is not a default, and this app's
  stated purpose is to be handed to family.
- **File → Save a month in review…** One finished calendar month on one
  printable page: where you stand, what came in and went out, where it went,
  the grade in plain words, anything that changed, and the year ahead. Plain
  HTML with the styling inline — no JavaScript, no external anything — so it
  opens in any browser on any machine, offline, and Ctrl-P turns it into a PDF
  you can send to a partner who does not have the program. That is why it is
  not a print dialog: a print dialog produces paper and nothing else. It covers
  the last *finished* month, never a part-month, because a month in progress
  always looks like an unusually thrifty one.
- **The charts stop snapping back.** Two changes. Zoomed all the way out, the
  ledger now sits in the **left half** of the chart with a full chart-width of
  working room to its right, which is the side the newest data and any
  projection live on. And the **y axis has no limits at all** any more:
  stretching it with a right-drag to pull a flat-looking line apart used to be
  undone by the next scroll, because the vertical bounds reasserted themselves
  every time. Time stays bounded — the left edge is still pinned to the first
  point, which is what stops a chart being scrolled off into nowhere — and
  since unbounded is only safe if there is a way back, **double-clicking any
  chart returns it to where it opened**.

## 1.14.0 — a dip is not a shortfall, and the maths moves one click right

Four things, three of which are about saying the same true thing in words
somebody's sibling would recognise.

- **"High risk of running out of cash" now means it.** The line under the cash
  chart was driven by one number — the share of simulated paths that touch zero
  at any point — and that number cannot tell a solvency problem from a Thursday.
  Ten dollars in the account, a fifteen-dollar bill on Thursday and a new job
  paying six figures a month scores **100%**, and the page duly announced a high
  risk of running out of money about somebody who is about to be extremely
  comfortable. The probability was right; the sentence was a lie. What replaces
  it weighs three things instead of one — **how far** below zero the dips go
  against what a day of your own life actually costs, **how long** they last,
  and **whether they come back** — and picks from six verdicts accordingly:
  *cash holds up*, *cash gets thin*, *a short dip, not a shortfall*, *a tight
  patch, then it clears*, *worth watching*, and the original, now reserved for
  the case that is deep **and** does not self-correct. The middle two are new
  and are where the wrongly-alarmed cases land. A dip shallower than about three
  days of essential spending is a payment-timing artefact and is now described
  as one; the fix offered is *move a bill to the other side of payday*, which is
  the actual fix. Dips deep enough to bounce a payment still get said plainly,
  with a **date** and the amount, even when the future after them is excellent —
  "most runs go short around August 2026, typically about $280 below zero for
  five days, and then recover." Two of the five demo profiles found bugs in this
  during development, which is what demo profiles are for: *turnaround* was
  briefly calling a rare 53-day $1,600 hole "brief" on the grounds that only one
  path in ten fell into it, and rare is not the same thing as small.
- **A "🤓 For nerds" button on Forecast, Progress and Insights.** This app knows
  a great deal about how sure it is and had taken to saying so in place, which
  turned three otherwise readable pages into statistics coursework: a p-value in
  a stat card, two coverage fractions in a caption, `FESR 0.62 vs 0.60 target`
  under a letter grade. None of it was wrong and none of it is gone — it is one
  click to the right, in a window that opens with the numbers currently on
  screen. The page now says *"yes, you really are spending less, and it is not
  just a quiet few weeks — about $180 a month"*; the window behind it says why
  anyone should believe that, at four decimal places, with the permutation
  count, the bootstrap interval, Cohen's d, the minimum detectable effect, and
  the reason there are no per-category p-values. The Progress card leads with a
  monthly figure rather than a weekly one, because nobody budgets by the week.
- **The Progress page explains itself.** *Checkpoint* sounds like a save file,
  which is close enough to be dangerous — the obvious guess is that clearing
  them loses your data — and *Reconstruct history* sounds like it edits the
  ledger. Neither does. A permanent strip under the toolbar now says what both
  are in two sentences, a **What is a checkpoint?** button opens the full
  version, both buttons have tooltips that describe consequences rather than
  mechanics, and the Reconstruct dialog explains why the no-hindsight rule is
  the whole point instead of mentioning it in passing. Every one of them states
  plainly that nothing on this page touches an account, a transaction or a goal.
- **The dashboard charts have room to move.** The pan/zoom bounds and the
  opening frame used to be the same rectangle, so the top and right-hand corners
  had nowhere to travel to and simply stopped responding to the wheel while the
  point you were trying to inspect sat jammed against an edge. They are now two
  rectangles: the chart opens on exactly the same view as before, with roughly a
  third of the chart height of slack above and below it and six weeks past the
  newest point. The left bound stays tight against the first point, which is
  what stops a chart being scrolled off into blank space. Maximum zoom-in depth
  is measured against the drawn data rather than the padded box, so the extra
  room costs nothing.

**Fixed: the app could not start on a ledger with no transactions in it.** One
account added, nothing imported yet — the state every new user is in for their
first few minutes — and the dashboard died with `ufunc 'isfinite' not supported
for the input types`. pandas infers a SQL result's dtypes from the rows it got
back, so a query returning *no* rows handed back `object` columns, `amount`
included. Almost everything downstream then worked by accident: sums still
added up, because Python floats add, and the frame passed through the entire
app looking healthy. numpy is less forgiving — `np.isfinite` refuses an object
array outright, and pyqtgraph calls it from inside a Qt callback, where an
escaping exception aborts the process rather than raising into anything that
could catch it. `Store` now declares the dtypes its own schema already knows
(`transactions`, `snapshots`, `category_feedback`), so a frame leaving the
store is what it claims to be whether or not there were any rows, and the chart
layer coerces at the boundary as well, because one dtype surprise should
produce a wrong-looking chart, never a crash. Note this was only ever visible
on an empty table: a populated query infers correctly, which is why every demo
profile and the whole test suite sailed past it.

Also: fixed a test that asserted the sample CSVs reach into the current calendar
month — true when they were written, false ever since, and a fact about the
fixture's age rather than about the code.

## 1.13.0 — typing a number, and owing money

Four things that were harder to use than they needed to be.

- **Amounts are typed the way they are said.** `1234.56` is $1,234.56 and
  `1234` is $1,234 — the right-to-left card-terminal entry added in 1.4.0 is
  gone. It really is how a till works, but it is disorienting when you cannot
  see that it is happening, and it made correcting one digit of an existing
  figure impossible without retyping the whole thing. What replaces it is
  forgiving rather than clever: `$` and thousands separators pasted off a
  statement are ignored, a half-typed `-` or `1.` stays editable instead of
  being rejected as invalid, and the text is only re-read when you leave the
  field, so nothing rewrites itself under the cursor. Clicking into a field
  still selects what is there, so typing replaces rather than appends.
- **A credit card and a loan are entered the same way.** Both ask for the
  **amount owed** as a positive number; asking for one as −1,500 and the other
  as +1,500 was a distinction with no meaning to the person typing. A card's
  stored sign is still negative — internally it sits on the cash side of the
  ledger, where a purchase has to reduce the balance — so the flip happens at
  the dialog's edge and no existing file needs migrating. The Accounts table
  column is now **Balance / owed** and shows a card's debt positive.
- **The Dashboard charts open on the last twelve months.** The left bound that
  stops the chart being lost by scrolling stays; what went is the whole span
  being crammed onto one screen, which turned the months people actually
  consult into a few pixels at the right edge. The pan/zoom *limits* are
  unchanged — zoom out and the first day is still there — and the right edge
  now clears the newest point by a fixed twelve days rather than 1% of the
  span, which on a three-year chart was eleven days and on a four-month chart
  was a day and a half, exactly backwards. The opening vertical range is scaled
  to the visible window, except on the bar chart, where doing so would clip the
  taller bars the moment you panned back to them.
- **The Recurring page lost its "Treat as" column.** It was a permanent column
  of combo boxes paying for a choice almost nobody made — the one people did
  make, *stop counting this*, is the **On** checkbox two columns to its left.
  Income vs bill, ignoring a pattern, and linking a payment to its loan moved
  to right-click, and rows are taller now that nothing has to fit inside them.

## 1.12.0 — finding a transaction the bank posted twice

**Same-day transactions were already handled correctly** and this confirms it
with tests: five rows on one date all survive import (the row hash carries an
occurrence index, so two byte-identical charges on one day are both kept), the
day's net is their sum, and re-importing the file adds nothing.

What was *not* handled is one event exported twice under different wording —
which no hash can catch, because the description is part of the hash, and
loosening it would start silently discarding genuine identical purchases.

- **New `finfore/dedup.py` and Accounts → Check my balances → `Find duplicate
  rows…`.** Candidates are rows in one account with the same signed amount,
  within a day of each other, whose descriptions look like the same merchant by
  the 3-gram similarity the categoriser already uses. On the reported data it
  scores the two Purdue rows at **0.79** and correctly refuses *Transfer To
  Certificate* against *Transfer To Savings -2507* at **0.29** — same day, same
  $1,000, genuinely different destinations.
- **The reconciliation gap is the oracle, not the similarity score.** Nothing is
  suggested for an account that already reconciles: two identical $250 transfers
  on one day are usually two real transfers, and only the balance can tell.
  Where the opening balance *is* impossible, the rows proposed are the ones
  whose removal moves it toward zero, largest first, stopping before
  overshooting. On the reported savings account that ticks exactly two rows and
  moves the opening from **−$1,469.45 to −$488.87**, leaving the rest listed but
  untouched.
- **Nothing is removed without being looked at.** The dialog shows every
  candidate with the projected opening balance updating live as boxes are
  ticked, and says plainly that a still-negative result means rows are missing
  or the balance is wrong — *"removing more rows will not fix that, it will only
  hide it."*
- **Removals stick.** A new `suppressed` table holds the row hashes, because
  deleting a row alone frees its hash and the next **Update from CSV** would
  import it straight back. **Restore removed rows** undoes this.

## 1.11.0 — Accounts → Check my balances…

Continuing the −$1,500 investigation. Running all four of the reported CSVs
against their stated balances settles it — three reconcile, one does not:

| Account | Rows | Net flow | Balance entered | Implied opening |
|---|---|---|---|---|
| Savings | 182 | **+$1,470.16** | $0.71 | **−$1,469.45** ✗ |
| MM Savings | 78 | +$0.42 | $1.33 | $0.91 ✓ |
| CD | 24 | +$1,098.66 | $1,321.23 | $222.57 ✓ |
| Visa | 44 | −$71.52 | −$71.52 | **−$0.00** ✓ |

The card landing on exactly zero — a new card, opened empty — is the check that
proves the method. Three accounts agreeing and one missing by precisely its own
net flow points at the *balance*, not the arithmetic.

- **New: Accounts → `Check my balances…`.** A per-account reconciliation table:
  rows, money in, money out, net, the balance entered, the opening balance that
  forces, and — the actionable one — **what the balance would be today had the
  account started empty**. When that figure looks right and the entered one
  doesn't, the entered one is what to fix. Figures are shown to the cent,
  because rounding can hide a small discrepancy entirely.
- **Opening balance is now measured before the first row, not after it.** Taking
  the first point of the daily series includes that day's transactions, so a
  card whose earliest line is a $1,219 purchase was reported as having opened
  $1,219 overdrawn when it opened at zero and then bought something. It now
  computes `entered − Σflows`, which is the identity being tested, and the Visa
  above lands on −$0.00 rather than being falsely flagged.

## 1.10.2 — when the ledger can't reconcile, say so

Follow-up to the −$1,500 report, using the actual CSVs. The 1.10.1 fixes were
real but were not this case. Running the numbers:

- imported flows: **+$22,882.92 in, −$21,412.76 out, net +$1,470.16**
- entered balance today: **$0.71**
- ⟹ the account is *forced* to have opened at **−$1,469.45**

`B(start) = B(today) − ΣF` is exact arithmetic, not an estimate. There is no
reconstruction bug: the inputs are mutually inconsistent, and one of them is
wrong. In this export the same transaction is posted twice under two different
descriptions (an ACH row and a legacy row for one Purdue deposit, one Costco
deposit, and several transfers) — a bank system-change artefact that the import
hash *cannot* dedupe, because the description is part of the hash.

- **New: `history.reconcile()` and a Dashboard warning.** Any cash account whose
  ledger and entered balance imply an impossible opening balance now says so
  in plain numbers — the net flow, the balance entered, the opening it forces,
  and how many rows look like the same event posted twice. Drawing a savings
  account at −$1,469 for three years without comment reads as the program being
  broken; it isn't, and the fault is upstream where the user can fix it.
- The warning lists the usual causes in likelihood order — an export missing
  withdrawals or not reaching far enough back, a duplicated export, or a stale
  balance / as-of date — and points at **Snapshots** as the way to re-anchor
  history from a known past balance.

## 1.10.1 — two bugs in the dashboard history charts

Reported as "it puts my brother at about −$1,500 several years ago, which
doesn't sound right." It wasn't. Two independent faults, both invisible on a
ledger with one cash account and no card.

- **A credit card was being counted as negative cash instead of as debt.**
  `headline_stats` has split it correctly since 0.6.1 — a card carrying a
  balance is debt; only an overpaid card is spendable cash — but
  `networth_history`, which draws the chart, never got the same fix and folded
  the whole card into cash via `is_cashlike`. So the **Net cash line sat a full
  card balance below the Net cash stat card on the same page**, and the debt
  line ignored cards entirely. Net worth cancelled the error, which is exactly
  why it survived four months: the total was right and only the two components
  were wrong. A card with $1,500 owed and no imported transactions is flat at
  −$1,500 across the entire chart, which is the reported symptom almost
  exactly. Now split per day, the same way the stat cards do it.
- **An account's history was extrapolated back before the account had any
  data.** The chart spans the *union* of every account's history, so a savings
  account imported six months ago sits on an axis that may start years earlier.
  Across that empty stretch $F(t)=0$, and $B_0 - F(t_0)$ walks today's balance
  back through inflows that had not happened yet — $5,000 funded by $6,500 of
  recent transfers reported **−$1,500 three years ago**. The series is now held
  flat before the earlier of the account's anchor date and its first
  transaction. Flat rather than dropping the account: one with no transactions
  at all already holds its balance flat across the whole chart, so this is
  consistent, and excluding it would make net worth step up on the day its
  ledger happens to begin.
- Regression tests assert the chart and the stat cards agree on cash, debt and
  net worth — including the overpaid-card case — and that no account is
  extrapolated before its own first row.

> If you have used **Progress** already, its stored checkpoints were recorded
> against the old cash definition and will score oddly against the new one.
> **Progress → Clear checkpoints…** then **Reconstruct history…** rebuilds them
> cleanly; your transactions are untouched either way.

## 1.10.0 — credited, clearer, and a categoriser that had drifted

- **Author credit.** `Created by Dr. Caleb N. Harper` on the splash and in
  Help → About. This is heading past the family that already knows who wrote it.
- **Review uncategorized: taller rows (40px)** — merchant names and the inline
  category picker were being clipped through the middle at the default height.
- **Review uncategorized: "I labelled everything and the list didn't clear."**
  Reproduced. The table was capped at 60 merchants with nothing saying so, while
  the header counted all of them — label all 60 of 80 and 20 you never saw are
  still there. The cap is now 250, the header says *"showing the top N"* when it
  bites, and the confirmation reports what remains rather than going quiet.
- **The scoring window was described misleadingly.** It said "Scoring window
  (24 months)", which is true and reads as "two years, evenly". The half-life is
  3 months, so **the last 3 months are about half the score**, the last 6 about
  three quarters, and everything past a year about 6%. The picker now says
  *"Everything the score sees (24 months, weighted)"*, and the Insights page
  states the whole thing in a line computed from the constants — so the sentence
  cannot drift from the arithmetic.
- **Progress: `Clear checkpoints…`**. Reconstruct history is easy to press twice
  and there was no way back. This resets the page to empty so it can be rebuilt,
  and says explicitly that accounts, transactions, goals and imported CSV data
  are not touched.
- **Goals: "Getting there sooner" works on any rung, not just the top one.**
  *"Can I have the computer by July while still clearing the card first?"* is a
  question about a lower priority by definition. A target picker costs any live
  goal, the figures stay on top of what is already committed above it, and when
  a date is out of reach it says so — adding that moving the goal up the ladder
  would reach it sooner, at a cost to whatever it overtakes, rather than
  pretending priority is free.

**Categorisation audit** — the rules had drifted since they were written:

- **Three false positives fixed.** Bare `UNITED` filed *United Way* under
  **Travel**, because Travel is tested before Giving. Bare `MARKET` filed
  *Facebook Marketplace* and anything mentioning the stock market under
  **Groceries**. Both are now anchored. A miss costs one click and is
  remembered; a confident mislabel silently skews the score.
- **Credit-card payments had no rule at all** — the single commonest outflow
  the categoriser missed. When only the current account is imported there is no
  opposite side for transfer-pairing to find, so they sat in Misc forever. Now
  **Debt payment**, with pairing still winning when both sides are imported.
- **~30 merchants and utilities added** — REI, Nordstrom, TJ Maxx, Petco,
  Chewy, Wayfair, Ace Hardware, Staples, Waste Management, Con Edison and
  others. The demo profiles went from 4.4% unlabelled to **0%**.
- Recurrence detection re-checked and left alone: every pattern in the demos is
  found at the right cadence and kind, with confidence ≥ 0.95.

## 1.9.0 — a Getting started guide, in the app

- **`docs/getting-started.md`**, written for someone who has just unzipped the
  folder and does not know what a CSV export is. Covers the SmartScreen prompt,
  where the data lives and that nothing leaves the machine, trying a demo first,
  adding accounts, getting a CSV out of a bank, importing it and what to check
  before pressing the button, clearing the uncategorised pile, setting goals and
  the snowball, reading the fan (the band is the answer, not the line), the
  habits score, the monthly five-minute routine, and a troubleshooting section
  for the four things that actually confuse people.
- **Readable in the app: Help → Getting started, or F1.** Qt renders Markdown
  natively, so the file that ships is the file that displays — one source, no
  conversion step, and it stays legible in a text editor and on GitHub. There is
  an *Open in my text editor* button for reading or printing it outside the app.
- **Offered where it is needed.** The empty Dashboard now has a **Show me how**
  button beside the "no data yet" line, which disappears once there is data.
- The guide is **tested against the interface**: the suite checks that every
  button label it quotes still exists in the UI, that all eight pages and all
  five demo profiles are covered, and that it renders as formatted text rather
  than raw Markdown. A guide naming a button the app no longer has is worse
  than no guide, and that drift is silent otherwise.
- `packaging/doug.spec` ships `docs/`; a build without it opens a window that
  says so rather than a blank one.

## 1.8.1 — the forecast now notices when your habits change

Reported from the turnaround demo: someone who halved their discretionary
spending five months ago and stuck to it was still being projected into a
deficit at 99% shortfall risk — while the Insights page, on the same ledger,
correctly reported a **surplus**. The two halves of the app disagreed.

- **The cause.** The behavioural bootstrap resampled every historical week with
  equal probability, so it projected the average of who you were and who you
  are. On the turnaround demo it assumed $2,222/month of discretionary spending
  when the last five months ran at $1,322. Insights has been recency-weighted
  since 0.8.0; the forecast never was.
- **The fix, and why it is conditional.** Weeks are now drawn by recency —
  same 3-month half-life Insights uses — **but only when the recent third of
  the sample is statistically distinguishable from the rest**. Reweighting
  unconditionally is not a free improvement: on a stable ledger it shrinks the
  effective sample and lets a couple of unusual weeks drag the projection, and
  it measurably *worsened* backtest coverage on the balanced demo, 61% → 10%
  inside the nominal 80% band. Stationarity is the right default.
- **The bar for "changed" is deliberately high**: a large effect (Cohen's
  d ≥ 0.8) at α = 0.01, with at least ~4 months of sustained new behaviour on
  each side of the split. An earlier version fired on a genuine in-sample
  shift in the balanced demo that turned out to be mean-reversion, and
  forecasting from it made things worse. A difference that is real in-sample
  need not persist.
- **The drift-uncertainty term now uses Kish's effective sample size**
  (`1/Σw²`) rather than the raw week count. Down-weighting old weeks means
  fewer of them genuinely inform the mean, and dividing by *n* would claim a
  precision the sample no longer has.
- Result on the turnaround demo: 2-year projection moves from −$6,883 at 99%
  shortfall to **+$6,832 at 10%**, net worth $7,150 → $21,347, matching what
  Insights says. The profiles that really are sinking still are: struggling and
  spiralling remain at 100%.

**Demo data fixed too.** Generated profiles declared monthly investment
contributions and loan payments that never appeared in the ledger, so the
forecast charged cash that the reconstructed history never showed leaving. That
is what made the thriving profile backtest at 1% coverage — a data fault read
as the model being hopeless. Those flows are now written into the ledger, where
the recurrence detector finds them and `auto_link_loans` ties each to its
account.

## 1.8.0 — a fifth demo: what the worst case actually looks like

- **New profile: Spiralling — the wheels are coming off.** An F on the habits
  score (0.4/10), three high-interest debts totalling $36,400, net worth
  −$36,280, and a projection that puts cash at **−$47,000 within a year** with a
  100% chance of going negative and a runway of zero months. Every warning the
  app has fires at once, which is the point: the other four profiles show the
  tool working, this one shows what it is *for*.
- **Sized to be internally consistent, not merely alarming.** An F needs both
  sub-scores on the floor — wants above the guideline *and* a savings rate past
  −50% — because the interaction penalty is what drags the total under 1.2, and
  it only bites when habits and means are bad together. The −$2,440/month
  deficit over the 20-month ledger is about the debt carried across the three
  accounts, so the numbers agree with each other rather than each being extreme
  on its own.
- **Debt payments are written into the ledger**, not left implicit on the
  accounts. Real statements show them, so the recurrence detector finds them
  and `auto_link_loans` ties each to its account by name — the profile behaves
  the way an imported one would instead of omitting the largest fixed cost in
  the picture. `_rows_for` gained a `debt_payments` parameter and the loader an
  `extra_loans` list.
- The goal ladder demonstrates its own edge case here: with no spare income
  nothing moves until the first loan retires in 2030, and then the freed
  payment starts the snowball. It says so plainly rather than inventing a
  schedule.

## 1.7.2 — the score no longer absolves spending it shouldn't

Found by reading the `struggling` demo and disbelieving it: someone spending 39%
of income on wants against a guideline of 30%, and 15% of income underwater, was
told *"it isn't your spending habits causing it."*

- **The cause.** The habits sub-score reads FESR = wants ÷ needs against a
  ceiling of 0.60, which is the 50/30/20 rule expressed as a ratio (30 ÷ 50) —
  that part was right and consistent. But a ratio is scale-free: both sides can
  inflate together and it still reads as disciplined. 69% of income on needs and
  39% on wants gives FESR 0.57, comfortably "within guideline", while spending
  108% of income.
- **What changed.** Not the arithmetic — the sub-scores are doing what they were
  designed to do, and that profile already graded D+. What changed is the
  *verdict*, which made a causal claim the numbers didn't support. The
  bottom-left quadrant is now split three ways using the shares of income the
  rule is actually written in: wants over 30% of income → the shortfall is
  partly the spending; wants inside 30% but essentials over 50% → *squeezed by
  fixed costs*, which absolves spending correctly; both inside → not squeezed.
- **The detail line now leads with all three shares** — needs / wants / saved
  against 50 / 30 / 20 — before quoting the ratio, so "within the guideline" can
  no longer be read off a ratio by someone who is 8% of income in deficit.
- `Aggregates.wants_share` and `.needs_share` added; regression tests cover all
  three branches plus a textbook 50/30/20 case.

## 1.7.1 — forecast page defaults

- The Forecast page opens on **Cash only** with the analysis panel off, rather
  than showing all three charts at once.

## 1.7.0 — four demo datasets, and demos that don't cost you your data

- **Demos open in their own database file.** Loading one used to write sample
  accounts into whatever database was open, which for anyone with real data in
  it was a one-way door: you could look at the demo or keep your ledger, not
  both. Each profile now lives at `demos/<name>.db` beside your real file, so
  a demo is a detour — **File → Return to my own data** puts you back exactly
  where you were, and a loud amber banner makes sure nobody mistakes an
  $86,000 demo brokerage balance for their own. Pages are handed the new store
  rather than rebuilt, so splitter positions, filters and chart toggles survive
  the trip.
- **Four situations to choose from**, each a complete worked example:
  - **Balanced** — the original CSV-based demo. Still the only path that
    exercises the import mapper end to end, which is why it stays as it was.
  - **Struggling** (D+, −15% savings) — a deficit *and* wants above the
    50/30/20 ceiling. Both were needed: the habits score deliberately grades a
    low earner with modest wants a B, "squeezed, not careless", so a profile
    meant to look bad has to be bad on the axis the score actually measures.
  - **Thriving** (A+, 53% savings) — investments compounding, debts nearly gone.
  - **Turnaround** — built for the Progress page. Discretionary spending halves
    five months in; the page detects it at p < 0.0001, the score climbs
    **C− → C− → C+ → B+ → B+** across the checkpoints, and the old projections
    show cash running clean above what they predicted.
- **Every demo arrives with checkpoint history**, so the Progress page has
  something to show the moment it is opened rather than after two months of
  waiting.
- **`Reconstruct history…` on the Progress page**, for real ledgers. Importing
  two years of history on the first run gives you everything that page needs
  and none of the checkpoints. This builds them retroactively — and builds each
  one *only from data that existed at its own date*, refitting the projection
  as of then rather than with hindsight. A backfilled checkpoint is
  indistinguishable from a real one once stored, so a retroactive projection
  built knowing the answer would make the page report the model as far better
  than it is, which is the one thing that page exists to prevent.

## 1.6.0 — Progress: was the forecast right, and did anything improve?

Every other page answers a question about *now*. This one is about the gap
between two nows, which is the only place the app can be caught being wrong and
the only place a slow improvement becomes visible.

- **Checkpoints, recorded automatically on every import.** Each one stores the
  balance sheet, the habits score and its components, and — the part that
  matters — **the forecast fan as it stood at that moment**. None of this is
  recoverable after the fact: the score is recency-weighted, so it cannot be
  recomputed for a past date once newer months exist, and a projection refitted
  later with the outcome already in the data is not a prediction. A projection
  is only a claim if you write it down before you know the answer.
- **Then-and-now chart.** The old fan, drawn against what actually happened
  since. Reports what share of days landed inside the 80% and 50% bands, and
  says plainly what that means: a well-calibrated forecast should be near 80%
  and 50% — much higher and it was too timid, much lower and it was
  overconfident. Cash that ends up outside the band entirely is called *off the
  map*, in either direction, because that is the interesting case.
- **Is the change real, or is it noise?** A permutation test on weekly
  discretionary spending, before the checkpoint against after. Twenty thousand
  reshuffles of which weeks belong to which period, asking how often chance
  alone produces a gap this large. A permutation test rather than a t-test
  because it assumes only exchangeability — weekly spend is right-skewed with
  the occasional very large week, exactly the shape that makes a t-test's
  p-value fiction at n = 8. Recurring bills are excluded: a rent rise is not a
  change of habit, and its monthly timing would break the independence the test
  needs.
  - Reported alongside is a **bootstrap confidence interval on the dollar
    difference**, which is the number that actually answers the question. A
    p-value only says "distinguishable from noise"; the interval says how much,
    and how sure.
  - **A non-significant result is never reported as "no change."** That is the
    classic error and it would be the wrong answer to the exact question this
    page exists for. It says instead how large a shift this many weeks could
    have detected at all — so "it may not feel like I improved, but I did" and
    "there isn't enough data to tell yet" stay distinguishable.
  - Per-category movement is shown but explicitly **not** tested. Twenty
    categories at 5% yields a false positive every run, and presenting that
    beside a real finding would undermine the one defensible number here.
- **Score history** across every checkpoint, and a table of them all.
- Under the hood: `finfore/progress.py`, a `checkpoints` table, and capture
  wired into `refresh_derived`, throttled so re-importing the same export twice
  in an afternoon doesn't create two checkpoints a day apart in name only.
  Statistics run on numpy alone — scipy is in the bundle exclude list, and a
  permutation test needs no special functions anyway.

## 1.5.0 — "Explain me"

- **An explainer video on the Forecast page.** The fan is the least
  self-explanatory thing in the app — a band of shaded outcomes reads as a
  prediction that got fuzzy, rather than as a distribution — so the ▶ **Explain
  me** button sits on the page where that confusion happens rather than under
  Help. Plays in a small dialog with play/pause, a scrubber and a clock.
- **Playback degrades instead of failing.** Qt's multimedia stack is a separate
  backend whose plugins are the classic thing to go missing from a PyInstaller
  bundle, and the failure mode is a black rectangle with no error. If the
  backend is absent or reports a decode error, the video is handed to whatever
  app normally opens `.mp4` files — automatically, not behind a second button.
  The button hides itself entirely if no video is bundled.
- `packaging/doug.spec` now ships `assets/`, resolved through
  `util.resource_path`, so the video works from source and from a frozen build.

## 1.4.1 — entry fix, scoped review queue, custom splits

- **Right-to-left amount entry was broken on any field that already held a
  value.** Clicking a balance of $71,520.00 and typing `500` gave
  $71,520,005.00 — the digits appended instead of replacing. The "is the whole
  field selected?" test compared the selection against the full line-edit text,
  but `QAbstractSpinBox.selectAll()` deliberately leaves the `"$ "` prefix out
  of the selection, so it never matched. It shipped because a field sitting at
  `0.00` behaves identically either way, and the tests only covered that case.
  Now compared against `cleanText()`, and a drag-selection that *does* include
  the prefix counts too. A second, subtler bug went with it: the select-all is
  posted through a zero-timer, leaving a window where the field has focus but
  nothing is highlighted — a keystroke landing there also appended. Regression
  tests drive real `QTest` keystrokes into real dialogs rather than calling the
  handler directly, which is what let the original slip through.
- **Review uncategorized can be scoped to the window the score actually reads.**
  Defaults to it. The habits score weights months by `0.5^(age/3)`, so a
  merchant last seen three years ago carries about 1/256 of last month's weight
  — labelling it is real work that moves nothing. The picker offers 3/6/12
  months, the scoring window, or everything, and reports how many older
  merchants (and how many dollars) the window is hiding. Labels still apply to
  every matching row however old; only which merchants are *offered* changes.
- **Custom distributions are now actually settable.** The custom policy was
  wired through the engine and the store but had no UI, so it silently behaved
  like focus. Selecting it puts a live $/mo box on every incomplete rung; the
  amounts are read as a ratio rather than a cap, so the whole spare pool is
  always allocated, and the note shows the resulting percentages.
- **"Getting there sooner" now answers a date with named things to give up.**
  Pick a target month and Doug works out what the goal must receive per month,
  what it already gets, and the smallest set of discretionary items that covers
  the gap — "Dining $180/mo, Subscriptions $16/mo" rather than "find another
  $196". Only wants are ever proposed: essentials and loan payments are
  excluded by construction, so if the listed cuts fall short the answer is that
  the date is out of reach, said plainly and with the size of the gap, rather
  than a suggestion to cut into rent. Unrecognised categories are offered but
  flagged, because some of that is certainly essential and the app cannot tell
  which.

## 1.4.0 — the goal ladder

- **New Goals page: one priority ladder over debts *and* savings goals.** The
  debt snowball — minimums everywhere, everything spare at one target, roll the
  payment into the next when it clears — normally stops at the last loan, and
  the freed money quietly disperses back into ordinary spending. Here loans and
  goals sit in a single ordered list and the same mechanism runs past the end of
  the debts: the car payment becomes the emergency fund, which becomes the new
  computer. Reorder with ▲/▼; the ladder is what decides where money goes.
  - Three splits, because the honest answer depends on temperament rather than
    arithmetic. **Focus** puts every spare dollar on the top rung (fastest to
    clear, the classic advice). **Weighted** splits by 1/rank so lower goals
    still visibly move — slower overall, but a goal that hasn't moved in two
    years is a goal people abandon, and an abandoned plan returns nothing.
    **Custom** takes explicit amounts.
  - **Goals share one pot and fill in priority order.** Three cash goals against
    one balance used to be three goals all reporting themselves part-funded off
    the same money. The top goal consumes the cash first now, which is what
    having a priority means.
  - **The snowball panel** dates each hand-off: *Mar 2028 — Card debt paid off →
    $150/mo rolls into Emergency fund*. **Getting there sooner** costs extra
    saving in months off the next target rather than dollars, because "save
    $100/mo more" is an instruction nobody follows and "seven months sooner" is
    a reason to.
  - **Add emergency fund…** sizes the goal from your own essential spending and
    puts it at the top — the one target mainstream guidance is unanimous about.
  - Loan minimums keep flowing whatever their rung: a small loan can retire
    before a large top-priority goal, and that is correct, not a bug.
- **Amounts are entered right-to-left, like a card terminal.** Typed digits fill
  in from the right against a fixed decimal point: `1234` is `$12.34`, `123456`
  is `$1,234.56`. There is no longer a moment where the field holds a
  half-finished number wrong by a factor of a hundred — which is how `71520.00`
  went in wrong repeatedly. Typing the amount out in full still works: the
  decimal key is ignored rather than rejected, so `1234.56` delivers the same
  six digits. Rate fields keep ordinary typing; entering `6.4875` as an APR is
  not the same task.
- **Elements within a page can be dragged to resize.** Dashboard, Insights,
  Goals and Forecast are built on splitters now, so the divider between any two
  panels is grabbable — shrink the notes to give the chart the room, then drag
  it back. Handles highlight on hover, and panes have a minimum size so a stray
  drag cannot make one vanish with no way to get it back.

## 1.3.0 — first round of family feedback

Everything here came from watching someone who did not write the app try to
use it.

- **Charts no longer scroll into nowhere.** Every timeline is now bounded to
  its own data: you cannot pan past the first balance or the end of the
  horizon, cannot zoom out into empty space, and cannot zoom in past a
  three-week window. The tester got lost scrolling and had no way back, because
  once the data is off screen nothing on the axes says which direction it went.
  Reference floors are pulled into the bounds when they are near the data and
  left out when they are a full chart-height away — a $0 line below a $500k
  projection costs every pixel of detail and tells you nothing.
- **Forecast charts lead with the projection.** History was pinned at a year
  regardless of horizon, so a 6-month projection was drawn at a third of the
  width with two thirds given to the past. History now scales with the horizon
  (30%, floor 45 days, cap 366), so the thing being asked about is the thing
  you see.
- **APR takes four decimal places.** Real loan paperwork quotes 6.4875%, and
  rounding that to 6.49% moves a long balance visibly. Entry and display both
  keep four places and trim trailing zeros, so 7% still shows as `7%`.
  Return/volatility assumptions stay at two — they are guesses, not statements.
- **Forecast page survives a narrow window.** The control column was pinned at
  374px, so shrinking the window took the space out of the charts alone until
  the cards could not shrink further and overlapped the column beside them. The
  two columns are now a splitter, and chart legends wrap onto extra rows via a
  new `FlowLayout` instead of forcing their parent wider — a nine-entry legend
  in a `QHBoxLayout` was on its own enough to overflow the page.
- **Transactions loads 25 rows, then more on request.** Every row carries a
  live category picker, so rendering thousands meant building thousands of
  widgets before the page would paint — and a list that long is not readable
  anyway. There is a *Show N more* / *Show all* pair and a **Show** filter
  (30 days / 90 days / 12 months / all time / since a date you pick). Changing
  any filter returns to the first page.
- **Loans and investments can be imported from a CSV like every other account
  — and the real reason they couldn't.** `open_import` routed on "are there any
  cash accounts?", so owning a chequing account made every loan and investment
  unreachable from File → Import CSV: the cash importer opened and its account
  list, cash-like only, simply did not contain them. The account picker now
  comes first and routing follows the type. *Update from CSV…* on the Accounts
  page routes the same way instead of claiming the account has never been
  imported.
- **…and those accounts now accept an activity export, not just balances.**
  Lenders mostly export what a bank exports — dated payments and charges, not
  a balance column. `ingest.balances_from_activity` integrates the balance
  history out of those flows and pins it to the balance you entered, the same
  way a cash ledger is anchored. The importer auto-detects which shape of file
  it was handed, previews the reconstruction, and offers a direction toggle for
  exports that sign amounts the other way. Principal-only: interest that never
  appears as a row is not invented, and the preview says so.
- **Clicking an amount field selects what's in it.** A spin box showing `0.00`
  behaved like a text field — clicking dropped a caret next to a zero the user
  then had to notice and delete, which is how `71520.00` got entered several
  times and landed wrong. Focus or first click now selects the value so typing
  replaces it. Clicks on the step arrows still step.

## 1.2.0 — Financing with Doug

- **Renamed to Financing with Doug.** Window, splash, About dialog, entry point
  and PyInstaller spec (`packaging/doug.spec`). Doug's origin story is in the
  About box; clicking the version number in the header gets Doug's opinion on
  something; the splash cycles through what Doug is currently doing. Doug is
  still not a financial advisor.
- **Splash now stays up long enough to read.** It was flashing past because
  startup is fast. `Splash.hold()` keeps it for a minimum lifetime (2.6s,
  `--splash-seconds` to change) while turning the event loop, so the window
  paints and the status line animates instead of the thread blocking on sleep.
- **Window no longer resizes itself.** `minimumSizeHint` was computing to
  ~2139x1194 — a `QStackedWidget` adopts the largest size hint among its pages,
  and the charts and cards added up — so the window was forced open past
  whatever size you set, and moved again on every page or view change. Fixed
  with an explicit `setMinimumSize(980, 620)` (an explicit minimum takes
  precedence over the hint), `Ignored` size policies on the stack and pages, and
  by driving the view switch with layout stretch factors rather than changing
  chart minimum heights. Verified stable across all six pages, all four chart
  views and the series toggles.
- **Floor labels were being clipped.** They sat at 3% along the line, directly
  on top of the y-axis tick labels. The three floors are now staggered at 90%,
  66% and 42% so they clear the axis and cannot overlap each other, and are
  anchored above the line rather than straddling it.
- **Emergency-fund and starter-buffer lines toggle independently** from the
  chart legend, on both the forecast cash chart and the dashboard history
  chart, with the state surviving a re-run.

## 1.1.0 — chart controls & packaging readiness

- **Every chart series can be switched off.** The legend is now the control:
  each entry has a checkbox beside its swatch, covering the two Monte Carlo
  bands, the median, history, the baseline overlay, all three floors, and goal
  lines. Choices survive a re-run — `SeriesRegistry` re-asserts them after the
  clear-and-redraw. The same toggles are on the dashboard history chart.
- **Forecast page decluttered.** A view picker switches between cash + net
  worth, either alone, or analysis only; the analysis panel has its own
  checkbox. A chart shown on its own grows to fill the column instead of
  sitting in a third of it.
- **Control column folds.** Scenario, debt, what-if events and goals are now
  collapsible cards — debt, events and goals start collapsed, since most people
  set them once. As a side effect the `&&` in two card titles now renders as a
  single ampersand, which it never did in a QLabel.
- **Packaging: fixed a latent blocker.** `demo.py` located `sample_data/`
  relative to `__file__`, which breaks in a frozen bundle. `util.resource_path`
  now resolves through `sys._MEIPASS` when present, so the same call works from
  source and from an executable. Verified by simulating a bundle.
- **Startup splash.** Drawn in code rather than loaded from an image, so the
  build needs no extra asset. Reports progress while the database opens and the
  interface is built, and hands off from PyInstaller's bootloader splash if one
  is present. `--no-splash` disables it.
- **`packaging/ledgerline.spec`** ships ready to build, with the data-file
  mapping, pyqtgraph hidden imports and a bundle-size exclude list already
  worked out. Argument parsing is now tolerant of OS-supplied flags, which
  macOS passes to bundled apps.

## 1.0.0 — forecast analytics

- **Backtest.** `File`-free, on the Forecast page: refit the projection at a
  past date using *only* data that existed then, and score it against what
  actually happened. Three lookahead leaks are closed explicitly — recurring
  patterns are re-detected as of the cut-off, the behavioural bootstrap is
  truncated, and starting cash comes from the reconstructed history rather than
  today's balance. Only cash is scored, because cash is exactly reconstructable
  from the ledger while loan/investment balances aren't retained historically.
  Reports coverage of the 80% and 50% bands, typical miss, and bias.
- **Bootstrap now carries parameter uncertainty — found by the backtest.**
  Resampling weeks independently made week-to-week noise average out like
  √t, so the one-year band collapsed to a few percent: it implicitly asserted
  the historical mean weekly net was known exactly. It is estimated from a
  finite sample, with standard error s/√n. Drawing one drift offset per path
  and holding it adds the term that grows *linearly* in t. Before the fix,
  reality fell inside the nominal 80% band **1%** of the time; after, **92%**
  on a well-trained window.
- **Sensitivity (tornado).** Nudges each lever ±20% independently and ranks by
  swing in ending net worth. Deterministic-only, so it runs in well under a
  second. On the demo data: income $83k swing, housing $26k, groceries $11k,
  dining $6k — an honest ordering of what actually moves the outcome.
- **What-if events.** Dated one-off shocks (new car, medical bill, bonus, job
  gap) applied to cash on the day they land, with per-event enable/disable.
  A $28k car 200 days out moves the demo from 0% to 100% probability of going
  negative — the kind of question a smooth trend cannot answer.
- **Runway counter.** "Cash covers 5.4 months of essentials at today's
  balance", shown beside the shortfall risk.
- **Fat-tailed investment shocks.** Student-t (ν=5) innovations rescaled to
  preserve each account's calibrated volatility. Mass beyond 3σ rises from
  0.26% to 1.19% — roughly 4.5× — so the bad paths are no longer quietly
  understated by the Gaussian assumption.

## 0.9.0

- **New category: Charitable donation.** Keyword rules cover named charities,
  religious giving, crowdfunding and pledge drives. Bare "FOUNDATION" and
  "OFFERING" were deliberately left out — they catch bookshops and cosmetics —
  so only anchored variants ("COMMUNITY FOUNDATION", "RELIEF FUND") match.
  Giving gets its **own taxonomy bucket** rather than being folded into wants:
  calling a tithe or a monthly charity commitment "frivolous" is a value
  judgement most people would reject, and it would drag the habits grade down
  for behaviour nobody considers a spending problem. It counts toward total
  spending and shows as its own slice in the composition chart, but stays out
  of the frivolous-to-essential ratio.
- **Forecast charts swapped.** Net cash is now the large chart on top, net
  worth the shorter one below. Cash is the account that actually runs out, and
  every floor below is a cash concept — net worth can look healthy while the
  chequing account is empty.
- **Reference floors on the money charts.** A thick red line at $0 (the line
  not to cross), a dashed amber line at the $1,000 starter buffer, and a dashed
  teal line at the emergency fund. The fund is **computed from your own
  essential spending** — bills, groceries, insurance, medical, fuel and loan
  payments, recency-weighted — not a generic figure, and the month count is
  adjustable (1–12, default 3).
- **Monte Carlo shading is now labelled.** A legend under each chart spells out
  that the outer band is 80% of outcomes (P10–P90), the inner band 50%
  (P25–P75), and the solid line the median — plus the floors and history. An
  unlabelled gradient invites people to read the median as a prediction rather
  than as the middle of a distribution.
- **Shortfall risk.** `run_forecast` now reports the probability that cash dips
  below each floor *at any point* in the horizon, the worst-dip percentiles,
  and the first date at which 1 in 10 paths are underwater. A median line that
  never goes negative can sit on top of a distribution where a quarter of paths
  do; percentiles answer "where do I end up", this answers "how likely am I to
  run out on the way".
- **Taller table rows** on Transactions (38px), Recurring and Review
  uncategorized (36px), so descriptions and inline pickers are no longer
  clipped.

## 0.8.0

- **Score rebuilt as a benchmarked quadrant model.** Two sub-scores, each
  piecewise-linear through published-guidance anchors: habits from the
  frivolous-to-essential ratio (FESR), where the 50/30/20 ceiling of 0.60 scores
  exactly 5/10, and means from the savings rate, where the 20% target scores
  8.5/10. Combined 60/40 with an interaction penalty that only bites when both
  are poor. The four cases now land where they should:
  high FESR + deficit → F; high FESR + high net → B−; low FESR + low net → B;
  low FESR + high net → A. A deepening deficit keeps lowering the score instead
  of plateauing.
- **Uncategorized spending no longer counts as frivolous.** It was inflating the
  ratio and punishing people for spending the app had simply failed to label —
  some of which is genuinely essential. It is now excluded from both sides of
  the ratio and reported separately, with the grade marked *provisional* above
  25% unknown.
- **Recency weighting everywhere.** The hard "last 3 complete months" window is
  replaced by exponential decay with a 3-month half-life over 24 months, so
  last month dominates, six months ago counts a quarter, and two years ago is
  noise. No more cliff where a large purchase silently stops counting.
- **Suggestions ranked by real dollars.** Every lever is costed first and
  ordered afterwards, and nothing is described by position unless it holds that
  position. Fixes prose like "your second-largest after subscriptions" attached
  to $500/mo of travel when subscriptions were $35/mo.
- **Review uncategorized (active-learning queue).** Transactions collapse to far
  fewer merchants than rows, so the new dialog lists unlabelled *merchants*
  ranked by how much labelling each is worth — total dollars, weighted toward
  recent and recurring spend. One decision fixes every past and future charge
  from that merchant.
- **Merchant-similarity propagation.** Character 3-gram Jaccard with a leading-
  token gate and payment-processor prefix stripping, so "SQ *BLUE BOTTLE 0042"
  matches "BLUE BOTTLE COFFEE" while "BLUE BOTTLE" stays apart from "BLUE
  CROSS". Calibrated on realistic pairs; Jaccard was the only measure of three
  that separated cleanly. Runs after labelling to reach merchants never touched.

## 0.7.0

- **Snapshots button fixed.** `SnapshotManagerDialog._reload()` was called five
  times — including from `__init__` — but never defined; its body had been
  absorbed into `_import_csv`. Constructing the dialog raised `AttributeError`
  immediately, so the button did nothing. Add / edit / delete now work, and the
  dialog is available for **every** account type rather than only loans and
  investments.
- **Snapshots mean something on cash accounts.** The newest snapshot at or after
  the account's balance date becomes the anchor the transaction ledger is
  reconstructed from (`history.cash_anchor`), so a snapshot is how you correct
  drift after an import that didn't reach far enough back.
- **Manual re-categorisation on the Transactions page**, three ways: a picker in
  each row's Category cell, a right-click menu on a selection, and the footer
  batch control. All routes go through one method.
- **Corrections are learned.** New `category_feedback` table and `learning.py`.
  Every correction is stored as a training label (normalised key, raw
  description, amount, account type, old and new label, timestamp).
  `LearnedRules` applies them immediately as an exact-match memory ahead of the
  keyword rules, so re-importing a merchant you have already fixed keeps your
  label. `CategoryModel` is the seam a trained classifier drops into;
  `training_frame()` and `coverage()` expose the corpus and report when there is
  enough of it to be worth modelling. See `ml_notes` in `learning.py`.
- **Transactions page crash fixed.** A stored date not matching the column's
  inferred format read back as `NaT`, and `_render` called `.strftime()` on it
  unguarded. `NaT.strftime()` raises, and an exception escaping a Qt slot aborts
  the process — clicking "Transactions" killed the app. Hardened at four levels:
  `store.transactions()` parses with `errors="coerce"`; `add_transactions`
  normalises on write and skips unparseable rows; `util.fmt_date` degrades to a
  placeholder; and page refresh/render are wrapped so a bad row shows a message
  instead of taking the page down.
- **`sys.excepthook` in `run.py`** shows a dialog with the traceback instead of
  letting the window vanish silently.
- **Balance-history CSV import for loans and investments** is reachable from the
  main import path: `File → Import CSV` routes by account type, and
  `File → Import balance history` is a dedicated entry.
- **Habits score rebuilt** around the non-essential-to-essential ratio
  ρ = (discretionary + incidental) / essential, with net income as a bounded
  ±2-point adjustment. Uncategorised spending now counts as non-essential.
  Replaces the old discretionary-over-income measure, which ignored incidental
  spending and compared wants to income rather than to what life actually costs.
- **`finfore/__init__.py` was empty** but `main_window` imports `__version__`
  from it — the app could not start at all. Now defines it.

## 0.6.1 — correctness fixes
Seven bugs, four of which silently produced wrong numbers rather than failing.

- **Uncategorized income was lost and cancelled real spending.** `categorize()`
  assigns `Other income` to every inflow that matches no keyword rule
  (freelance, reimbursements, gifts), but the Insights taxonomy didn't list it
  as income. That money was dropped from income *and* netted against
  uncategorized outflows in the incidental bucket, so income, spending, savings
  rate, discretionary burden, the habits score, and the donut were all wrong for
  anyone with irregular inflows. The taxonomy now derives from
  `categorize.INCOME_CATEGORIES`, and incidental counts outflows only.
- **Credit-card balances counted as both cash and debt** on the dashboard, so
  `cash + investments − debt` didn't equal the reported net worth.
- **Unlinked loan payments were charged twice** — once by the amortization
  engine and again as a generic recurring outflow — overstating monthly cash
  burn by the full payment. Now charged once, with a warning prompting the user
  to link it.
- **Deactivating a recurring pattern barely changed the forecast.** Only active
  patterns were withheld from the behavioral bootstrap, so a deactivated item's
  history was readmitted as variable spending. All known patterns are now
  withheld.
- **Month-end bills were anchored to mid-month.** Day-of-month clustering took a
  plain median across the 31→1 wraparound, so days `{1, 2, 30, 31}` yielded day
  16. The median is now taken in a shifted frame.
- **A single malformed amount aborted an entire import.** `parse_amount` raised
  on trailing-minus (`45.00-`) and other odd cells, and silently misread
  comma-decimal locales (`1.234,56` → 1.23456). It now handles both conventions
  and returns `nan` for anything unparseable, dropping the row instead.
- `update_recurring()` with no fields raised a SQL syntax error; now a no-op.
  `update_snapshot()` rolls back after a constraint violation.
- Suggestions no longer label the second-largest category "your largest"; the
  housing-note threshold is a named constant.
- Regression tests added for all of the above.

## 0.6.0
- **Insights page** — spending composition donut (essential / discretionary /
  incidental, subscriptions carved out), a habits score (0–10 + letter grade,
  weighted toward habits so circumstances aren't penalized), and dollar-ranked,
  non-judgmental reduction suggestions.
- **Snapshot history import** — bulk-import a balance-over-time CSV for a loan
  or investment account (date + balance columns), upserting by date and
  advancing the account's current balance to the newest row.
- **One-click re-import** — the column mapping used for an account's CSV is
  remembered; "Update from CSV…" imports a newer export with no re-setup
  (idempotent, so only new rows are added).
- Snapshot edit/delete, recurring-pattern delete, and goal ETAs (from prior work).

## Earlier (unversioned)
Accounts and balance-sheet modeling, CSV transaction import with debit/credit
and credit-debit-indicator sign handling, recurring detection, Monte Carlo net-
worth forecast with scenarios and goals, dark instrument-panel UI.
