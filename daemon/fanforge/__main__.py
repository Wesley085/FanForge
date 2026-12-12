"""CLI: python3 -m fanforge {status,set,auto,serve}"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time

from . import __version__
from .config import Config
from .safety import FanController, SafetyError
from .server import build_server, make_token, start_watchdog, status_payload
from .sysfs import DriverNotLoaded, Sysfs


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="fanforge", description=__doc__)
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--config", help="arquivo TOML opcional")
    p.add_argument("--sysfs-root", help="raiz do sysfs (para testes sem hardware)")
    p.add_argument("--limit", type=float, help="limite de coretemp_pkg em °C")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="mostra temperaturas e estado (somente leitura)")

    s = sub.add_parser("set", help="define velocidades 0-100 (0 0 = automático)")
    s.add_argument("cpu", type=int)
    s.add_argument("gpu", type=int)
    s.add_argument(
        "--for", dest="seconds", type=float,
        help="volta ao automático depois de N segundos (recomendado)",
    )

    sub.add_parser("auto", help="volta ao automático (envia 0,0 explícito)")

    sv = sub.add_parser("serve", help="API local em 127.0.0.1 para a interface web")
    sv.add_argument("--port", type=int)
    sv.add_argument("--token-file")

    args = p.parse_args(argv)
    cfg = Config.load(args.config)
    if args.sysfs_root:
        cfg.sysfs_root = args.sysfs_root
    if args.limit is not None:
        cfg.limit_c = args.limit

    ctl = FanController(
        Sysfs(cfg.sysfs_root),
        limit_c=cfg.limit_c,
        hard_limit_c=cfg.hard_limit_c,
        sustain_ticks=cfg.sustain_ticks,
    )

    try:
        if args.cmd == "status":
            print(json.dumps(status_payload(ctl), indent=2))
            return 0

        if args.cmd == "auto":
            ctl.restore_auto()
            print("automático (0,0) enviado")
            return 0

        if args.cmd == "set":
            timed = bool(args.seconds) and not (args.cpu == 0 and args.gpu == 0)
            if timed:
                ctl.start(install_handlers=True)  # registra volta ao auto na saída
            ctl.set_fans(args.cpu, args.gpu)
            if timed:
                print(f"{args.cpu},{args.gpu} por {args.seconds:g}s (Ctrl+C volta ao auto)")
                time.sleep(args.seconds)
                ctl.restore_auto()
                print("de volta ao automático")
            elif not ctl.requested.is_auto:
                print(
                    "AVISO: a velocidade fica gravada no firmware até você rodar "
                    "`fanforge auto` (sobrevive a rmmod). Prefira --for N."
                )
            return 0

        if args.cmd == "serve":
            if args.port:
                cfg.port = args.port
            if args.token_file:
                cfg.token_file = args.token_file
            ctl.start()  # 0,0 ao iniciar e ao sair
            token = make_token(cfg.token_file)
            srv = build_server(ctl, token, port=cfg.port)
            stop = threading.Event()
            start_watchdog(ctl, cfg.poll_interval, stop)
            print(f"fanforge em http://127.0.0.1:{cfg.port}  token: {cfg.token_file}")
            try:
                srv.serve_forever()
            finally:
                stop.set()
                ctl.restore_auto()
            return 0
    except DriverNotLoaded as e:
        print(f"erro: {e}", file=sys.stderr)
        return 3
    except SafetyError as e:
        print(f"segurança: {e}", file=sys.stderr)
        return 2
    except PermissionError as e:
        print(f"sem permissão ({e.filename}); escrever em fan_speed exige root", file=sys.stderr)
        return 4
    except ValueError as e:
        print(f"erro: {e}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
