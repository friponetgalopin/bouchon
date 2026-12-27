"""CLI de prod : `uv run bouchon serve|init|cave|code`. stack-deploy lance `init`, systemd `serve`."""

import argparse
import sys

from app import acces, config, db


def main() -> None:
    parser = argparse.ArgumentParser(prog="bouchon")
    sub = parser.add_subparsers(dest="cmd", required=True)
    serve = sub.add_parser("serve", help="lance le serveur")
    serve.add_argument("--host", default=config.HOST)
    serve.add_argument("--port", type=int, default=config.PORT)
    sub.add_parser("init", help="crée ou met à jour la base (idempotent)")
    new = sub.add_parser("cave", help="ajoute une cave et affiche son code d'accès")
    new.add_argument("nom")
    code = sub.add_parser("code", help="affiche les codes d'accès")
    code.add_argument("--nouveau", metavar="NOM", help="change le code de cette cave (ses appareils sont déconnectés)")
    args = parser.parse_args()

    if args.cmd in ("cave", "code"):
        if not sys.stdout.isatty():
            sys.exit("Les codes ne s'affichent que dans un terminal interactif.")
        db.init()
        acces.init()
        conn = db.connect()
        try:
            if args.cmd == "cave":
                acces.create_cellar(conn, args.nom)
            elif args.nouveau:
                acces.renew_code(conn, args.nouveau)
        except ValueError as e:
            sys.exit(f"✖ {e}")
        for row in conn.execute("SELECT name, code, titre FROM cellar WHERE NOT visite ORDER BY id"):
            print(f"  {row['code']}  {row['name']}" + (f" ({row['titre']})" if row["titre"] else ""))
        conn.close()
    elif args.cmd == "init":
        db.init()
        acces.init()
        print(f"✔ Base prête : {config.DB_PATH}")
    elif args.cmd == "serve":
        import uvicorn

        uvicorn.run("app.main:app", host=args.host, port=args.port, proxy_headers=True, forwarded_allow_ips="127.0.0.1")
