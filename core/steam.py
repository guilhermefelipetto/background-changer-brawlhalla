"""Busca da pasta de backgrounds do Brawlhalla nas instalacoes da Steam."""
import os
import string
import sys
from pathlib import Path

BRAWLHALLA_APP_ID = '291550'
BACKGROUNDS_SUBPATH = Path('mapArt') / 'Backgrounds'


def parse_vdf(text):
    """Parser minimo do formato KeyValues (VDF) da Steam."""
    tokens = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif c == '/' and text.startswith('//', i):
            nl = text.find('\n', i)
            i = n if nl == -1 else nl + 1
        elif c in '{}':
            tokens.append(c)
            i += 1
        elif c == '"':
            i += 1
            buf = []
            while i < n and text[i] != '"':
                if text[i] == '\\' and i + 1 < n:
                    i += 1
                    buf.append({'n': '\n', 't': '\t'}.get(text[i], text[i]))
                else:
                    buf.append(text[i])
                i += 1
            tokens.append(('s', ''.join(buf)))
            i += 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in '{}"':
                j += 1
            tokens.append(('s', text[i:j]))
            i = j

    def parse_block(pos):
        result = {}
        while pos < len(tokens):
            tok = tokens[pos]
            if tok == '}':
                return result, pos + 1
            if tok == '{':
                pos += 1
                continue
            key = tok[1]
            pos += 1
            if pos >= len(tokens):
                break
            nxt = tokens[pos]
            if nxt == '{':
                value, pos = parse_block(pos + 1)
            elif nxt == '}':
                break
            else:
                value = nxt[1]
                pos += 1
            result[key] = value
        return result, pos

    return parse_block(0)[0]


def _read_vdf(path):
    try:
        return parse_vdf(Path(path).read_text(encoding='utf-8', errors='replace'))
    except OSError:
        return {}


def _windows_registry_roots():
    roots = []
    try:
        import winreg
    except ImportError:
        return roots
    keys = [
        (winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
        (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath'),
        (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Valve\Steam', 'InstallPath'),
    ]
    for hive, key, value in keys:
        try:
            with winreg.OpenKey(hive, key) as k:
                roots.append(Path(winreg.QueryValueEx(k, value)[0]))
        except OSError:
            pass
    return roots


def steam_roots():
    """Pastas candidatas de instalacao da Steam no sistema atual."""
    home = Path.home()
    candidates = []
    if sys.platform.startswith('win'):
        candidates += _windows_registry_roots()
        for env in ('ProgramFiles(x86)', 'ProgramFiles'):
            if os.environ.get(env):
                candidates.append(Path(os.environ[env]) / 'Steam')
        # Bibliotecas soltas em outras unidades (o metodo antigo do app)
        for letter in string.ascii_uppercase[2:]:
            drive = Path(f'{letter}:\\')
            for sub in ('Program Files (x86)\\Steam', 'Program Files\\Steam',
                        'Steam', 'SteamLibrary', 'Games\\Steam', 'Games\\SteamLibrary'):
                candidates.append(drive / sub)
    elif sys.platform == 'darwin':
        candidates.append(home / 'Library' / 'Application Support' / 'Steam')
    else:
        flatpak = home / '.var' / 'app' / 'com.valvesoftware.Steam'
        candidates += [
            home / '.steam' / 'steam',
            home / '.steam' / 'root',
            home / '.local' / 'share' / 'Steam',
            flatpak / '.local' / 'share' / 'Steam',
            flatpak / 'data' / 'Steam',
            home / 'snap' / 'steam' / 'common' / '.local' / 'share' / 'Steam',
        ]
    return [p for p in candidates if _safe_isdir(p / 'steamapps')]


def _safe_isdir(path):
    try:
        return path.is_dir()
    except OSError:
        return False


def library_folders(root):
    """Bibliotecas da Steam listadas no libraryfolders.vdf, incluindo a raiz."""
    libs = [Path(root)]
    for vdf in (Path(root) / 'steamapps' / 'libraryfolders.vdf',
                Path(root) / 'config' / 'libraryfolders.vdf'):
        data = _read_vdf(vdf)
        folders = data.get('libraryfolders') or data.get('LibraryFolders') or {}
        for entry in folders.values():
            path = entry.get('path') if isinstance(entry, dict) else entry
            if isinstance(path, str) and path and not path.isdigit():
                libs.append(Path(path))
    return libs


def _game_dir_in_library(lib):
    steamapps = lib / 'steamapps'
    installdir = 'Brawlhalla'
    manifest = _read_vdf(steamapps / f'appmanifest_{BRAWLHALLA_APP_ID}.acf')
    if manifest.get('AppState', {}).get('installdir'):
        installdir = manifest['AppState']['installdir']
    return steamapps / 'common' / installdir


def find_backgrounds_dirs():
    """Todas as pastas mapArt/Backgrounds do Brawlhalla encontradas, sem repeticao."""
    found, seen = [], set()
    for root in steam_roots():
        for lib in library_folders(root):
            bg = normalize_game_dir(_game_dir_in_library(lib))
            if bg is None:
                continue
            key = os.path.normcase(str(bg.resolve()))
            if key not in seen:
                seen.add(key)
                found.append(bg)
    return found


def normalize_game_dir(path):
    """Aceita a pasta do jogo, a mapArt ou a Backgrounds e devolve a Backgrounds.

    Tambem procura dentro de um pacote .app do macOS. Devolve None se nao achar.
    """
    if not path:
        return None
    path = Path(path)
    candidates = [path, path / 'Backgrounds', path / BACKGROUNDS_SUBPATH]
    if path.suffix == '.app' or (path / 'Contents').is_dir():
        candidates.append(path / 'Contents' / 'Resources' / BACKGROUNDS_SUBPATH)
    for c in candidates:
        if c.name.lower() == 'backgrounds' and c.parent.name.lower() == 'mapart' and _safe_isdir(c):
            return c
    return None
