# Connecting a bank to Financing with Doug

Implementation plan for the v1.22.3 desktop application, reviewed December 1, 2026.

The proposed first release lets a user select **Connect a bank**, sign in through Plaid or the bank in their browser, and choose which accounts to bring into Doug. When Doug next opens, it checks for new activity and updates the same ledger the user already reviews. A user who has years of CSV history should be able to connect that account without rebuilding it. CSV import remains available for older records, unsupported institutions, and offline use.

## What FWD can reuse

| Current behavior in the checkout | Design consequence |
| --- | --- |
| [First-use setup](../finfore/ui/first_use.py) asks the user to create an account and then import a statement. The [main window](../finfore/ui/main_window.py) routes cash and card accounts to a transaction importer and loans and investments to a balance-history importer. | Offer bank connection directly from first use and Accounts. Support U.S. dollar checking, savings, and credit cards in the pilot. Loans and investments continue to use their existing workflows. |
| [CSV ingestion](../finfore/pipeline.py) parses a file, checks historical posting-date changes, and calls [the store](../finfore/store.py) to apply repairs and categorize new rows in one transaction. The store also saves the CSV column mapping. | Add a bank-feed entry point. Share categorization, ledger writes, and post-import processing where their behavior agrees. Keep CSV parsing, column mappings, and import reports specific to files. |
| [Overlap matching](../finfore/import_matching.py) uses row hashes and counts to handle repeated purchases and suppressed rows. Goal activity, reimbursements, and review decisions depend on local row identity. | Add a separate mapping from bank transaction IDs to local row IDs. Attaching a provider identity to an existing purchase should preserve its row ID, import hash, and user decisions. |
| [Balance history](../finfore/history.py) reconstructs daily closes from posted entries and a dated closing balance. [Undo](../finfore/undo.py) restores a whole SQLite snapshot, and backups copy the database. | Store the applied sync position with the ledger. Keep credentials outside the database. Treat a balance reported during the day as an observation with an as-of time. |

## How the connection works

