import queue
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from core import backgrounds as bg
from core import paths, steam

TUTORIAL_URL = 'https://youtu.be/nzBUVY051dA'
PREVIEW_SIZE = (512, 288)  # 16:9, mesma proporcao dos backgrounds do jogo
CONFIG_FILE = 'config.json'

FIT_LABELS = [
    (bg.FIT_FILL, 'Preencher (corta as bordas, sem distorcer)'),
    (bg.FIT_STRETCH, 'Esticar para 2048x1151'),
    (bg.FIT_KEEP, 'Manter o tamanho original'),
]


class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title('Background Changer para Brawlhalla')
        self.root.minsize(860, 420)

        self.config = paths.load_json(CONFIG_FILE)
        self.state = paths.load_json(bg.STATE_FILE)
        self.diretorio_brawlhalla = None
        self.imagem_selecionada = None
        self._imagem_original = None
        self._preview_photo = None
        self._tasks = queue.Queue()
        self._busy = False

        self.var_dir = tk.StringVar()
        self.var_status = tk.StringVar(value='Procurando o Brawlhalla...')
        self.var_fit = tk.StringVar(value=self.config.get('fit', bg.FIT_FILL))
        self.var_fit.trace_add('write', lambda *_: self._on_fit_change())

        self._setup_style()
        self.setup_ui()
        self.root.after(100, self._poll_tasks)
        self.root.after(150, self.detectar_diretorio)

    # ------------------------------------------------------------------ #
    # Interface
    # ------------------------------------------------------------------ #

    def _setup_style(self):
        style = ttk.Style(self.root)
        if 'clam' in style.theme_names():
            style.theme_use('clam')
        style.configure('Title.TLabel', font=('TkDefaultFont', 13, 'bold'))
        style.configure('Muted.TLabel', foreground='#666')
        style.configure('Accent.TButton', font=('TkDefaultFont', 10, 'bold'))

    def setup_ui(self):
        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill='both', expand=True)
        outer.columnconfigure(1, weight=1)
        outer.rowconfigure(1, weight=1)

        # Pasta do jogo
        dir_box = ttk.LabelFrame(outer, text='Pasta de backgrounds do jogo', padding=8)
        dir_box.grid(row=0, column=0, columnspan=2, sticky='ew')
        dir_box.columnconfigure(0, weight=1)
        self.combo_dir = ttk.Combobox(dir_box, textvariable=self.var_dir, state='readonly')
        self.combo_dir.grid(row=0, column=0, sticky='ew')
        self.combo_dir.bind('<<ComboboxSelected>>', lambda e: self.definir_diretorio(self.var_dir.get()))
        self.btn_buscar = ttk.Button(dir_box, text='Procurar de novo', command=self.detectar_diretorio)
        self.btn_buscar.grid(row=0, column=1, padx=(8, 0))
        self.btn_escolher_dir = ttk.Button(dir_box, text='Escolher pasta...', command=self.escolher_diretorio)
        self.btn_escolher_dir.grid(row=0, column=2, padx=(8, 0))

        # Coluna de acoes
        left = ttk.Frame(outer, padding=(0, 12, 12, 0))
        left.grid(row=1, column=0, sticky='nsw')

        ttk.Label(left, text='1. Imagem', style='Title.TLabel').pack(anchor='w')
        self.selecao_btn = ttk.Button(left, text='Selecionar imagem...', command=self.escolher_imagem, width=30)
        self.selecao_btn.pack(anchor='w', pady=(4, 2))
        self.lbl_imagem = ttk.Label(left, text='Nenhuma imagem selecionada', style='Muted.TLabel', wraplength=240)
        self.lbl_imagem.pack(anchor='w', pady=(0, 10))

        ttk.Label(left, text='2. Ajuste', style='Title.TLabel').pack(anchor='w')
        for value, label in FIT_LABELS:
            ttk.Radiobutton(left, text=label, value=value, variable=self.var_fit).pack(anchor='w')

        ttk.Label(left, text='3. Aplicar', style='Title.TLabel').pack(anchor='w', pady=(10, 0))
        self.btn_substituir = ttk.Button(left, text='Aplicar em todos os mapas', style='Accent.TButton',
                                         command=self.comando_substituir_imagens, width=30)
        self.btn_substituir.pack(anchor='w', pady=(4, 4))
        self.btn_restaurar_img = ttk.Button(left, text='Restaurar backgrounds originais',
                                            command=self.restaurar_imagens_originais, width=30)
        self.btn_restaurar_img.pack(anchor='w')
        self.btn_tutorial = ttk.Button(left, text='Ver tutorial', command=self.tutorial, width=30)
        self.btn_tutorial.pack(anchor='w', pady=(12, 0))

        # Preview
        right = ttk.LabelFrame(outer, text='Preview (como fica no jogo)', padding=8)
        right.grid(row=1, column=1, sticky='nsew', pady=(12, 0))
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(right, width=PREVIEW_SIZE[0], height=PREVIEW_SIZE[1],
                                background='#1e1e24', highlightthickness=0)
        self.canvas.grid(row=0, column=0)
        self._draw_empty_preview()

        # Rodape
        footer = ttk.Frame(outer, padding=(0, 10, 0, 0))
        footer.grid(row=2, column=0, columnspan=2, sticky='ew')
        footer.columnconfigure(0, weight=1)
        ttk.Label(footer, textvariable=self.var_status).grid(row=0, column=0, sticky='w')
        self.progress = ttk.Progressbar(footer, length=220, mode='determinate')
        self.progress.grid(row=0, column=1, sticky='e')

        self._refresh_buttons()

    def _refresh_buttons(self):
        has_dir = self.diretorio_brawlhalla is not None and not self._busy
        self.selecao_btn['state'] = 'normal' if not self._busy else 'disabled'
        self.btn_substituir['state'] = 'normal' if has_dir and self.imagem_selecionada else 'disabled'
        self.btn_restaurar_img['state'] = 'normal' if has_dir else 'disabled'
        for b in (self.btn_buscar, self.btn_escolher_dir):
            b['state'] = 'disabled' if self._busy else 'normal'

    # ------------------------------------------------------------------ #
    # Pasta do jogo
    # ------------------------------------------------------------------ #

    def detectar_diretorio(self):
        encontrados = steam.find_backgrounds_dirs()
        salvo = steam.normalize_game_dir(self.config.get('game_dir'))
        opcoes = [str(p) for p in encontrados]
        if salvo and str(salvo) not in opcoes:
            opcoes.insert(0, str(salvo))
        self.combo_dir['values'] = opcoes
        if salvo:
            self.definir_diretorio(salvo)
        elif opcoes:
            self.definir_diretorio(opcoes[0])
        else:
            self.diretorio_brawlhalla = None
            self.var_dir.set('')
            self.var_status.set('Nao achei o Brawlhalla nas pastas da Steam. Use "Escolher pasta...".')
            self._refresh_buttons()

    def escolher_diretorio(self):
        inicial = self.diretorio_brawlhalla or Path.home()
        escolhido = filedialog.askdirectory(
            title='Escolha a pasta do Brawlhalla (ou a mapArt/Backgrounds)', initialdir=str(inicial))
        if not escolhido:
            return
        normalizado = steam.normalize_game_dir(escolhido)
        if normalizado is None:
            messagebox.showerror(
                'Pasta invalida',
                'Nao achei mapArt/Backgrounds nessa pasta.\n\n'
                'Escolha a pasta de instalacao do Brawlhalla, a mapArt ou a Backgrounds.')
            return
        valores = list(self.combo_dir['values'])
        if str(normalizado) not in valores:
            self.combo_dir['values'] = [str(normalizado)] + valores
        self.definir_diretorio(normalizado, salvar=True)

    def definir_diretorio(self, caminho, salvar=False):
        caminho = Path(caminho)
        try:
            total = len(bg.list_backgrounds(caminho))
        except OSError as e:
            messagebox.showerror('Erro', str(e))
            return
        self.diretorio_brawlhalla = caminho
        self.var_dir.set(str(caminho))
        if salvar or self.config.get('game_dir'):
            self.config['game_dir'] = str(caminho)
            paths.save_json(CONFIG_FILE, self.config)
        msg = f'{total} backgrounds encontrados.'
        alterados = self._fora_do_aplicado()
        if alterados:
            msg += f' {alterados} nao estao com a sua imagem (o jogo atualizou?).'
        self.var_status.set(msg)
        self._refresh_buttons()

    def _fora_do_aplicado(self):
        hashes = self.state.get('applied', {}).get(str(self.diretorio_brawlhalla), {}).get('hashes')
        if not hashes:
            return 0
        try:
            return bg.count_modified(self.diretorio_brawlhalla, hashes)
        except OSError:
            return 0

    # ------------------------------------------------------------------ #
    # Imagem e preview
    # ------------------------------------------------------------------ #

    def escolher_imagem(self):
        caminho = filedialog.askopenfilename(
            title='Selecione a imagem',
            filetypes=(('Imagens', '*.jpg *.jpeg *.png *.webp *.bmp'), ('Todos os arquivos', '*')))
        if not caminho:
            return
        try:
            img = bg.load_image(caminho)
        except Exception as e:
            messagebox.showerror('Erro', f'Nao consegui abrir a imagem:\n{e}')
            return
        self.imagem_selecionada = caminho
        self._imagem_original = img
        largura, altura = img.size
        aviso = ''
        if abs(largura / altura - 16 / 9) > 0.02:
            aviso = ' (proporcao diferente de 16:9)'
        self.lbl_imagem['text'] = f'{Path(caminho).name}\n{largura}x{altura}{aviso}'
        self._update_preview()
        self._refresh_buttons()

    def _on_fit_change(self):
        self.config['fit'] = self.var_fit.get()
        paths.save_json(CONFIG_FILE, self.config)
        self._update_preview()

    def _draw_empty_preview(self):
        self.canvas.delete('all')
        self.canvas.create_text(PREVIEW_SIZE[0] // 2, PREVIEW_SIZE[1] // 2, fill='#888',
                                text='Selecione uma imagem para ver o preview')

    def _update_preview(self):
        if self._imagem_original is None:
            self._draw_empty_preview()
            return
        img = self._imagem_original
        modo = self.var_fit.get()
        if modo == bg.FIT_KEEP:
            # O jogo estica o arquivo na tela, entao o preview tambem estica
            modo = bg.FIT_STRETCH
        reduzida = img.copy()
        reduzida.thumbnail((PREVIEW_SIZE[0] * 2, PREVIEW_SIZE[1] * 2))
        quadro = bg.fit_image(reduzida, PREVIEW_SIZE, modo)
        self._preview_photo = ImageTk.PhotoImage(quadro)
        self.canvas.delete('all')
        self.canvas.create_image(0, 0, anchor='nw', image=self._preview_photo)

    def tutorial(self):
        webbrowser.open(TUTORIAL_URL)

    # ------------------------------------------------------------------ #
    # Acoes demoradas em segundo plano
    # ------------------------------------------------------------------ #

    def _run_background(self, descricao, func, on_done):
        self._busy = True
        self._refresh_buttons()
        self.var_status.set(descricao)
        self.progress['value'] = 0

        def progress(i, total):
            self._tasks.put(('progress', i * 100 / total))

        def worker():
            try:
                self._tasks.put(('done', on_done, func(progress), None))
            except Exception as e:  # noqa: BLE001 - mostrado ao usuario
                self._tasks.put(('done', on_done, None, e))

        threading.Thread(target=worker, daemon=True).start()

    def _poll_tasks(self):
        try:
            while True:
                item = self._tasks.get_nowait()
                if item[0] == 'progress':
                    self.progress['value'] = item[1]
                else:
                    _, on_done, result, error = item
                    self._busy = False
                    self.progress['value'] = 0 if error else 100
                    on_done(result, error)
                    self._refresh_buttons()
        except queue.Empty:
            pass
        self.root.after(50, self._poll_tasks)

    def comando_substituir_imagens(self):
        if not (self.diretorio_brawlhalla and self.imagem_selecionada):
            return
        diretorio = self.diretorio_brawlhalla
        imagem = self.imagem_selecionada
        modo = self.var_fit.get()
        chave = str(diretorio)
        anteriores = self.state.get('applied', {}).get(chave, {}).get('hashes', [])

        def tarefa(progress):
            return bg.substituir_imagens(imagem, diretorio, modo, paths.backup_dir(),
                                         state={'applied_hashes': anteriores}, progress=progress)

        def fim(result, error):
            if error:
                self.var_status.set('Falha ao aplicar.')
                messagebox.showerror('Erro', f'Falha ao substituir imagens:\n{error}')
                return
            total, hashes = result
            self.state.setdefault('applied', {})[chave] = {
                'image': imagem, 'fit': modo, 'hashes': hashes}
            paths.save_json(bg.STATE_FILE, self.state)
            self.var_status.set(f'Pronto: imagem aplicada em {total} mapas.')

        self._run_background('Aplicando a imagem nos mapas...', tarefa, fim)

    def restaurar_imagens_originais(self):
        if not self.diretorio_brawlhalla:
            return
        if not messagebox.askyesno('Restaurar', 'Voltar todos os backgrounds para os originais?'):
            return
        diretorio = self.diretorio_brawlhalla

        def tarefa(progress):
            return bg.restaurar_imagens_originais(
                diretorio, paths.backup_dir(), paths.resource_path('original_backgrounds'),
                progress=progress)

        def fim(result, error):
            if error:
                self.var_status.set('Falha ao restaurar.')
                messagebox.showerror('Erro', str(error))
                return
            restaurados, faltando = result
            self.state.get('applied', {}).pop(str(diretorio), None)
            paths.save_json(bg.STATE_FILE, self.state)
            self.var_status.set(f'{restaurados} backgrounds restaurados.')
            if faltando:
                messagebox.showwarning(
                    'Alguns ficaram de fora',
                    f'{len(faltando)} backgrounds nao tinham copia original e ficaram como estao:\n'
                    + ', '.join(faltando[:10]) + ('...' if len(faltando) > 10 else '')
                    + '\n\nPara recupera-los, use "Verificar integridade dos arquivos" na Steam.')

        self._run_background('Restaurando os originais...', tarefa, fim)

    def run(self):
        self.root.mainloop()
