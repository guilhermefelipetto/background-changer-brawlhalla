# Background Changer - Brawlhalla

App em Python (interface em CustomTkinter) para trocar o background de todos os mapas do Brawlhalla por uma imagem sua, e voltar aos originais quando quiser. Funciona no Windows e no Linux (Steam nativa, Flatpak ou Snap, com o jogo rodando pelo Proton). No macOS deve funcionar, mas ainda não foi testado.

## Como funciona

- **Acha o jogo sozinho:** procura a instalação da Steam (registro do Windows, pastas padrão, Flatpak e Snap no Linux, `~/Library/Application Support/Steam` no macOS), lê as bibliotecas extras do `libraryfolders.vdf` e encontra `Brawlhalla/mapArt/Backgrounds`. Se o jogo estiver num lugar diferente, use **Escolher pasta...** e aponte para a pasta do Brawlhalla, a `mapArt` ou a `Backgrounds`. A escolha fica salva.
- **Preview:** mostra como a imagem vai ficar no jogo, em 16:9, conforme o ajuste escolhido:
  - **Preencher:** corta as bordas, sem distorcer.
  - **Esticar:** deixa no tamanho exato de 2048x1151.
  - **Original:** grava a imagem como ela é, e o jogo estica na tela.
- **Backup automático:** antes da primeira troca, o app guarda uma cópia dos backgrounds originais da sua instalação. Quando o jogo atualiza e traz arte nova, o backup acompanha.
- **Restaurar seguro:** volta cada background a partir do backup ou, se não houver, da cópia que vem com o app. Nada é apagado antes, então a pasta do jogo nunca fica vazia. Se algum arquivo não tiver cópia, ele fica como está, e a opção "Verificar integridade dos arquivos" da Steam baixa de novo.
- **Reaplicar:** o app guarda uma cópia da imagem aplicada. Se o jogo atualizar ou a Steam verificar os arquivos e algum background voltar ao original, o app avisa ao abrir e oferece o botão **Reaplicar**.
- **Reaplicar ao abrir o jogo:** cole nas opções de inicialização do Brawlhalla na Steam o texto que o app mostra em **Reaplicar ao abrir o jogo...**. Ele tem este formato:

  ```
  "<caminho do app>" --reaplicar %command%
  ```

  O app regrava só se algo mudou, sem abrir janela, e depois abre o jogo. Erros vão para `reaplicar.log` e nunca impedem o jogo de abrir. Na Steam Flatpak, rode uma vez o comando `flatpak override` que o app mostra **antes** de colar a opção: sem ele a Steam não enxerga o app e o jogo não abre.
- **Aviso de versão nova:** ao abrir, o app consulta o último release no GitHub e mostra um botão se houver versão mais nova.

Configuração, backup e log ficam em:

- Windows: `%APPDATA%\BrawlhallaBackgroundChanger`
- Linux: `~/.local/share/BrawlhallaBackgroundChanger`
- macOS: `~/Library/Application Support/BrawlhallaBackgroundChanger`

## Rodando pelo código

Precisa do Python 3.10 ou superior com Tkinter. No Linux, instale o Tkinter com `sudo apt install python3-tk` (Debian/Ubuntu) ou o pacote equivalente da sua distro.

```bash
git clone https://github.com/guilhermefelipetto/background-changer-brawlhalla
cd background-changer-brawlhalla
python -m venv .venv
# Windows: .\.venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

## Testes

```bash
python -m unittest discover tests
```

## Gerando o executável

```bash
pip install pyinstaller
python build.py
```

O executável sai em `dist/` (`BackgroundChanger.exe` no Windows), já com os backgrounds originais e os temas do CustomTkinter embutidos. O PyInstaller não gera executável cruzado: gere no sistema em que ele vai rodar.
