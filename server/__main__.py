"""Arranque: python -m server [--host 127.0.0.1] [--port 8000]"""

import argparse
import os

import uvicorn

from .app import create_app


def main() -> None:
    p = argparse.ArgumentParser(description="Docu Chat: servidor local")
    p.add_argument("--host", default="127.0.0.1", help="127.0.0.1 = só neste PC; para o telemóvel usa o endereço da rede privada (Tailscale)")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args()
    # Os lembretes só saem com o cofre aberto: por omissão a sessão dura 12 h sem atividade (0 = nunca bloqueia)
    idle = int(os.environ.get("DOCUCHAT_IDLE_SECONDS", 12 * 3600)) or 10**9
    uvicorn.run(create_app(idle_seconds=idle), host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
