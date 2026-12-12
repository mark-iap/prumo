from __future__ import annotations

import argparse
import logging
import threading

from prumo.bancada import Bancada
from prumo.janela import abrir, esperar, porta_livre
from prumo.produto import encerrar_instancia, gravar_instancia, pasta_dados, url_da_instancia
from prumo.servidor import criar_servidor


def main() -> None:
    parser = argparse.ArgumentParser(description="Prumo, bancada de engenharia com modelo local.")
    parser.add_argument("--porta", type=int, default=8765)
    parser.add_argument("--sem-janela", action="store_true")
    args = parser.parse_args()
    pasta = pasta_dados()
    logging.basicConfig(
        filename=pasta / "prumo.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        encoding="utf-8",
    )
    if not args.sem_janela:
        existente = url_da_instancia(pasta)
        if existente:
            logging.info("janela anexada em %s", existente)
            abrir(existente)
            return
    porta = porta_livre(args.porta)
    bancada = Bancada(pasta)
    servidor = criar_servidor(bancada, "127.0.0.1", porta)
    url = f"http://127.0.0.1:{porta}/"
    gravar_instancia(pasta, porta)
    logging.info("bancada em %s", url)
    try:
        if args.sem_janela:
            print(f"Prumo em {url}")
            servidor.serve_forever()
            return
        fio = threading.Thread(target=servidor.serve_forever, name="prumo-http", daemon=True)
        fio.start()
        esperar(url + "api/painel")
        print(f"Prumo em {url}")
        abrir(url, pasta / "janela")
    except KeyboardInterrupt:
        return
    except Exception:
        logging.exception("a bancada encerrou com erro")
        raise
    finally:
        encerrar_instancia(pasta)
        servidor.shutdown()


if __name__ == "__main__":
    main()
