"""Transaction categorization.

Two mechanisms:
1. Keyword rules applied to the raw description.
2. Transfer pairing: opposite-signed equal amounts across the user's own
   accounts within a small date window are internal transfers, which must be
   excluded from income/spending statistics (they don't change net worth).
"""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache

import pandas as pd

# (keywords, category) — first match wins. Keywords are matched against the
# normalized description, with word boundaries and explicit abbreviation stems.
RULES: list[tuple[tuple[str, ...], str]] = [
    (("PAYROLL", "DIRECT DEP", "SALARY", "PAYCHECK", "EMPLOYER"), "Income"),
    (("INTEREST", "DIVIDEND"), "Interest & dividends"),
    # A transfer to another person is spending, not necessarily an internal
    # move. Only explicit own-account wording gets this fallback label; matched
    # account-to-account legs are handled by pair_transfers below.
    (("INTERNAL TRANSFER", "TRANSFER BETWEEN ACCOUNTS", "BROKERAGE TRANSFER",
      "TRANSFER TO SAVINGS", "TRANSFER FROM SAVINGS", "TRANSFER TO CHECKING",
      "TRANSFER FROM CHECKING", "TRANSFER TO BROKERAGE", "TRANSFER FROM BROKERAGE",
      "TRANSFER TO CERTIFICATE", "TRANSFER FROM CERTIFICATE",
      "XFER TO SAVINGS", "XFER FROM SAVINGS", "XFER TO CHECKING", "XFER FROM CHECKING"), "Transfer"),
    (("COSTCO GAS", "COSTCO FUEL", "SAM'S CLUB GAS", "SAMS CLUB GAS", "WALMART FUEL"), "Fuel"),
    (("DISNEY WORLD", "DISNEYLAND", "RENT A CAR", "CAR RENTAL"), "Travel"),
    (("AMAZON PRIME", "AMZN PRIME"), "Subscriptions"),
    (("SHELL ENERGY", "SHELL BROADBAND"), "Utilities"),
    (("RENT", "LANDLORD", "PROPERTIES", "APARTMENT", "MORTGAGE"), "Housing"),
    (("ELECTRIC", "POWER CO", "ENERGY", "GAS & ELEC", "WASHINGTON GAS",
      "NATURAL GAS", "WATER", "SEWER", "UTILIT", "WASTE MGMT",
      "WASTE MANAGEMENT", "REPUBLIC SERV", "CON EDISON", "CONED",
      "NATIONAL GRID", "PG&E", "PGANDE", "DOMINION"), "Utilities"),
    (("INTERNET", "COMCAST", "XFINITY", "SPECTRUM", "FIOS", "BROADBAND"), "Utilities"),
    (("VERIZON", "T-MOBILE", "TMOBILE", "AT&T", "ATT WIRELESS", "MINT MOBILE"), "Utilities"),
    (("NETFLIX", "SPOTIFY", "HULU", "DISNEY", "HBO", "MAX.COM", "YOUTUBE PREM",
      "APPLE.COM/BILL", "AUDIBLE", "SUBSTACK", "PATREON", "CRUNCHYROLL",
      "PARAMOUNT", "PEACOCK", "PRIME VIDEO", "APPLETV", "SLING", "TWITCH"), "Subscriptions"),
    (("GEICO", "STATE FARM", "PROGRESSIVE", "ALLSTATE", "INSURANCE", "USAA INS"), "Insurance"),
    # Card payments belong here too. They are the most common outflow the
    # rules used to miss entirely, and when only the current account has been
    # imported there is no opposite side for transfer-pairing to find, so they
    # sat in Misc forever. When both sides *are* imported, pair_transfers still
    # runs afterwards and relabels them Transfer, which is the better answer.
    # Anchored forms only: bare "DISCOVER" catches Discovery+, bare "VISA"
    # catches visa fees.
    (("LOAN", "NAVIENT", "NELNET", "SALLIE", "MOHELA", "AIDVANTAGE",
      "EDFINANCIAL", "AUTO FIN", "AUTO FINANCE", "CAR PAYMENT", "LENDING",
      "CARD PMT", "CARD PAYMENT", "CRD PYMT", "CRD EPAY", "CARD MIN PMT",
      "CREDIT CRD", "AMEX EPAYMENT", "DISCOVER E-PAY", "DISCOVER PAYMENT",
      "CHASE CARD", "CAPITAL ONE CRD", "CARDMEMBER SERV"), "Debt payment"),
    # "MARKET" on its own was matching FACEBOOK MARKETPLACE and anything with
    # "stock market" in it, filing both as groceries. A miss is recoverable in
    # one click and is remembered; a confident mislabel quietly skews the score.
    (("KROGER", "SAFEWAY", "WEGMANS", "PUBLIX", "ALDI", "H-E-B", "HEB ", "WINCO",
      "TRADER JOE", "WHOLE FOODS", "FOOD LION", "GIANT FOOD", "GROCER",
      "SUPERMARKET", "FOOD MARKET", "FRESH MARKET", "FARMERS MARKET",
      "MARKET BASKET", "SPROUTS", "HARRIS TEETER", "MEIJER", "HYVEE",
      "HY-VEE", "STOP & SHOP", "COSTCO", "SAM'S CLUB"), "Groceries"),
    (("STARBUCKS", "DUNKIN", "COFFEE", "CAFE", "RESTAURANT", "PIZZA", "SUSHI",
      "TACO", "BURGER", "CHIPOTLE", "MCDONALD", "WENDY", "CHICK-FIL",
      "DOORDASH", "UBER EATS", "GRUBHUB", "BREWERY", "BAR & GRILL", "DELI",
      "PANERA", "FIVE GUYS", "SHAKE SHACK", "PANDA EXPRESS", "SUBWAY",
      "BAKERY", "THAI", "RAMEN", "BBQ"), "Dining"),
    (("SHELL", "EXXON", "CHEVRON", "MARATHON", "BP#", "BP ", "SUNOCO", "WAWA",
      "SHEETZ", "FUEL", "GAS STATION", "SPEEDWAY", "CIRCLE K", "QT ", "PILOT"), "Fuel"),
    (("UBER", "LYFT", "TRANSIT", "PARKING", "TOLL", "AMTRAK"), "Transport"),
    (("AMAZON", "AMZN", "TARGET", "WALMART", "BEST BUY", "EBAY", "ETSY",
      "HOME DEPOT", "LOWES", "IKEA", "MICRO CENTER", "MARKETPLACE",
      "REI ", "REI.COM", "NORDSTROM", "MACY'S", "MACYS", "KOHL'S", "KOHLS",
      "TJ MAXX", "TJMAXX", "MARSHALLS", "ROSS STORES", "OLD NAVY", "WAYFAIR",
      "CHEWY", "PETSMART", "PETCO", "ACE HARDWARE", "MENARDS", "STAPLES",
      "OFFICE DEPOT", "DICK'S SPORTING", "ULTA", "SEPHORA"), "Shopping"),
    (("GYM", "FITNESS", "CLIMB", "YOGA", "CROSSFIT"), "Health & fitness"),
    (("PHARMACY", "CVS", "WALGREEN", "RITE AID", "DENTAL", "MEDICAL", "CLINIC",
      "URGENT CARE", "OPTOMETR", "LABCORP"), "Health & fitness"),
    (("AIRLINE", "AIRLINES", "DELTA AIR", "UNITED AIR", "SOUTHWEST AIR", "AMERICAN AIR", "ALASKA AIR",
      "HOTEL", "AIRBNB", "MARRIOTT", "HILTON", "EXPEDIA"), "Travel"),
    (("STEAM", "PLAYSTATION", "NINTENDO", "XBOX", "CINEMA", "THEATRE", "THEATER",
      "TICKETMASTER", "AMC "), "Entertainment"),
    # Giving. Placed last so a specific merchant rule wins first — a bookshop
    # named "...FOUNDATION" should not be swept in ahead of Shopping.
    (("CHARIT", "DONAT", "DONOR", "RED CROSS", "UNICEF", "UNITED WAY",
      "SALVATION ARMY", "GOODWILL", "HABITAT FOR HUM", "ST JUDE",
      "ST. JUDE", "DOCTORS WITHOUT", "WORLD WILDLIFE", "SIERRA CLUB",
      "PLANNED PARENT", "FOOD BANK", "HUMANE SOCIETY", "ASPCA",
      "GOFUNDME", "TITHE", "TITHING", "PARISH", "SYNAGOGUE", "MOSQUE",
      "MISSION FUND", "NONPROFIT", "NON-PROFIT", "501C3", "BENEVOLENCE",
      "ALUMNI FUND", "PLEDGE DRIVE", "NPR PLEDGE", "PBS PLEDGE",
      # "FOUNDATION" and "OFFERING" alone are too broad — they catch
      # bookshops and cosmetics. Anchored variants only.
      "CHARITABLE FOUND", "COMMUNITY FOUND", "MEMORIAL FOUND",
      "RELIEF FUND", "CHURCH OF", "FIRST CHURCH", "CHURCH DONAT"),
     "Charitable donation"),
]

