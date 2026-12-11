import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image

from core import backgrounds as bg
from core import paths, reapply, update


class UpdateTests(unittest.TestCase):
    def test_parse_version(self):
        self.assertEqual(update.parse_version('v2.0.0'), (2, 0, 0))
        self.assertEqual(update.parse_version('Versao 2.1'), (2, 1, 0))
        self.assertIsNone(update.parse_version('sem numero'))

    def test_newer_release_uses_highest_of_tag_and_name(self):
        rel = {'tag_name': 'v2.0.0', 'name': '2.1.0', 'html_url': 'u'}
        self.assertEqual(update.newer_release(rel, '2.0.5'), ('2.1.0', 'u'))
        self.assertIsNone(update.newer_release(rel, '3.0.0'))

    def test_check_never_raises(self):
        with mock.patch('urllib.request.urlopen', side_effect=OSError('sem rede')):
            self.assertIsNone(update.check_for_update())


class ReapplyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.env = mock.patch.dict(os.environ, {'XDG_DATA_HOME': str(base / 'data'),
                                                'APPDATA': str(base / 'data')})
        self.env.start()
        self.game = base / 'Brawlhalla' / 'mapArt' / 'Backgrounds'
        for i in range(3):
            self.game.mkdir(parents=True, exist_ok=True)
            Image.new('RGB', (2048, 1151), (i * 50, 0, 0)).save(self.game / f'BG_{i}.jpg')
        self.image = base / 'minha.jpg'
        Image.new('RGB', (1920, 1080), (0, 0, 200)).save(self.image)

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_reapply_after_game_restores_files(self):
        state = {}
        reapply.apply_and_record(self.image, self.game, bg.FIT_FILL, state)
        os.remove(self.image)  # a copia guardada pelo app continua valendo
        self.assertEqual(reapply.pending(state), [])

        # Simula o jogo atualizando: um background volta, outro e novo
        Image.new('RGB', (2048, 1151), (9, 9, 9)).save(self.game / 'BG_0.jpg')
        Image.new('RGB', (2048, 1151), (8, 8, 8)).save(self.game / 'BG_Novo.jpg')
        self.assertEqual(reapply.pending(state)[0][2], 2)

        self.assertEqual(reapply.reapply_all(state, log=lambda m: None), 1)
        self.assertEqual(reapply.pending(state), [])
        backup = paths.backup_dir()
        self.assertTrue((backup / 'BG_Novo.jpg').exists())  # arte nova entrou no backup

    def test_cli_saves_state_and_ignores_missing_game_command(self):
        state = {}
        reapply.apply_and_record(self.image, self.game, bg.FIT_FILL, state)
        paths.save_json(bg.STATE_FILE, state)
        Image.new('RGB', (2048, 1151), (9, 9, 9)).save(self.game / 'BG_1.jpg')
        self.assertEqual(reapply.run_cli([]), 0)
        self.assertEqual(reapply.pending(paths.load_json(bg.STATE_FILE)), [])
        log = (paths.user_data_dir() / reapply.LOG_FILE).read_text(encoding='utf-8')
        self.assertIn('imagem regravada em 3', log)


if __name__ == '__main__':
    unittest.main()
