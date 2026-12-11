"""Aviso de versao nova a partir do ultimo release no GitHub."""
import json
import re
import urllib.request

from core.version import REPO, __version__

API_URL = f'https://api.github.com/repos/{REPO}/releases/latest'


def parse_version(text):
    """'v2.1.0', '2.1' ou 'Versao 2.1.0' viram (2, 1, 0); sem numero, None."""
    m = re.search(r'(\d+(?:\.\d+)*)', text or '')
    if not m:
        return None
    parts = [int(p) for p in m.group(1).split('.')]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def newer_release(release, current=__version__):
    """Devolve (versao, url) se o release for mais novo que a versao atual."""
    atual = parse_version(current)
    candidatas = [v for v in (parse_version(release.get('tag_name')),
                              parse_version(release.get('name'))) if v]
    if not candidatas or atual is None:
        return None
    melhor = max(candidatas)
    if melhor > atual:
        return '.'.join(map(str, melhor)), release.get('html_url') or f'https://github.com/{REPO}/releases'
    return None


def check_for_update(timeout=5):
    """Consulta o GitHub. Qualquer falha (sem internet, limite da API) vira None."""
    req = urllib.request.Request(API_URL, headers={
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'BackgroundChanger',
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return newer_release(json.load(resp))
    except Exception:
        return None
