from __future__ import annotations

import argparse
import os
import threading
from pathlib import Path

from prumo.bancada import Bancada
from prumo.janela import abrir, esperar, porta_livre
from prumo.servidor import criar_servidor


def main() -> None:
    parser = argparse.ArgumentParser(description="Prumo, bancada de engenharia com modelo local.")
    parser.add_argument("--porta", type=int, default=8765)
    parser.add_argument("--sem-janela", action="store_true")
    args = parser.parse_args()
    porta = porta_livre(args.porta)
    pasta = os.environ.get("PRUMO_DADOS")
    bancada = Bancada(Path(pasta) if pasta else None)
    servidor = criar_servidor(bancada, "127.0.0.1", porta)
    url = f"http://127.0.0.1:{porta}/"
    if args.sem_janela:
        print(f"Prumo em {url}")
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            servidor.shutdown()
        return
    fio = threading.Thread(target=servidor.serve_forever, name="prumo-http", daemon=True)
    fio.start()
    esperar(url + "api/painel")
    print(f"Prumo em {url}")
    try:
        abrir(url)
    finally:
        servidor.shutdown()


if __name__ == "__main__":
    main()
