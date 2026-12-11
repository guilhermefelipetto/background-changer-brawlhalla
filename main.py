import sys


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == '--reaplicar':
        # Modo das opcoes de inicializacao da Steam: sem janela, e tudo o que
        # vem depois de --reaplicar e o comando do jogo (%command%).
        from core.reapply import run_cli
        return run_cli(argv[1:])

    from app import App
    App().run()
    return 0


if __name__ == '__main__':
    sys.exit(main())
