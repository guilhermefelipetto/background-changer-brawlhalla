import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image

from core import backgrounds as bg
from core import steam


def make_img(path, size=(2048, 1151), color=(10, 20, 30), fmt='JPEG'):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new('RGB', size, color).save(path, fmt)


class SteamTests(unittest.TestCase):
    def test_parse_vdf_windows_paths(self):
        text = '''"libraryfolders"
{
\t"0" { "path" "C:\\\\Program Files (x86)\\\\Steam" "apps" { "291550" "1" } }
\t"1" { "path" "D:\\\\SteamLibrary" }
}'''
        data = steam.parse_vdf(text)
        paths = [v['path'] for v in data['libraryfolders'].values()]
        self.assertEqual(paths, ['C:\\Program Files (x86)\\Steam', 'D:\\SteamLibrary'])

    def test_finds_game_in_flatpak_and_extra_library(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            root = home / '.var/app/com.valvesoftware.Steam/.local/share/Steam'
            extra = home / 'jogos' / 'SteamLibrary'
            (root / 'steamapps').mkdir(parents=True)
            (root / 'steamapps' / 'libraryfolders.vdf').write_text(
                f'"libraryfolders" {{ "0" {{ "path" "{root}" }} "1" {{ "path" "{extra}" }} }}')
            game = extra / 'steamapps/common/Brawlhalla/mapArt/Backgrounds'
            game.mkdir(parents=True)
            with mock.patch.object(Path, 'home', return_value=home), \
                    mock.patch.object(sys, 'platform', 'linux'):
                found = steam.find_backgrounds_dirs()
            self.assertEqual([p.resolve() for p in found], [game.resolve()])

    def test_normalize_accepts_game_mapart_or_backgrounds(self):
        with tempfile.TemporaryDirectory() as d:
            game = Path(d) / 'Brawlhalla'
            target = game / 'mapArt' / 'Backgrounds'
            target.mkdir(parents=True)
            for p in (game, game / 'mapArt', target):
                self.assertEqual(steam.normalize_game_dir(p), target)
            self.assertIsNone(steam.normalize_game_dir(Path(d)))


class BackgroundTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.game = base / 'game' / 'mapArt' / 'Backgrounds'
        self.backup = base / 'backup'
        self.bundled = base / 'bundled'
        self.originals = {}
        for i, name in enumerate(['BG_A.jpg', 'BG_B.jpg', 'BG_C.jpg']):
            make_img(self.game / name, color=(i * 40, 0, 0))
            self.originals[name] = bg.file_hash(self.game / name)
        make_img(self.game / 'BG_Tall.jpg', size=(2048, 1154), color=(0, 99, 0))
        self.originals['BG_Tall.jpg'] = bg.file_hash(self.game / 'BG_Tall.jpg')
        self.custom = base / 'minha.png'
        Image.new('RGBA', (800, 600), (200, 100, 50, 128)).save(self.custom)

    def tearDown(self):
        self.tmp.cleanup()

    def test_apply_backs_up_and_writes_real_jpeg_in_each_size(self):
        n, hashes = bg.substituir_imagens(self.custom, self.game, bg.FIT_FILL, self.backup)
        self.assertEqual(n, 4)
        self.assertEqual(sorted(p.name for p in self.backup.iterdir()), sorted(self.originals))
        for p in self.game.iterdir():
            with Image.open(p) as im:
                self.assertEqual(im.format, 'JPEG')
                self.assertEqual(im.size, (2048, 1154) if p.name == 'BG_Tall.jpg' else (2048, 1151))
        self.assertEqual(len(hashes), 2)
        self.assertEqual(bg.count_modified(self.game, hashes), 0)

    def test_second_apply_does_not_overwrite_backup_with_custom(self):
        _, hashes = bg.substituir_imagens(self.custom, self.game, bg.FIT_FILL, self.backup)
        bg.substituir_imagens(self.custom, self.game, bg.FIT_STRETCH, self.backup,
                              state={'applied_hashes': hashes})
        for name, h in self.originals.items():
            self.assertEqual(bg.file_hash(self.backup / name), h)

    def test_legacy_custom_images_are_not_backed_up(self):
        for name in self.originals:
            make_img(self.game / name, color=(1, 2, 3))
        bg.update_backup(self.game, self.backup)
        self.assertEqual(list(self.backup.iterdir()), [])

    def test_restore_uses_backup_then_bundled(self):
        _, hashes = bg.substituir_imagens(self.custom, self.game, bg.FIT_FILL, self.backup)
        os.remove(self.backup / 'BG_C.jpg')
        make_img(self.bundled / 'BG_C.jpg', color=(7, 7, 7))
        restored, missing = bg.restaurar_imagens_originais(self.game, self.backup, self.bundled)
        self.assertEqual((restored, missing), (4, []))
        self.assertEqual(bg.file_hash(self.game / 'BG_A.jpg'), self.originals['BG_A.jpg'])
        self.assertEqual(bg.file_hash(self.game / 'BG_C.jpg'), bg.file_hash(self.bundled / 'BG_C.jpg'))

    def test_restore_without_sources_touches_nothing(self):
        bg.substituir_imagens(self.custom, self.game, bg.FIT_FILL)
        before = {p.name: bg.file_hash(p) for p in self.game.iterdir()}
        with self.assertRaises(FileNotFoundError):
            bg.restaurar_imagens_originais(self.game, self.backup, self.tmp.name + '/nao_existe')
        self.assertEqual({p.name: bg.file_hash(p) for p in self.game.iterdir()}, before)

    def test_restore_keeps_files_without_source(self):
        bg.substituir_imagens(self.custom, self.game, bg.FIT_FILL, self.backup)
        make_img(self.game / 'BG_Novo.jpg', color=(5, 5, 5))
        restored, missing = bg.restaurar_imagens_originais(self.game, self.backup, None)
        self.assertEqual((restored, missing), (4, ['BG_Novo.jpg']))
        self.assertTrue((self.game / 'BG_Novo.jpg').exists())


if __name__ == '__main__':
    unittest.main()
