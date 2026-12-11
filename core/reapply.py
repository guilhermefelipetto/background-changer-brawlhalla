"""Reaplicar a imagem escolhida quando o jogo troca os backgrounds de volta.

O estado (estado.json) guarda, por pasta do jogo, uma copia da imagem
aplicada, o modo de ajuste e os hashes dos arquivos gravados. Quando o jogo
atualiza ou a Steam verifica os arquivos, os backgrounds deixam de bater com
esses hashes e o app grava a imagem de novo.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from core import backgrounds as bg
from core import paths

LOG_FILE = 'reaplicar.log'


def saved_image_path(game_dir_key, ext):
    pasta = paths.user_data_dir() / 'imagens_aplicadas'
    pasta.mkdir(exist_ok=True)
    # Nome estavel entre execucoes (o hash() do Python muda a cada processo)
    nome = hashlib.sha1(game_dir_key.encode('utf-8')).hexdigest()[:12]
    return pasta / f'{nome}{ext.lower()}'


def apply_and_record(image, game_dir, fit, state, progress=None):
    """Aplica a imagem, guarda uma copia dela e atualiza o estado em memoria."""
    key = str(game_dir)
    anterior = state.get('applied', {}).get(key, {})
    total, hashes = bg.substituir_imagens(
        image, game_dir, fit, paths.backup_dir(),
        state={'applied_hashes': anterior.get('hashes', [])}, progress=progress)
    copia = saved_image_path(key, Path(image).suffix or '.png')
    if Path(image).resolve() != copia.resolve():
        shutil.copyfile(image, copia)
    state.setdefault('applied', {})[key] = {
        'image': str(copia), 'source': str(image), 'fit': fit,
        'hashes': hashes, 'when': time.strftime('%Y-%m-%d %H:%M:%S')}
    return total


def pending(state):
    """Lista (pasta, registro, alterados) das pastas que sairam da imagem aplicada."""
    result = []
    for key, rec in state.get('applied', {}).items():
        try:
            alterados = bg.count_modified(key, rec.get('hashes', []))
        except OSError:
            continue
        if alterados:
            result.append((key, rec, alterados))
    return result


def reapply_all(state, log=print):
    """Reaplica onde for preciso. Devolve quantas pastas foram regravadas."""
    feitos = 0
    for key, rec, alterados in pending(state):
        imagem = rec.get('image')
        if not imagem or not Path(imagem).is_file():
            log(f'{key}: imagem aplicada não existe mais ({imagem}), pulando.')
            continue
        try:
            total = apply_and_record(imagem, key, rec.get('fit', bg.FIT_FILL), state)
            log(f'{key}: {alterados} backgrounds tinham voltado ao original; imagem regravada em {total}.')
            feitos += 1
        except Exception as e:  # noqa: BLE001 - nunca impedir o jogo de abrir
            log(f'{key}: falha ao reaplicar: {e}')
    return feitos


def run_cli(game_command):
    """Modo --reaplicar: sem janela, regrava se preciso e abre o jogo se pedido.

    Pensado para as opcoes de inicializacao da Steam:
        "<caminho do app>" --reaplicar %command%
    Qualquer erro vai para o log e o jogo abre do mesmo jeito.
    """
    log_path = paths.user_data_dir() / LOG_FILE
    try:
        with open(log_path, 'a', encoding='utf-8') as log_file:
            def log(msg):
                log_file.write(f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] {msg}\n')

            state = paths.load_json(bg.STATE_FILE)
            if reapply_all(state, log):
                paths.save_json(bg.STATE_FILE, state)
    except Exception:  # noqa: BLE001
        pass

    if not game_command:
        return 0
    if sys.platform.startswith('win'):
        return subprocess.call(game_command)
    os.execvp(game_command[0], game_command)
    return 0  # nao chega aqui


def launch_option():
    """Texto para colar nas opcoes de inicializacao do Brawlhalla na Steam."""
    if getattr(sys, 'frozen', False):
        prefixo = f'"{sys.executable}"'
    else:
        main = Path(__file__).resolve().parent.parent / 'main.py'
        prefixo = f'"{sys.executable}" "{main}"'
    return f'{prefixo} --reaplicar %command%'


FLATPAK_STEAM = 'com.valvesoftware.Steam'


def flatpak_override_command(game_dir):
    """Steam Flatpak roda o comando dentro da sandbox, que nao enxerga a pasta
    do app nem a pasta de dados dele. Devolve o comando que libera o acesso,
    ou None se o jogo nao estiver na Steam Flatpak."""
    if f'/.var/app/{FLATPAK_STEAM}/' not in str(game_dir).replace('\\', '/'):
        return None
    app_dir = Path(sys.executable).parent if getattr(sys, 'frozen', False) \
        else Path(__file__).resolve().parent.parent
    return (f'flatpak override --user --filesystem="{app_dir}" '
            f'--filesystem="{paths.user_data_dir()}" {FLATPAK_STEAM}')
