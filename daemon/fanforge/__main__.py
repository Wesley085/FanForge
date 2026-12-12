"""CLI: python3 -m fanforge {status,set,auto,serve,url}

Exit codes: 0 ok, 1 invalid input, 2 safety limit, 3 driver not loaded,
4 permission denied.
Messages follow FANFORGE_LANG / LANG (English by default, Portuguese if "pt").
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time

from . import __version__
from .config import Config
from .i18n import t
from .safety import FanController, SafetyError
from .server import (
    build_server,
    find_web_dir,
    make_token,
    start_watchdog,
    status_payload,
)
from .sysfs import DriverNotLoaded, Sysfs


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="fanforge", description=__doc__)
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--config", help="optional TOML config file")
    p.add_argument("--sysfs-root", help="sysfs root (for testing without hardware)")
    p.add_argument("--limit", type=float, help="coretemp_pkg limit in degrees C")
    p.add_argument(
        "--hot-action", choices=("auto", "max"),
        help="when too hot: return to automatic (default) or force 100%%",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="show temperatures and state (read-only)")

    s = sub.add_parser("set", help="set speeds 0-100 (0 0 = automatic)")
    s.add_argument("cpu", type=int)
    s.add_argument("gpu", type=int)
    s.add_argument(
        "--for", dest="seconds", type=float,
        help="return to automatic after N seconds (recommended)",
    )

    sub.add_parser("auto", help="return to automatic (sends an explicit 0,0)")

    sv = sub.add_parser("serve", help="local API on 127.0.0.1 for the web interface")
    sv.add_argument("--port", type=int)
    sv.add_argument("--token-file")
    sv.add_argument("--web-dir", help="built web interface (default: web/dist in the repository)")
    sv.add_argument(
        "--no-print-token", action="store_true",
        help="do not print the address with the token (use under a service; get it with `url`)",
    )

    ur = sub.add_parser("url", help="print the interface address with the token of a running daemon")
    ur.add_argument("--port", type=int)
    ur.add_argument("--token-file")
    ur.add_argument(
        "--wait", type=float, default=5.0,
        help="seconds to wait for a service that is still starting (default 5)",
    )

    args = p.parse_args(argv)
    cfg = Config.load(args.config)
    if args.sysfs_root:
        cfg.sysfs_root = args.sysfs_root
    if args.limit is not None:
        cfg.limit_c = args.limit
    if args.hot_action:
        cfg.hot_action = args.hot_action

    try:
        ctl = FanController(
            Sysfs(cfg.sysfs_root),
            limit_c=cfg.limit_c,
            hard_limit_c=cfg.hard_limit_c,
            sustain_ticks=cfg.sustain_ticks,
            hot_action=cfg.hot_action,
        )
        if args.cmd == "url":
            port = args.port or cfg.port
            token_file = args.token_file or cfg.token_file
            deadline = time.monotonic() + max(args.wait, 0.0)
            while True:
                try:
                    with open(token_file) as f:
                        token = f.read().strip()
                    if token:
                        break
                except FileNotFoundError:
                    pass
                if time.monotonic() >= deadline:
                    print(t("token_missing", path=token_file), file=sys.stderr)
                    return 1
                time.sleep(0.25)
            print(f"http://127.0.0.1:{port}/#token={token}")
            return 0

        if args.cmd == "status":
            print(json.dumps(status_payload(ctl), indent=2))
            return 0

        if args.cmd == "auto":
            ctl.restore_auto()
            print(t("auto_sent"))
            return 0

        if args.cmd == "set":
            timed = bool(args.seconds) and not (args.cpu == 0 and args.gpu == 0)
            if timed:
                ctl.start(install_handlers=True)  # registers the revert-on-exit hook
            ctl.set_fans(args.cpu, args.gpu)
            if timed:
                print(t("timed_set", cpu=args.cpu, gpu=args.gpu, seconds=args.seconds))
                time.sleep(args.seconds)
                ctl.restore_auto()
                print(t("back_to_auto"))
            elif not ctl.requested.is_auto:
                print(t("persist_warning"))
            return 0

        if args.cmd == "serve":
            if args.port:
                cfg.port = args.port
            if args.token_file:
                cfg.token_file = args.token_file
            if args.web_dir:
                cfg.web_dir = args.web_dir
            web_dir = find_web_dir(cfg.web_dir)
            token = make_token(cfg.token_file)
            try:
                srv = build_server(ctl, token, port=cfg.port, web_dir=web_dir)
            except OSError as e:
                # Bind BEFORE touching the fans: a second instance must not reset the speed the first one set.
                print(t("cannot_listen", port=cfg.port, err=e.strerror or e), file=sys.stderr)
                return 1
            ctl.start()  # 0,0 on start and on exit
            stop = threading.Event()
            start_watchdog(ctl, cfg.poll_interval, stop)
            print(t("listening", port=cfg.port, token_file=cfg.token_file), flush=True)
            if web_dir and args.no_print_token:
                print(t("token_hidden"), flush=True)
            elif web_dir:
                print(t("open_ui", port=cfg.port, token=token), flush=True)
            else:
                print(t("no_ui"), flush=True)
            try:
                srv.serve_forever()
            finally:
                stop.set()
                ctl.restore_auto()
            return 0
    except DriverNotLoaded as e:
        print(t("error", msg=e), file=sys.stderr)
        return 3
    except SafetyError as e:
        print(t("safety", msg=e), file=sys.stderr)
        return 2
    except PermissionError as e:
        print(t("permission_denied", path=e.filename), file=sys.stderr)
        return 4
    except ValueError as e:
        print(t("error", msg=e), file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