1. Doug requests a one-time connection session from a small FWD-operated HTTPS service. The service binds the session to the authenticated owner and their ledger. For the single-device pilot, pair the installation once with an expiring invitation and keep its revocable credential in Windows Credential Manager. Give the local database a distinct ledger ID. Demo databases cannot pair. A restored backup on a different computer requires fresh authorization.
2. The service creates a Plaid Hosted Link session with `/link/token/create`, requests only `transactions`, and returns the Hosted Link URL. The desktop opens the default browser. Bank sign-in, MFA, and consent take place there. Doug polls its own service for completion. The service verifies Plaid's `SESSION_FINISHED` webhook, recovers a missed result through `/link/token/get`, and exchanges the public token once through `/item/public_token/exchange`. A browser redirect alone cannot establish success. [Hosted Link](https://plaid.com/docs/link/hosted-link/) · [Webhook verification](https://plaid.com/docs/api/webhooks/webhook-verification/)
3. The service stores the encrypted Plaid access token against the owner and bank connection, called an *Item* by Plaid. Keep the Plaid secret in a server-side secret manager. Authorize every status, account, sync, and disconnect request against its owner. Return only the selected accounts' necessary data to Doug over HTTPS. Use opaque connection IDs in the desktop database. Exclude tokens, Hosted Link URLs, and financial payloads from logs and crash reports.
4. Doug shows each supported account's institution, name, type, and masked number. The user chooses **Use existing account**, **Create account**, or **Skip**. Require confirmation before attaching a feed to existing history. For a new account, ask for one dated posted closing balance when the feed cannot establish a reliable close. A user can read this value in online banking without downloading a file. Preserve the anchor on an existing account.
5. The service accepts verified `SYNC_UPDATES_AVAILABLE` notifications and records which Items have updates. On launch, while open, or when the user selects **Check for updates**, Doug asks for the changes after its last committed cursor. Initiate the first sync even before a webhook arrives. Display initial history loading, the actual date range received, last successful sync, offline status, and **Reconnect** when appropriate. Checking retrieves the activity Plaid has available. The optional paid on-demand refresh can be evaluated separately. [Transactions webhooks](https://plaid.com/docs/transactions/webhooks/) · [Transactions overview](https://plaid.com/docs/transactions/)

The pilot service can retain tokens, owner bindings, and notification state while processing transaction pages transiently. SQLite remains the durable copy of the user's ledger. FWD will need to document that the service processes selected bank data, even with transient processing. Establish who operates the service and how an owner recovers or revokes device access before inviting other users.

## Applying bank activity to the ledger

| Input or event | Proposed FWD behavior |
| --- | --- |
| First sync | Request up to 730 days when creating a new connection and start with an empty cursor. Show the period actually supplied. The first response can be empty while Plaid gathers history. Keep existing CSV history outside the supplied period. [Transactions API](https://plaid.com/docs/api/products/transactions/) |
| Posted transaction | Resolve the selected account explicitly. Negate Plaid's transaction amount to obtain FWD's signed flow. A $42 card purchase becomes −$42 and a $15 refund becomes +$15. Use Plaid's posted `date` as the ledger date and retain `authorized_date` separately when supplied. Quarantine missing or unsupported currency for review. [Transactions API](https://plaid.com/docs/api/products/transactions/) |
| Pending charge becomes posted | Keep pending activity outside balances, forecasts, and spending. A $40 authorization followed by a $48 posted restaurant charge contributes exactly −$48. Use `pending_transaction_id` when present. If the bank omits the relationship, independent pending and posted state still produces one posted charge. [Transaction states](https://plaid.com/docs/transactions/transactions-data/) |
| First overlap with existing CSV rows | Within the confirmed account, attach a unique, high-confidence one-to-one match using signed cents, posted date, and compatible reference or description. Two equal purchases, changed merchant text, conflicting dates, or a possible previously suppressed row can make identity ambiguous. Stage those cases for **Match existing**, **Keep both**, or **Exclude**. Show the proposed account impact before applying. Exercise overlap in both directions, including a later CSV fallback import. |
| Subsequent change or removal | Use the Item and provider transaction ID. Apply bank corrections in place and retain local categories and links. Flag dependent data that the correction invalidates, such as a reimbursement larger than the corrected deposit. A provider-only removal retires that row from posted calculations with an audit record. A removal that conflicts with independent CSV evidence or a user allocation goes to review. Persist deliberate exclusions by provider ID so retries respect them. |
| Interrupted or repeated sync | Read all pages from the same starting cursor. On a pagination mutation, discard the partial batch and restart from that cursor. In one local SQLite transaction, commit normalized changes for all mapped accounts, durable unresolved review entries, and the final Item cursor. Serialize application per Item and reject stale batches by checking the starting cursor. After an interruption, Undo, or backup restore, the local cursor travels with the ledger and permits replay. If replay is unavailable, rebuild the mapping through a reviewed resync. [Plaid pagination guidance](https://plaid.com/docs/api/products/transactions/#transactionssync) |
| Updated balance or derived views | Show bank-reported current and available balances separately from the dated posted close. Never install an available or intraday balance as a closing anchor automatically. Run the existing `refresh_derived` once after a changed posted batch. Skip it on a no-op. Retry a failed derived refresh independently of the committed batch. |

## Delivery sequence

| Milestone | Work | Evidence needed to advance |
| --- | --- | --- |
| 1. Prove the ledger change locally | Add the provider identity, account mapping, Item cursor, and review staging to a test database. Implement a feed adapter against synthetic Plaid-shaped changes. Start with an existing CSV checking account containing one reviewed purchase and one suppressed duplicate. | Linking preserves both decisions. A new deposit appears once. A correction, removal, duplicate delivery, or crash before commit produces the expected rows and cursor. Repeat with a clean database and the existing CSV suite. |
| 2. Complete one Sandbox connection | Build the minimal service and a developer-only **Connect a bank** action. Exercise browser completion, account selection, first sync, cancellation, expiry, and reconnect. Keep network calls off the Qt UI thread and serialize writes through the active store. | From the packaged Windows app, connect a Sandbox bank to a fresh ledger, close Doug, and reopen it. New posted transactions reach Accounts without a CSV. Repeat against an existing account. Verify that a second paired owner and a demo ledger cannot access the first owner's connection. [Plaid Sandbox](https://plaid.com/docs/sandbox/) |
| 3. Exercise the full connection lifecycle | Add automatic checks, durable review, offline status, retry with backoff, and Link update mode. Implement disconnect using `/item/remove` for the last mapped account and retain the local history by default. Distinguish unmapping one account from disconnecting the whole institution. On failed revocation, retry and show the outstanding state. Support disconnect even if the installation is lost. | Test pending-to-posted across pages, duplicate notifications, partial account revocation, repeated bank selection, update after reauthentication, and restore from an older backup. Confirm a disconnected Item stays revoked after Undo or restore. Check that install packages, backup files, and logs contain no usable Plaid credentials. [Link update mode](https://plaid.com/docs/link/update-mode/) · [Plaid billing and Item removal](https://plaid.com/docs/account/billing/) |
| 4. Run a limited real-bank pilot | Confirm Transactions access, target institution and OAuth availability, account-specific pricing, and production onboarding in the Plaid Dashboard. Set a pilot Item limit and name the operator responsible for billing, deletion, and service incidents. Update the README, first-use help, manual, and privacy disclosures before inviting users. | With consent, reconcile a checking account and a credit card across a completed statement period. Compare posted counts, dated flows, and closing balances to the statement to the cent. Explain every difference and verify that payment transfers do not inflate spending. Expand access only after reconciliation and successful reconnect/disconnect on Windows. [Plaid Launch Center guidance](https://plaid.com/docs/launch-checklist/) · [Plaid pricing and billing](https://plaid.com/docs/account/billing/) |

**First development change.** Implement milestone 1 as a small pull request with a synthetic feed and migration tests. Its acceptance example is a checking account with a confirmed $1,000 opening close, an existing −$40 CSV purchase, the same posted purchase in the bank feed, and a new +$100 deposit. The expected closing balance is $1,060 on both the first and second sync, with the original purchase ID and reviewed category intact. This establishes the ledger contract before credentials or hosted infrastructure are needed.

## Developer pilot in this checkout

The local importer and its acceptance tests are available in `finfore/bank_feed.py` and `tests/test_bank_feed.py`. They cover initial CSV overlap, replay, pending activity, corrections, review staging, and interrupted batches. Posted removals wait for a decision under **File → Review bank changes**. The packaged app still uses its existing import screens.

From the repository root, run the offline checks with the project Python environment.

```sh
python -m unittest discover -s tests -p test_bank_feed.py
```

For a live developer smoke test, supply `PLAID_CLIENT_ID` and `PLAID_SANDBOX_SECRET` to the runner's local environment, or save them under those names in an owner-only JSON file at `~/.config/fwd/plaid-sandbox.json`. Run the command below on a computer with a default browser and complete Hosted Link using a Plaid Sandbox test institution. The script polls for completion, exchanges the public token, imports supported USD accounts into a temporary database, reports a posted transaction count, and requests Item removal on exit. The disposable accounts use zero as a placeholder balance, so the exercise checks transaction delivery only. The desktop pilot below saves a connection across restarts. [Plaid Hosted Link](https://plaid.com/docs/link/hosted-link/) · [Sandbox testing](https://plaid.com/docs/sandbox/)

```sh
python -m scripts.plaid_sandbox
```

### Run the persistent desktop pilot

From a source checkout with the Sandbox credentials configured, launch the dedicated pilot ledger.

```sh
python -m pip install cryptography
python run.py --plaid-sandbox
```

Choose **Connect a bank (Sandbox)**, finish Hosted Link in the browser, and select one USD checking, savings, or credit card account. Map it to an existing pilot account or create one with a dated posted closing balance. Doug checks on launch and every 30 minutes while the linked pilot ledger is open. **Sync Sandbox bank** checks immediately. Its tooltip shows the last successful check in the current session. After a temporary network or service failure, Doug retries after 1, 2, 4, 8, 16, then 30 minutes, using the same saved cursor. Checks pause during modal dialogs and in demo ledgers. **File → Disconnect Sandbox bank** revokes the connection and retains imported history.

If a sync reports an expired login, choose **Reconnect Sandbox bank** in the header. You can also renew access through the File menu. Finish signing in with the same bank in the browser. Doug then syncs using the existing account mapping and saved transaction cursor. If you close the sign-in screen, you can try again. [Plaid Link update mode](https://plaid.com/docs/link/update-mode/)

When a sync flags a change, select **Review bank changes** in the status bar or the File menu. Compare the bank report with the posted transaction, select a decision, and check its signed effect before applying it. **Close** leaves undecided entries in the queue. A correction can retain the original transaction and category. A confirmed removal takes the entry out of posted activity. Linked reimbursements and goal activity must be reconciled before a removal or an amount or date change. **Undo** restores the ledger and its previous review decision together.

The pilot ledger lives at `~/.ledgerline/plaid-sandbox/ledger.db`. A local broker process calls Plaid, stores its encrypted access token under `~/.config/fwd/sandbox-broker/`, and keeps the encryption key in that directory. The local OS account controls both files. The ordinary desktop database and installer use their existing CSV workflow.

Run `python -m scripts.check_plaid_restart` for the opt-in live regression. It creates a fictional Sandbox Item, drives separate offscreen desktop processes through account mapping, restart, and disconnect, and compares posted rows across all three launches. It substitutes a Sandbox-created public token for interactive browser consent so the regression can run unattended. Its temporary ledger and connection are independent of the interactive pilot.

To exercise login renewal, add `--reconnect` to the restart check. This expires only the disposable test Item and requires one browser sign-in. The check compares the saved mapping and posted rows before and after renewal, restart, and disconnect.

### First real connection on the owner's computer

From the source checkout in WSL, run `../.venv/bin/python -m scripts.plaid_personal`. Enter the Plaid Client ID and Production secret at the hidden prompts. The command checks the US Transactions listing for Navy Federal through `/institutions/search` and saves verified credentials in the owner-only file `~/.config/fwd/plaid-production.json`. This check uses zero Trial slots. Before signing in to the bank, confirm the available Item count and the Link use case in the Plaid Dashboard. [Trial plan](https://support.plaid.com/hc/en-us/articles/39994173227159-What-is-the-Plaid-Trial-plan) · [Link use case](https://plaid.com/docs/quickstart/glossary/)

Run `../.venv/bin/python run.py --plaid-personal` and choose your existing FWD database when prompted. The pilot takes a SQLite snapshot in `~/.ledgerline/plaid-personal/ledger.db` and reopens that copy on subsequent launches. Choose **Connect a real bank**, select Navy Federal, complete bank authorization in your browser, and map one USD checking, savings, or credit card account to its counterpart in the copied ledger. Compare posted transactions and the ending balance for a completed statement period before relying on the feed. Review uncertain matches under **File → Review bank changes**.

The owner pilot keeps its encrypted connection token and key under `~/.config/fwd/production-broker/`. A family release needs an authenticated service that keeps Plaid credentials off relatives' PCs and restricts each installation to its owner's connections. Count one Trial Item per separately established bank connection. A shared computer can host private ledgers under separate OS accounts. A joint household ledger requires both parents to choose what they share.

### Additional Navy Federal accounts

In the fresh pilot, choose **File → Add account from connected bank…** for each account. CDs and money market deposits use the Savings ledger and import available posted activity. Enter a dated posted balance when creating either account. FWD includes both in its savings totals and does not model CD maturity or early withdrawal restrictions.

A car loan uses the Loan ledger. FWD records the outstanding balance reported through Plaid on each sync with an available balance. It uses the bank's update date when supplied, or the date FWD observed the cached balance. The first import starts the loan balance history. APR and payment terms can be entered in the account editor. Payments posted to checking continue to appear there.

### Family Sandbox on personal computers

Use one invitation and one private ledger per computer. One family-controlled computer runs the Sandbox host whenever relatives want to connect or sync. This uses local storage and an HTTPS listener. The ledger is available offline when the host is asleep. The host needs the FWD source checkout, Sandbox credentials and cryptography. Windows testers with version 2.0.0 can use the invitation file described below.

For a local smoke test in WSL, run these commands in the checkout. The certificate below is for localhost. For two computers on a private network, substitute a hostname that the client can resolve and use that same name in the certificate and pairing URL.

```sh
mkdir -p -m 700 ~/.config/fwd/family-sandbox-host
openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
  -subj '/CN=localhost' -addext 'subjectAltName=DNS:localhost' \
  -keyout ~/.config/fwd/family-sandbox-host/host.key \
  -out ~/.config/fwd/family-sandbox-host/host.crt
../.venv/bin/python -m scripts.plaid_family serve \
  --cert ~/.config/fwd/family-sandbox-host/host.crt \
  --key ~/.config/fwd/family-sandbox-host/host.key
```

The default address is loopback on port 8443. For a separate PC, use `--bind` with the host's reachable private interface address. Computers in different homes need a private network route, such as a family-managed VPN. The listener is a Sandbox development service. Keep it on loopback or that private network.

For a client running from source, open a second terminal on the host and run `../.venv/bin/python -m scripts.plaid_family invite sibling`. Give that person the public `host.crt` and the one-time invitation privately. The invitation expires after 15 minutes. The TLS private key and Plaid keys stay on the host. On the client run these commands with its project Python:

```sh
python -m scripts.plaid_family pair https://localhost:8443 --cert host.crt
python run.py --plaid-family-sandbox
```

Enter the invitation at the hidden prompt, open **Connect a bank (Sandbox)**, and complete the fictional bank sign-in in the client browser. The desktop keeps the device credential under the local user's profile. The host derives the connection owner from that credential for every request. Issuing another invitation under the exact same member name and redeeming it replaces the previous device credential. Use a distinct name for each relative.

The family test ledger is `~/.ledgerline/plaid-family-sandbox/ledger.db`. The host keeps a separate encrypted Sandbox token for each member under `~/.config/fwd/family-sandbox-host/owners/`. Connecting a relative's real bank requires a Production family service.

#### Invite a Windows tester

On the Sandbox host, use the HTTPS address reachable from the tester's computer and the public certificate for that address:

```sh
python -m scripts.plaid_family invite brother --url https://FAMILY-HOST:8443 --cert host.crt --file brother.fwdinvite
```

Send the invitation privately. It contains a single-use, 15-minute pairing code and the public certificate. Leave the host running. The tester installs the normal Windows update, double-clicks the invitation, confirms the expected host and clicks **Connect a bank (Sandbox)**. Use a fictional institution in the browser. Later, launch FWD normally to use the usual ledger, or choose **File → Open family bank test…** to resume the test ledger. Redeeming a newly issued invitation for the same member replaces the previous device credential.


#### Open an existing WSL bank connection from Windows

On the same PC, run the following once from the WSL checkout using the pilot interpreter. Choose the WSL ledger you use for bank activity and supply your own Windows profile path.

```sh
../.venv/bin/python -m scripts.plaid_windows --ledger ~/.ledgerline/plaid-fresh/ledger.db --windows-home "/mnt/c/Users/YOUR_WINDOWS_USER"
```

Open **File → Open linked bank ledger…** in the updated Windows app. Setup copies a SQLite snapshot with its selected accounts, reviews and sync cursors into the Windows profile. Subsequent edits are local to each copy. Windows starts the existing WSL broker when it syncs, so the distro, checkout and pilot interpreter must remain available. Renew expired bank access in the WSL pilot. The Windows app can then resume syncing the existing connection.

#### Direct per-computer family setup (no always-on server)

For a small trusted family group that needs 24/7 bank syncing without a relay server or VPN, export a `.fwdinvite` setup file from your configured local Plaid credentials:

```sh
../.venv/bin/python -m scripts.plaid_direct export --env sandbox --file brother-sandbox.fwdinvite
../.venv/bin/python -m scripts.plaid_direct export --env production --file brother-bank.fwdinvite
```

Send the `.fwdinvite` file privately. After updating to v2.0.0 on Windows, the recipient double-clicks the file and confirms the prompt. Doug encrypts the credentials and exchanged bank token to the recipient's Windows user profile using Windows DPAPI (`~/.config/fwd/direct-<env>/`) so they can delete the `.fwdinvite` file afterward. Sandbox setup opens a separate test ledger (**File → Open Sandbox bank test…**); Production setup enables **Connect a real bank…** / **Sync bank** directly in their normal ledger.
