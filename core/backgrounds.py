"""Aplicar e restaurar os backgrounds do jogo sem nunca deixar a pasta vazia."""
import hashlib
import io
import os
import tempfile
from collections import Counter
from pathlib import Path

from PIL import Image, ImageOps

IMAGE_EXTS = ('.jpg', '.jpeg', '.png')
DEFAULT_SIZE = (2048, 1151)

# Modos de ajuste da imagem ao tamanho de cada background do jogo
FIT_FILL = 'preencher'    # corta as bordas para preencher sem distorcer
FIT_STRETCH = 'esticar'   # estica para o tamanho exato
FIT_KEEP = 'original'     # mantem o tamanho da imagem escolhida

STATE_FILE = 'estado.json'


def list_backgrounds(directory):
    directory = Path(directory)
    if not directory.is_dir():
        raise FileNotFoundError(f'Pasta de backgrounds nao encontrada: {directory}')
    return sorted(p for p in directory.iterdir()
                  if p.is_file() and p.suffix.lower() in IMAGE_EXTS)


def file_hash(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def image_size(path):
    try:
        with Image.open(path) as img:
            return img.size
    except Exception:
        return DEFAULT_SIZE


def verificar_tamanho(imagem_path):
    with Image.open(imagem_path) as img:
        return img.size == DEFAULT_SIZE


def load_image(path):
    """Abre a imagem ja girada pela orientacao EXIF e em RGB."""
    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode in ('RGBA', 'LA', 'P'):
            img = img.convert('RGBA')
            fundo = Image.new('RGB', img.size, (0, 0, 0))
            fundo.paste(img, mask=img.split()[-1])
            return fundo
        return img.convert('RGB')


def fit_image(img, size, mode):
    if mode == FIT_KEEP or img.size == tuple(size):
        return img
    if mode == FIT_STRETCH:
        return img.resize(size, Image.Resampling.LANCZOS)
    return ImageOps.fit(img, size, Image.Resampling.LANCZOS)


def encode(img, ext):
    buf = io.BytesIO()
    if ext.lower() == '.png':
        img.save(buf, 'PNG', optimize=True)
    else:
        img.save(buf, 'JPEG', quality=92, optimize=True)
    return buf.getvalue()


def atomic_write(path, data):
    """Grava num temporario na mesma pasta e troca de uma vez."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.bgchanger_', suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def atomic_copy(src, dst):
    with open(src, 'rb') as f:
        atomic_write(dst, f.read())


# --------------------------------------------------------------------- #
# Backup dos originais
# --------------------------------------------------------------------- #

def update_backup(game_dir, backup_dir, applied_hashes=()):
    """Guarda copia dos backgrounds originais que estao na pasta do jogo.

    So entra no backup o arquivo que parece original: o hash nao e de uma
    imagem aplicada pelo app e nao se repete em outros arquivos da pasta (uma
    imagem repetida em varios mapas e personalizada, de versao antiga do app
    ou de troca manual). Assim, quando o jogo atualiza e traz arte nova, o
    backup acompanha. Devolve quantos arquivos foram guardados.
    """
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    files = list_backgrounds(game_dir)
    hashes = {p: file_hash(p) for p in files}
    repeated = {h for h, c in Counter(hashes.values()).items() if c > 1}
    applied = set(applied_hashes)
    saved = 0
    for path, h in hashes.items():
        if h in applied or h in repeated:
            continue
        dst = backup_dir / path.name
        if dst.exists() and file_hash(dst) == h:
            continue
        atomic_copy(path, dst)
        saved += 1
    return saved


# --------------------------------------------------------------------- #
# Aplicar
# --------------------------------------------------------------------- #

def substituir_imagens(imagem_substituta, game_dir, mode=FIT_FILL, backup_dir=None,
                       state=None, progress=None):
    """Aplica a imagem em todos os backgrounds do jogo.

    Cada arquivo recebe a imagem no proprio formato (JPEG ou PNG de verdade,
    conforme a extensao) e, salvo no modo original, no proprio tamanho.
    Antes de mexer em qualquer coisa, atualiza o backup dos originais.
    Devolve (quantidade, hashes_aplicados).
    """
    state = state if state is not None else {}
    targets = list_backgrounds(game_dir)
    if not targets:
        raise FileNotFoundError('Nenhum background encontrado na pasta do jogo.')

    if backup_dir is not None:
        update_backup(game_dir, backup_dir, state.get('applied_hashes', ()))

    img = load_image(imagem_substituta)
    cache = {}
    applied = set()
    for i, target in enumerate(targets, 1):
        size = image_size(target)
        key = (size if mode != FIT_KEEP else None, target.suffix.lower() == '.png')
        if key not in cache:
            data = encode(fit_image(img, size, mode), target.suffix)
            cache[key] = (data, hashlib.sha256(data).hexdigest())
        data, h = cache[key]
        atomic_write(target, data)
        applied.add(h)
        if progress:
            progress(i, len(targets))
    return len(targets), sorted(applied)


# --------------------------------------------------------------------- #
# Restaurar
# --------------------------------------------------------------------- #

def restaurar_imagens_originais(game_dir, backup_dir, bundled_dir, progress=None):
    """Volta os backgrounds originais sem apagar nada antes.

    Para cada background do jogo, usa a copia do backup (tirada da propria
    instalacao) e, se nao houver, a copia que vem junto do app. A origem de
    todos os arquivos e conferida antes da primeira escrita; arquivo sem
    origem fica como esta. Devolve (restaurados, sem_origem).
    """
    targets = list_backgrounds(game_dir)
    sources = []
    missing = []
    for target in targets:
        src = None
        for base in (backup_dir, bundled_dir):
            if base is None:
                continue
            cand = Path(base) / target.name
            if cand.is_file():
                src = cand
                break
        if src is None:
            missing.append(target.name)
        else:
            sources.append((src, target))

    if not sources:
        raise FileNotFoundError(
            'Nao achei nenhuma copia dos backgrounds originais para restaurar. '
            'Use "Verificar integridade dos arquivos" na Steam para baixar os originais de novo.')

    for i, (src, target) in enumerate(sources, 1):
        atomic_copy(src, target)
        if progress:
            progress(i, len(sources))
    return len(sources), missing


def count_modified(game_dir, applied_hashes):
    """Quantos backgrounds do jogo nao estao com a imagem aplicada pelo app."""
    applied = set(applied_hashes)
    if not applied:
        return 0
    return sum(1 for p in list_backgrounds(game_dir) if file_hash(p) not in applied)