INCOME_CATEGORIES = {"Income", "Interest & dividends", "Other income"}
BUSINESS_CATEGORY = "Business (reimbursable)"
PERSONAL_EXCLUSIONS = {"Transfer", BUSINESS_CATEGORY}


def parse_splits(raw) -> list[dict]:
    """Decode a transaction's split list from JSON or pass through a list."""
    if not raw:
        return []
    if isinstance(raw, list):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, list) else []
        except ValueError:
            return []
    return []


def personal_transactions(tx: pd.DataFrame, *, expand_splits: bool = True) -> pd.DataFrame:
    """Personal behavior only, while retaining the original bank ledger.

    Business purchases and repayments are pass-through money. A separately
    marked reimbursement inside a paycheck is subtracted from the analytical
    amount only. Split transactions are expanded into one analytical row per
    category leg (keeping the bank ledger untouched). Clear both markers in
    the copy so this operation is idempotent.
    """
    out = tx.copy()
    if out.empty:
        return out
    if expand_splits and "splits" in out:
        has_splits = out["splits"].fillna("").astype(str).str.len().gt(0)
        if has_splits.any():
            expanded = []
            for idx, row in out.iterrows():
                legs = parse_splits(row.get("splits", "")) if has_splits.loc[idx] else []
                if legs:
                    base = row.to_dict()
                    base["splits"] = ""
                    parent_note = str(base.get("note") or "")
                    for leg in legs:
                        copy_row = dict(base)
                        copy_row["category"] = str(leg["category"])
                        copy_row["amount"] = float(leg["amount"])
                        leg_note = str(leg.get("note") or "")
                        if leg_note:
                            copy_row["note"] = leg_note
                        elif parent_note:
                            copy_row["note"] = parent_note
                        expanded.append(copy_row)
                else:
                    copy_row = row.to_dict()
                    copy_row["splits"] = ""
                    expanded.append(copy_row)
            out = pd.DataFrame(expanded, columns=out.columns)
            for col in ("date", "transaction_date", "posting_date"):
                if col in out:
                    out[col] = pd.to_datetime(out[col], errors="coerce")
            for col in ("amount", "business_reimbursement"):
                if col in out:
                    out[col] = pd.to_numeric(out[col], errors="coerce")
    if "category" in out:
        out = out[~out["category"].isin(PERSONAL_EXCLUSIONS)].copy()
    if "business_reimbursement" in out:
        reimbursement = pd.to_numeric(out["business_reimbursement"], errors="coerce").fillna(0)
        out["amount"] = out["amount"] - reimbursement.clip(lower=0, upper=out["amount"].clip(lower=0))
        out = out[~(reimbursement.gt(0) & out["amount"].eq(0))].copy()
        out["business_reimbursement"] = 0.0
    return out

