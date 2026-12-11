"""Caminhos do app: recursos empacotados e pasta de dados do usuario."""
import json
import os
import sys
from pathlib import Path

APP_NAME = 'BrawlhallaBackgroundChanger'


def resource_path(*parts):
    """Caminho de um recurso que vai junto do app.

    No executavel do PyInstaller os recursos ficam em sys._MEIPASS; rodando
    pelo codigo, ficam na raiz do projeto. Nunca depende do diretorio atual.
    """
    base = getattr(sys, '_MEIPASS', None)
    if base is None:
        base = Path(__file__).resolve().parent.parent
    return Path(base, *parts)


def user_data_dir():
    """Pasta onde o app guarda configuracao e o backup dos originais."""
    if sys.platform.startswith('win'):
        base = Path(os.environ.get('APPDATA') or Path.home() / 'AppData' / 'Roaming')
    elif sys.platform == 'darwin':
        base = Path.home() / 'Library' / 'Application Support'
    else:
        # Dentro da sandbox da Steam Flatpak (modo --reaplicar) o XDG_DATA_HOME
        # aponta para a pasta da Steam; a pasta de dados tem que ser a mesma.
        xdg = None if os.environ.get('FLATPAK_ID') else os.environ.get('XDG_DATA_HOME')
        base = Path(xdg or Path.home() / '.local' / 'share')
    path = base / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def backup_dir():
    return user_data_dir() / 'backup_originais'


def _json_path(name):
    return user_data_dir() / name


def load_json(name, default=None):
    try:
        with open(_json_path(name), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {} if default is None else default


def save_json(name, data):
    path = _json_path(name)
    tmp = path.with_suffix('.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
