"""Financing with Doug — entry point.

    python run.py            # uses ~/.ledgerline/ledgerline.db
    python run.py --db my.db # explicit database file
"""
import argparse
import sqlite3
import sys
import subprocess
import traceback
from pathlib import Path

from PyQt6.QtCore import QEventLoop
from PyQt6.QtGui import QFont, QPainter, QPalette, QPixmap
from PyQt6.QtWidgets import QApplication, QMessageBox, QSplashScreen

def _show_startup(app: QApplication) -> QSplashScreen:
    font = QFont(app.font())
    font.setPointSize(18)
    font.setBold(True)
    canvas = QPixmap(360, 118)
    palette = app.palette()
    canvas.fill(palette.color(QPalette.ColorRole.Window))
    painter = QPainter(canvas)
    painter.setPen(palette.color(QPalette.ColorRole.WindowText))
    painter.setFont(font)
    painter.drawText(24, 50, app.applicationName())
    painter.setFont(app.font())
    painter.drawText(25, 82, "Opening your ledger…")
    painter.end()
    splash = QSplashScreen(canvas)
    splash.setAccessibleName("Financing with Doug is opening your ledger")
    splash.show()
    app.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
    return splash


def _install_excepthook() -> None:
    """Report unhandled exceptions instead of dying silently.

    PyQt aborts the process when a Python exception escapes a slot invoked from
    C++ — the user sees the window vanish with no message and no way to report
    what happened. Replacing sys.excepthook keeps the app alive and shows what
    broke, which turns a hard crash into a recoverable annoyance.
    """
    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        if sys.stderr is not None:
            sys.stderr.write(text)
        try:
            box = QMessageBox()
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle("Doug hit an error")
            box.setText("Doug did something wrong, but the app is still running.\n"
                        "If this keeps happening, the details below are the "
                        "useful part of a bug report.")
            box.setDetailedText(text)
            box.exec()
        except Exception:
            pass
    sys.excepthook = hook


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Financing with Doug — local personal-finance history "
                    "and forecasting")
    source = ap.add_mutually_exclusive_group()
    source.add_argument("--plaid-sandbox", action="store_true",
                        help="Open the separate development ledger with Sandbox bank sync")
    source.add_argument("--plaid-personal", action="store_true",
                        help="Open the owner-only real-bank pilot in a separate ledger")
    source.add_argument("--plaid-family-sandbox", action="store_true",
                        help="Use the paired family Sandbox service and a separate ledger")
    source.add_argument("--plaid-direct-sandbox", action="store_true",
                        help="Use saved direct Plaid Sandbox credentials and a separate test ledger")
    source.add_argument("--plaid-wsl", action="store_true",
                        help="Open the Windows ledger for an existing WSL bank connection")
    source.add_argument("--plaid-fresh", action="store_true",
                        help="Sync the already linked account into a separate clean test ledger")
    source.add_argument("--family-invitation", type=Path, help="Open a family bank invitation or setup file")
    ap.add_argument("--copy-ledger", type=Path, help="Initialize the personal pilot from a copy of this FWD database")
    source.add_argument("--db",
                    default=None,
                    help="SQLite database file (created if missing)")
    # A frozen GUI build can be handed arguments by the OS (macOS passes -psn_*),
    # so unknown flags are ignored rather than aborting with a usage error.
    args, _unknown = ap.parse_known_args()
    explicit_db = args.db is not None
    if args.db is None:
        args.db = str(Path.home() / ".ledgerline" / "ledgerline.db")

    app = QApplication(sys.argv)
    app.setApplicationName("Financing with Doug")
    app.setOrganizationName("Doug")
    _install_excepthook()
    splash = _show_startup(app)
    from finfore.store import Store
    from finfore.ui import theme
    from finfore.ui.main_window import MainWindow
    theme.apply(app)

    from scripts.plaid_direct import (FORMAT as DIRECT_FORMAT, has_credentials,
                                      install_credentials, invite_format, read_invite)

    direct_env = None
    if args.family_invitation:
        try:
            fmt = invite_format(args.family_invitation)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(splash, "Could not open invitation", str(exc))
            return 1
        if fmt == DIRECT_FORMAT:
            try:
                invitation = read_invite(args.family_invitation)
                env = invitation['environment']
                if env == 'production':
                    title = "Enable automatic bank syncing?"
                    prompt = (
                        "Save Plaid bank-sync access on this computer for your Financing with Doug ledger? "
                        "Your bank sign-in and transactions stay on this computer. Continue only if you "
                        "received this file from someone you trust. You can delete the file afterward."
                    )
                else:
                    title = "Enable Plaid Sandbox bank test?"
                    prompt = (
                        "Save Plaid Sandbox access on this computer and open a separate test ledger for a "
                        "fictional bank? Continue only if you received this file from someone you trust. "
                        "You can delete the file afterward."
                    )
                reply = QMessageBox.question(splash, title, prompt)
                if reply != QMessageBox.StandardButton.Yes:
                    return 0
                install_credentials(invitation)
            except (ValueError, OSError, KeyError) as exc:
                QMessageBox.warning(splash, "Could not open invitation", str(exc))
                return 1
            if env == 'sandbox':
                args.plaid_direct_sandbox = True
            else:
                direct_env = 'production'
        else:
            args.plaid_family_sandbox = True
    if args.copy_ledger and not args.plaid_personal:
        ap.error("--copy-ledger requires --plaid-personal.")
    wsl_pilot = Path.home() / '.ledgerline/plaid-wsl'
    wsl_configured = sys.platform == 'win32' and (wsl_pilot / 'wsl.json').is_file()
    if (wsl_configured and not explicit_db and not args.family_invitation
            and not (args.plaid_sandbox or args.plaid_personal or args.plaid_fresh
                     or args.plaid_family_sandbox or args.plaid_direct_sandbox
                     or args.plaid_wsl)):
        from PyQt6.QtCore import QSettings
        if QSettings("Doug", "Financing with Doug").value("auto_open_linked_bank", False, type=bool):
            args.plaid_wsl = True
    separate_pilot = (args.plaid_sandbox or args.plaid_personal or args.plaid_fresh
                      or args.plaid_family_sandbox or args.plaid_direct_sandbox or args.plaid_wsl)
    if not separate_pilot and direct_env is None and has_credentials('production'):
        direct_env = 'production'
    if args.plaid_direct_sandbox:
        direct_env = 'sandbox'
    personal = args.plaid_personal or args.plaid_fresh or args.plaid_wsl or direct_env == 'production'
    wsl_command = None
    pilot_enabled = separate_pilot or direct_env is not None
    if separate_pilot:
        if getattr(sys, 'frozen', False) and not (args.plaid_family_sandbox or args.plaid_direct_sandbox or args.plaid_wsl):
            ap.error("The bank pilot runs from a source checkout.")
        from importlib.util import find_spec
        needs_crypto = (not (args.plaid_family_sandbox or args.plaid_wsl)
                        and not (args.plaid_direct_sandbox and sys.platform == 'win32'))
        if needs_crypto and find_spec('cryptography') is None:
            ap.error("Install the pilot dependency with python -m pip install cryptography.")
        from PyQt6.QtCore import QLockFile
        pilot = Path.home() / '.ledgerline' / ('plaid-personal' if args.plaid_personal else 'plaid-sandbox')
        if args.plaid_fresh:
            pilot = pilot.with_name('plaid-fresh')
        if args.plaid_family_sandbox:
            pilot = pilot.with_name('plaid-family-sandbox')
        if args.plaid_direct_sandbox:
            pilot = pilot.with_name('plaid-direct-sandbox')
        if args.plaid_wsl:
            from scripts.plaid_windows import broker_command
            try:
                if sys.platform != 'win32':
                    raise ValueError('Open the linked bank ledger in the Windows app.')
                wsl_command = broker_command(wsl_pilot)
            except (KeyError, OSError, ValueError) as exc:
                QMessageBox.warning(splash, "Could not open the linked bank ledger", str(exc))
                return 1
            pilot = wsl_pilot
        pilot.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock = QLockFile(str(pilot / 'app.lock'))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            QMessageBox.information(splash, "Bank test", "The bank test is already open.")
            return 0
        if args.plaid_direct_sandbox and not has_credentials('sandbox'):
            QMessageBox.information(splash, "Sandbox bank test", "Open your Sandbox setup file to enable testing on this computer.")
            return 1
        if args.plaid_family_sandbox:
            from scripts.plaid_family import CONFIG, read_invitation, pair_device, host_url
            if args.family_invitation:
                try:
                    invitation = read_invitation(args.family_invitation)
                    host = host_url(invitation['url']).netloc
                    reply = QMessageBox.question(splash, "Open family bank test?",
                        f"Use the Sandbox host {host} for a fictional bank test in a separate ledger? "
                        "Continue only if you received this invitation from the person running that host.")
                    if reply != QMessageBox.StandardButton.Yes:
                        return 0
                    pair_device(invitation)
                except (ValueError, OSError, KeyError) as exc:
                    QMessageBox.warning(splash, "Could not open invitation", str(exc))
                    return 1
            elif not CONFIG.is_file():
                QMessageBox.information(splash, "Family bank test", "Open your invitation file to pair this computer.")
                return 1
        target = pilot / 'ledger.db'
        if args.plaid_personal and not target.exists() and not args.copy_ledger:
            from PyQt6.QtWidgets import QFileDialog
            filename, _ = QFileDialog.getOpenFileName(
                splash, "Choose an existing FWD ledger to copy", str(Path(args.db).parent),
                "SQLite databases (*.db *.sqlite *.sqlite3);;All files (*)")
            if not filename:
                return 0
            args.copy_ledger = Path(filename)
        if args.copy_ledger:
            from scripts.plaid_personal import seed_copy
            try:
                seed_copy(args.copy_ledger, target)
            except (ValueError, OSError, sqlite3.Error) as exc:
                ap.error(str(exc))
        args.db = str(target)
        from finfore.ui import prefs
        prefs.APP = "Financing with Doug Personal Pilot" if args.plaid_personal else "Financing with Doug Sandbox"
        if args.plaid_fresh:
            prefs.APP = "Financing with Doug Fresh Pilot"
        if args.plaid_family_sandbox:
            prefs.APP = "Financing with Doug Family Sandbox"
        if args.plaid_direct_sandbox:
            prefs.APP = "Financing with Doug Direct Sandbox"
        if args.plaid_wsl:
            prefs.APP = "Financing with Doug Linked Bank"
    store = Store(args.db)
    if args.plaid_fresh:
        from scripts.plaid_personal import seed_mapping
        try:
            seed_mapping(pilot.with_name("plaid-personal") / "ledger.db", store)
        except (ValueError, OSError, sqlite3.Error) as exc:
            ap.error(str(exc))
    win = MainWindow(store, real_db_path=args.db, bank_pilot=pilot_enabled, personal_bank=personal)
    if args.plaid_fresh:
        win.setWindowTitle("Financing with Doug — Fresh bank test")
        win.bank_pilot.sync_only = True
        win.bank_pilot.update()
    if args.plaid_family_sandbox:
        win.bank_pilot.family_sandbox = True
        win.setWindowTitle("Financing with Doug — Family Sandbox")
    if direct_env:
        win.bank_pilot.direct_env = direct_env
        win.setWindowTitle("Financing with Doug" if direct_env == 'production'
                           else "Financing with Doug — Bank Sandbox")
        win.bank_pilot.update()
    if args.plaid_wsl:
        win.setWindowTitle("Financing with Doug — Linked bank ledger")
        win.bank_pilot.wsl_command = wsl_command
        win.bank_pilot.sync_only = True
        win.bank_pilot.update()
    launcher = [sys.executable]
    if not getattr(sys, 'frozen', False):
        launcher.append(str(Path(__file__).resolve()))
    if wsl_configured and (args.plaid_wsl or not separate_pilot):
        from PyQt6.QtCore import QSettings
        main_settings = QSettings("Doug", "Financing with Doug")
        if args.plaid_wsl:
            open_local = win.file_menu.addAction("Open local ledger…")
            open_local.triggered.connect(
                lambda: subprocess.Popen([*launcher, "--db", str(Path.home() / ".ledgerline" / "ledgerline.db")]))
        else:
            action = win.file_menu.addAction("Open linked bank ledger…")
            action.triggered.connect(lambda: subprocess.Popen([*launcher, "--plaid-wsl"]))
        auto_wsl = win.file_menu.addAction("Open linked bank ledger on startup")
        auto_wsl.setCheckable(True)
        auto_wsl.setChecked(main_settings.value("auto_open_linked_bank", False, type=bool))
        auto_wsl.setToolTip("Automatically open your linked bank ledger each time Financing with Doug starts")
        auto_wsl.toggled.connect(lambda on: (
            main_settings.setValue("auto_open_linked_bank", bool(on)),
            win.status("Financing with Doug will open the linked bank ledger automatically next launch."
                       if on else "Financing with Doug will open your local ledger on startup."),
        ))
    if not separate_pilot:
        from scripts.plaid_family import CONFIG
        if CONFIG.is_file():
            action = win.file_menu.addAction("Open family bank test…")
            action.triggered.connect(lambda: subprocess.Popen([*launcher, "--plaid-family-sandbox"]))
        if has_credentials('sandbox'):
            action = win.file_menu.addAction("Open Sandbox bank test…")
            action.triggered.connect(lambda: subprocess.Popen([*launcher, "--plaid-direct-sandbox"]))
    win.show()
    splash.finish(win)
    # Best-effort, off the GUI thread, at most once a day, and silent unless
    # there is genuinely something newer. Only in a packaged build — there is
    # nothing for an installer to replace in a source checkout.
    win.check_for_updates_quietly()
    result = app.exec()
    # Dispose of windows and graphics scenes while Qt still owns a live
    # QApplication, avoiding shutdown crashes during Python finalization.
    from PyQt6 import sip
    active_store = win.store
    if pilot_enabled:
        win.bank_pilot.shutdown()
    if not sip.isdeleted(win):
        sip.delete(win)
    active_store.close()
    return result


if __name__ == "__main__":
    sys.exit(main())