# These are intentional bank abbreviations or word stems, rather than arbitrary
# substring matches. Everything else must end at a boundary (or a plural S).
_STEMS = frozenset({
    "DIRECT DEP", "DIVIDEND", "UTILIT", "REPUBLIC SERV", "CARDMEMBER SERV",
    "TRADER JOE", "GROCER", "MCDONALD", "WENDY", "CHICK-FIL", "OPTOMETR",
    "DELTA AIR", "UNITED AIR", "SOUTHWEST AIR", "AMERICAN AIR", "ALASKA AIR",
    "DISCOVER E-PAY", "CHARIT", "DONAT", "HABITAT FOR HUM", "PLANNED PARENT",
    "CHARITABLE FOUND", "COMMUNITY FOUND", "MEMORIAL FOUND", "CHURCH DONAT",
})


def _rule_text(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "").upper())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^A-Z0-9]+", " ", text).strip()


@lru_cache(maxsize=512)
def _keyword_pattern(keyword: str) -> re.Pattern:
    normalized = _rule_text(keyword)
    ending = "" if keyword in _STEMS else r"(?:S)?(?![A-Z])"
    return re.compile(r"(?<![A-Z])" + re.escape(normalized) + ending)


def category_rule(description: str, amount: float) -> tuple[str, str | None]:
    """Return the category and the keyword responsible, or a sign fallback."""
    d = _rule_text(description)
    for keywords, cat in RULES:
        matched = next((k for k in keywords if _keyword_pattern(k).search(d)), None)
        if matched is not None:
            if cat == "Interest & dividends" and amount < 0:
                return ("Debt payment" if _keyword_pattern("INTEREST").search(d) else "Misc", matched)
            return cat, matched
    return ("Other income" if amount > 0 else "Misc"), None


