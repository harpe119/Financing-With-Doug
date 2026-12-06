# What's new

Plain-English notes about each version, for anyone using the program. (If you
want the engineering detail — why a number is calculated the way it is, what
was tested — that's in `CHANGELOG.md` instead.)

These notes are what appears in the window when the app tells you an update is
available, so it's worth keeping them readable.

---

## 2.2.0 — split transactions, notes, category trends, learned rules, and Clippy Doug

- **Split transactions across multiple categories.** On **Accounts → Transactions**,
  select a transaction and choose **Split…** (or right-click → **Split transaction…**)
  to divide one purchase across two or more spending categories with optional
  notes per line. Your bank ledger keeps the original amount untouched, while
  **Spending**, **Monthly budget**, reports, and filters reflect each split
  category automatically.
- **Searchable transaction notes.** Select any transaction and choose **Add note…**
  to jot down what a purchase was for. Notes appear right under the description,
  in **Transaction details…**, and match when you search the ledger.
- **Learned category rules manager.** Open **Edit → Learned category rules…**
  (or **Tools → Learned category rules…** on Transactions) to inspect every
  merchant rule Doug has learned, change a category inline, apply a rule to past
  matching transactions, or delete rules for broad retailers. Everything supports
  **Ctrl+Z** undo.
- **Export transactions to CSV.** Choose **File → Export transactions to CSV…**
  to save your cleaned, categorized ledger — including notes, reimbursements,
  and expanded split categories — in a spreadsheet-ready file.
- **Category trends and year-over-year spending comparisons.** Under **Home →
  Spending**, open **Category trend over time** to chart any category over 6, 12,
  or 24 months with a dashed average line, or open **Spending comparison** to
  compare **Year-over-year**, **Last 3 mo vs. prior 3 mo**, or **Last month vs.
  prior month** side by side.
- **Clearer bank-synced balances and faster startup.** **Accounts → Balances**
  now shows when each linked account last synced and compares Doug's posted
  balance against your bank's latest reported balance. In **Update balance**,
  click **Use bank balance** to fill it in with one click, or turn on
  **Automatically update this balance during bank sync** per account (handy for
  loans and investments). On Windows with a linked WSL bank ledger, choose
  **File → Open linked bank ledger on startup** so it opens automatically next
  time.
- **Goal-to-account allocation signpost.** Before your first savings goal is
  created, **Plan → Goals** now shows where account-by-account goal allocation
  lives and which cash accounts are ready to assign.
- **Clippy Doug & harmless Easter eggs.** Turn on **View → Doug assistant** to
  summon a cartoon orangutan in big thick glasses who tracks your cursor,
  comments on the page you're viewing, and can be dragged anywhere in the window
  (off by default). Clicking the version number in the header also brings back
  Doug's unsolicited wisdom — plus a few hidden surprises for the curious.

## 2.1.0 — net worth history, spending periods, and what-if events

- **Startup.** Doug shows a splash screen while it opens your ledger.
- **Overview.** Net worth history is the first chart you see. The balances below
  show how your net worth adds up. Open **Show outlook and items to review**
  for the 90-day estimate, changes to recurring bills, and items that need attention.
- **Spending.** The larger donut shows where your money went in a typical month.
  Choose 1, 3, 6, 12, or 24 full calendar months. The donut, habits score, and
  transaction breakdown use that period. You can still see spending for a
  period with no recorded income.
- **Monthly budget.** Select **Edit** beside an estimate to enter your own
  monthly amount. The amount left or over budget stays visible as you scroll.
  Select **Save monthly budget** when the figures are ready to use.
- **Forecast.** Select **What-if events** in Simple view to try a purchase or a
  change in income. In Everything view, the event editor opens at the top of the
  controls. The forecast now shows where its bills, pay, and variable spending
  come from and whether it uses your saved monthly budget and Goals funding.
- **Graph colors.** Open **View → Graph line colors** to choose colors for
  cash, net worth, debt, and other line groups. Doug remembers your choices.
  **Restore theme colors** brings back the defaults.

## 2.0.0 — automatic bank syncing, loan activity tracking, and steadier category menus

- **Automatic bank syncing via a private setup file.** If you receive a private `.fwdinvite` setup file, install this update and double-click the file. Confirm the prompt, then choose **Connect a bank** to sign in through your browser and pick which checking, savings, credit card, or loan accounts to sync. Sandbox test files open a separate test ledger (reopen anytime under **File → Open Sandbox bank test…**); real-bank files sync directly into your normal Doug ledger when Doug opens and every 30 minutes. You can delete the `.fwdinvite` file afterward. Existing CSV imports and reviewed categories are preserved, and any uncertain matches or bank corrections wait for your review under **File → Review bank changes…**.
- **Loan balances and activity on Dashboard.** Connected loan accounts record bank-reported principal balances and mark posted loan activity directly on the Dashboard history chart.
- **Steadier category dropdowns and window fit.** Category menus now scroll cleanly within the window instead of spilling off-screen, categorizing uncategorized transactions no longer crashes the app, and the main window fits more comfortably on smaller screens.
- **WSL linked bank ledger on Windows.** If you already run the real-bank pilot in WSL on the same PC, choose **File → Open linked bank ledger…** to sync a Windows copy using the existing connection.

## 1.22.2 — clearer cash forecasts and faster transaction review

- **Cash and net worth on one graph.** On Forecast → Projection, choose
  **Cash + net worth** to compare both on the same dates and dollar scale.
  Changing the display keeps your zoom; **Reset axes** fits the selected data.
- **See bank cash or free cash.** Under Forecast's **Goals → Cash to show**,
  **Bank cash** includes money set aside for goals. **Free cash after goal
  funding** subtracts cash earmarks and planned reserves. With your plan
  enabled, spending less increases projected bank cash; setting money aside
  for a goal leaves that money in the bank. Cash warnings always use bank cash.
- **Protect your transaction reviews.** Automatic category updates now preserve
  reviewed categories and review dates. CSV import summaries distinguish
  existing reviews kept from new transactions needing review. A remembered
  category can classify a new purchase, but that purchase still needs review.
- **Review transactions with the same name together.** In Accounts →
  Transactions, select one entry and choose **Review same name…**. Inspect the
  matching entries, check the ones that belong together, and apply a category.
  Chipotle purchases can be reviewed together as Dining, while Delta's Travel
  and Business entries can stay separate. Existing reviews are kept, and the
  batch can be undone in one step. Remembering a category for future imports
  is optional and is disabled when matching merchant descriptions have
  conflicting categories or business entries.

## 1.22.0 — easier to find your way, and a light mode

- **Five places instead of seven.** The sidebar is now Home, Accounts, Bills &
  payday, Plan and Forecast. Related pages sit together as tabs: Transactions
  is under Accounts, and Goals and the monthly budget are both under Plan.
  Dashboard is now called Home.
- **Home answers first.** It opens on one sentence about where your cash is
  most likely headed, then the numbers behind it, then your net worth chart.
  Anything that needs a look is listed at the bottom, with a button that takes
  you straight to it.
- **A light mode.** Choose **View → Appearance → Light** if the dark screen is
  hard to read where you sit, or **Match my computer** to follow your computer's
  own setting. It changes at once and you stay exactly where you were.
- **A gentler first day.** A new copy of Doug walks you through three steps:
  add your accounts, import a statement, see where you're headed. Pages that
  have nothing yet say what will appear there and what they need. When you
  import, Doug first tells you in plain words what it read from your file (how
  many transactions, which dates, money in and out) so you can check it against
  your statement before anything is saved.
- **Honest when it doesn't know enough.** With only a few weeks of statements,
  Home and Forecast say it's too early to tell instead of guessing. If your
  newest statement is more than a month old, they say so and show the date
  they're going by.
- **A calmer Forecast.** In Simple view the Forecast page shows the answer and
  the chart. **Try a change** opens the few controls most people need, and the
  result updates by itself.
- **Smaller things.** Today is circled on the calendar. Dates read like
  "Oct 20, 2026". Spending is grouped as Needs, Wants and Giving everywhere. The
  Monthly cash flow chart no longer slides up and down when you drag it. The Tab
  key no longer gets stuck on a chart or a hidden tab bar.
- **Fix a goal entry made by mistake.** In Goal activity, select an entry and
  choose **Delete activity…** to remove it as if it was never recorded. Each kind
  of activity (Set aside money, Locate existing savings, Spend toward goal,
  Release savings) now says in one sentence what it does.
- **A user manual.** **Help → User manual (PDF)** opens the complete manual,
  with worked examples, in your PDF reader. The Track record video is shorter
  and plainer.

Your financial records remain stored separately from the program. Forecasts are
estimates from your recorded history, not promises.

## 1.20.0 — clearer forecasts and spending you can trace

- **Two silent explanation videos.** The Forecast video shows how your recorded spending weeks build possible futures. Progress has a separate video showing how saved forecasts compare with later balances and how weekly spending changes are measured. Both use the program's calculations with fictional example data.
- **See what makes up your spending.** On Dashboard → Spending, open How this works to expand Income, Necessities, Wants, Giving, and Unknown into categories and individual transactions. Dates, refunds, month weights, and each transaction's contribution explain the monthly totals.
- **Choose the history that fits your life now.** Advanced Forecast controls let you select how far back the simulation samples spending weeks. After a new job or move, you can also re-estimate regular income and bills from that period.
- **Separate reimbursable business spending.** Business (reimbursable) purchases are excluded from personal spending, scores, and behavioral predictions. A reimbursement marked inside a paycheck is excluded from personal income.
- **Clearer everyday controls.** Transactions and Forecast have improved layouts, readable amounts, and controls that fit smaller windows. Forecast shows the cash verdict and the dollar effect of spending changes, with guidance for first-time setup and clearer recovery when a calculation fails.
- **More transparent goals and accounts.** Goals explains the calculation behind Spare /mo. Account views show balances, terms, and the dates behind them more clearly.

Financial records remain stored separately from the program. Forecasts are estimates from recorded history; a wider or narrower band does not establish prediction accuracy.

## 1.18.2 — easier to find things

- **"Check for updates" is now a button along the top of the window**, next to
  *File*, *Edit* and *Help*. It used to be tucked inside the Help menu, which is
  a silly place for the one button anyone actually gets told to go and press.
  One click, and it always tells you something — including "you're up to date".
- **The front page has been rewritten for people, not programmers.** If you were
  sent a link to download this, the page you landed on now explains what Doug
  actually does, how to install it, how to get your bank's file into it, and
  what each of the eight pages is for — in plain sentences, without the
  mathematics. (The mathematics is still there, just on its own page now, for
  anyone who wants it.)

Nothing about your accounts, transactions or goals changes in this update.

## 1.18.1 — a small one

- **The explainer video stops disappearing.** The short video behind ▶ **Explain
  me** on the Forecast page ends on a few lines of text, and the window used to
  go blank the instant it finished — right when there was something to read.
  It now stays on that last frame until you close it, and the Pause button
  becomes **Replay**.
- **Doug has learned some facts about orangutans.** Click the version number in
  the header. That's all that does.

## 1.16.0 — the first proper release

This is the first version you can just **install**. Download the setup file,
double-click it, click through, done. It doesn't ask for an administrator
password and it puts a shortcut on your desktop.

**It keeps itself up to date.** Doug checks once a day whether there's a newer
version and stays quiet unless there is. When there is, it shows you what
changed and offers to install it — you click one button and it handles the
rest. You can also check any time from the **Check for updates** button along
the top of the window.

Your information is never touched by an update. It's kept separately from the
program itself, so updating — or even uninstalling and reinstalling — picks up
exactly where you left off.

### Things that should make it easier to use

- **It starts simple.** The header has a **Simple view / Everything** switch.
  Simple hides the more technical panels and leaves the pages to what most
  people want. Nothing is lost — flip it any time, and it remembers.
- **A "For nerds" button** on the Forecast, Progress and Insights pages. The
  pages themselves now say things in plain sentences; if you want the
  statistics behind a number, they're one click away instead of in your face.
- **The dashboard tidies up.** The two lower charts fold away with the little
  arrow beside their titles, so the net worth history can have the whole page.

### Things Doug now notices

- **When a bill quietly goes up.** Nobody spots a subscription going from
  $15.49 to $19.49. Doug compares each recurring charge against its own past
  and tells you on the dashboard when one has moved — without pestering you
  about bills that naturally vary, like electricity in summer.
- **The difference between being short and being in trouble.** Dipping five
  dollars below zero on a Thursday used to get the same warning as genuinely
  running out of money. Now it says which one it is, and when it's a timing
  problem, **What's causing this?** shows the bills involved and offers to move
  one past payday.

### Something you can share

**File → Save a month in review** writes one finished month to a single page:
where you stand, what came in and went out, where it went, and the year ahead.
It's an ordinary web page, so it opens on any computer and Ctrl-P turns it into
a PDF you can send to someone.

---

*Everything stays on your own computer. Nothing is uploaded anywhere, and the
only time the program uses the internet at all is to ask whether a newer
version exists.*