def categorize(description: str, amount: float) -> str:
    return category_rule(description, amount)[0]


def apply_categories(df: pd.DataFrame) -> pd.DataFrame:
    """Add/overwrite a 'category' column on a transactions frame."""
    df = df.copy()
    df["category"] = [categorize(d, a) for d, a in zip(df["description"], df["amount"])]
    return df


def pair_transfers(df: pd.DataFrame, window_days: int = 4) -> pd.Series:
    """Return a boolean Series marking rows that pair up as internal transfers.

    A pair = two rows in *different* accounts, nonzero amounts a and -a (to
    the cent), dated within `window_days`. When descriptions/categories are
    available, at least one leg must contain transfer or card-payment evidence,
    and neither leg may be categorized as a known purchase or earned income.
    Equal amounts alone do not establish an internal transfer.
    """
    mark = pd.Series(False, index=df.index)
    if df.empty or df["account_id"].nunique() < 2:
        return mark
    work = df[["account_id", "date", "amount"]].copy()
    if "description" in df or "category" in df:
        desc = df.get("description", pd.Series("", index=df.index)).map(_rule_text)
        cats = df.get("category", pd.Series("", index=df.index))
        card_words = ("CARD PAYMENT", "CARD PMT", "CRD PYMT", "CRD EPAY",
                      "CARD MIN PMT", "CREDIT CRD", "AMEX EPAYMENT",
                      "DISCOVER E-PAY", "DISCOVER PAYMENT", "CHASE CARD",
                      "CAPITAL ONE CRD", "CARDMEMBER SERV", "PAYMENT RECEIVED",
                      "PAYMENT THANK YOU")
        work["evidence"] = (cats.eq("Transfer")
                            | desc.str.contains(r"\b(?:TRANSFER|XFER)\b", regex=True)
                            | desc.map(lambda text: any(_keyword_pattern(word).search(text)
                                                         for word in card_words)))
        work = work[cats.isin({"Transfer", "Debt payment", "Misc", "Other income", ""})]
    else:
        work["evidence"] = True  # compatibility for minimal amount-only frames
    work["cents"] = (work["amount"] * 100).round().astype("int64")
    work = work.sort_values("date")
    from collections import defaultdict, deque
    # queue of candidate rows by |cents|, holding (index, date, cents, account)
    open_by_amt: dict[int, deque] = defaultdict(deque)
    for idx, row in work.iterrows():
        a = int(row["cents"])
        if a == 0 or pd.isna(row["date"]):
            continue
        q = open_by_amt[abs(a)]
        # drop stale candidates outside the window
        while q and (row["date"] - q[0][1]).days > window_days:
            q.popleft()
        matched = None
        for i, (j, jd, jc, jacct, evidence) in enumerate(q):
            if (jc == -a and jacct != row["account_id"]
                    and (evidence or row["evidence"])):
                matched = i
                break
        if matched is not None:
            j = q[matched][0]
            del q[matched]
            mark.loc[idx] = True
            mark.loc[j] = True
        else:
            q.append((idx, row["date"], a, row["account_id"], bool(row["evidence"])))
    return mark
