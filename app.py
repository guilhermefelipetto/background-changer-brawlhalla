import queue
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import backgrounds as bg
from core import paths, reapply, steam, update
from core.version import __version__

TUTORIAL_URL = 'https://youtu.be/nzBUVY051dA'
PREVIEW_SIZE = (560, 315)  # 16:9, mesma proporcao dos backgrounds do jogo
CONFIG_FILE = 'config.json'

ACCENT = '#E8A33D'
ACCENT_HOVER = '#C98A2B'
MUTED = '#9AA0A6'
CARD = ('#EBEBEB', '#22252B')
WARN_BG = ('#FFF1D6', '#3A2E17')
DISABLED = ('#C9C9C9', '#3A3E45')
# Laranja mais escuro no ajuste selecionado, para o texto claro ter contraste
SELECTED = '#A8641F'
SELECTED_HOVER = '#8F5418'

FIT_OPTIONS = {'Preencher': bg.FIT_FILL, 'Esticar': bg.FIT_STRETCH, 'Original': bg.FIT_KEEP}
FIT_HELP = {
    bg.FIT_FILL: 'Corta as bordas para preencher a tela, sem distorcer.',
    bg.FIT_STRETCH: 'Estica a imagem para 2048x1151, pode distorcer.',
    bg.FIT_KEEP: 'Grava a imagem como ela é; o jogo estica na tela.',
}


class App:
    def __init__(self):
        ctk.set_appearance_mode('dark')
        ctk.set_default_color_theme('dark-blue')
        self.root = ctk.CTk()
        self.root.title(f'Background Changer para Brawlhalla {__version__}')
        self.root.geometry('980x700')
        self.root.minsize(920, 680)

        self.config = paths.load_json(CONFIG_FILE)
        self.state = paths.load_json(bg.STATE_FILE)
        self.diretorio_brawlhalla = None
        self.imagem_selecionada = None
        self._imagem_original = None
        self._tasks = queue.Queue()
        self._busy = False

        fit_inicial = self.config.get('fit', bg.FIT_FILL)
        self.var_fit_label = tk.StringVar(
            value=next((k for k, v in FIT_OPTIONS.items() if v == fit_inicial), 'Preencher'))
        self.var_status = tk.StringVar(value='Procurando o Brawlhalla...')

        self.setup_ui()
        self.root.after(100, self._poll_tasks)
        self.root.after(150, self.detectar_diretorio)
        self.root.after(800, self._verificar_atualizacao)

    @property
    def fit(self):
        return FIT_OPTIONS.get(self.var_fit_label.get(), bg.FIT_FILL)

    # ------------------------------------------------------------------ #
    # Interface
    # ------------------------------------------------------------------ #

    def _button(self, parent, text, command, primary=False, **kw):
        kw.setdefault('height', 34)
        if primary:
            kw.setdefault('fg_color', ACCENT)
            kw.setdefault('hover_color', ACCENT_HOVER)
            kw.setdefault('text_color', '#1B1B1B')
            kw.setdefault('font', ctk.CTkFont(weight='bold'))
        else:
            kw.setdefault('fg_color', 'transparent')
            kw.setdefault('border_width', 1)
            kw.setdefault('border_color', ('#B0B0B0', '#4A4F57'))
            kw.setdefault('text_color', ('#1B1B1B', '#E6E6E6'))
            kw.setdefault('hover_color', ('#DADADA', '#2E3239'))
        return ctk.CTkButton(parent, text=text, command=command, **kw)

    def setup_ui(self):
        root = self.root
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(3, weight=1)

        # Cabecalho
        header = ctk.CTkFrame(root, fg_color='transparent')
        header.grid(row=0, column=0, sticky='ew', padx=20, pady=(16, 6))
        header.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(header, text='Background Changer',
                     font=ctk.CTkFont(size=22, weight='bold')).grid(row=0, column=0, sticky='w')
        ctk.CTkLabel(header, text=f'v{__version__}', text_color=MUTED).grid(
            row=0, column=1, sticky='w', padx=(10, 0), pady=(6, 0))
        self.btn_atualizacao = self._button(header, '', self._abrir_release, primary=True)
        self.btn_tutorial = self._button(header, 'Ver tutorial', self.tutorial, width=110)
        self.btn_tutorial.grid(row=0, column=3, sticky='e')

        # Pasta do jogo
        dir_card = ctk.CTkFrame(root, fg_color=CARD, corner_radius=10)
        dir_card.grid(row=1, column=0, sticky='ew', padx=20, pady=6)
        dir_card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(dir_card, text='Pasta do jogo', font=ctk.CTkFont(weight='bold')).grid(
            row=0, column=0, padx=(14, 10), pady=12)
        self.combo_dir = ctk.CTkComboBox(dir_card, values=[], state='readonly', height=34,
                                         command=self.definir_diretorio)
        self.combo_dir.grid(row=0, column=1, sticky='ew', pady=12)
        self.btn_buscar = self._button(dir_card, 'Procurar de novo', self.detectar_diretorio, width=130)
        self.btn_buscar.grid(row=0, column=2, padx=(10, 0), pady=12)
        self.btn_escolher_dir = self._button(dir_card, 'Escolher pasta...', self.escolher_diretorio, width=130)
        self.btn_escolher_dir.grid(row=0, column=3, padx=(10, 14), pady=12)

        # Aviso de backgrounds que voltaram ao original
        self.reapply_bar = ctk.CTkFrame(root, fg_color=WARN_BG, corner_radius=10)
        self.reapply_bar.grid_columnconfigure(0, weight=1)
        self.lbl_reapply = ctk.CTkLabel(self.reapply_bar, text='', anchor='w', justify='left')
        self.lbl_reapply.grid(row=0, column=0, sticky='ew', padx=14, pady=10)
        self.btn_reaplicar = self._button(self.reapply_bar, 'Reaplicar', self.comando_reaplicar,
                                          primary=True, width=110)
        self.btn_reaplicar.grid(row=0, column=1, padx=(0, 14), pady=10)

        # Corpo: acoes e preview
        body = ctk.CTkFrame(root, fg_color='transparent')
        body.grid(row=3, column=0, sticky='nsew', padx=20, pady=6)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(body, fg_color=CARD, corner_radius=10, width=300)
        left.grid(row=0, column=0, sticky='nsw', padx=(0, 12))
        left.grid_propagate(False)
        left.grid_columnconfigure(0, weight=1)
        pad = {'padx': 16, 'sticky': 'ew'}

        ctk.CTkLabel(left, text='1. Imagem', font=ctk.CTkFont(size=15, weight='bold'),
                     anchor='w').grid(row=0, column=0, pady=(16, 4), **pad)
        self.selecao_btn = self._button(left, 'Selecionar imagem...', self.escolher_imagem)
        self.selecao_btn.grid(row=1, column=0, **pad)
        self.lbl_imagem = ctk.CTkLabel(left, text='Nenhuma imagem selecionada', text_color=MUTED,
                                       anchor='w', justify='left', wraplength=260)
        self.lbl_imagem.grid(row=2, column=0, pady=(4, 12), **pad)

        ctk.CTkLabel(left, text='2. Ajuste', font=ctk.CTkFont(size=15, weight='bold'),
                     anchor='w').grid(row=3, column=0, pady=(0, 4), **pad)
        self.seg_fit = ctk.CTkSegmentedButton(
            left, values=list(FIT_OPTIONS), variable=self.var_fit_label,
            command=lambda _v: self._on_fit_change(),
            selected_color=SELECTED, selected_hover_color=SELECTED_HOVER, text_color=('#1B1B1B', '#F2F2F2'))
        self.seg_fit.grid(row=4, column=0, **pad)
        self.lbl_fit = ctk.CTkLabel(left, text=FIT_HELP[self.fit], text_color=MUTED, anchor='w',
                                    justify='left', wraplength=260)
        self.lbl_fit.grid(row=5, column=0, pady=(4, 12), **pad)

        ctk.CTkLabel(left, text='3. Aplicar', font=ctk.CTkFont(size=15, weight='bold'),
                     anchor='w').grid(row=6, column=0, pady=(0, 4), **pad)
        self.btn_substituir = self._button(left, 'Aplicar em todos os mapas',
                                           self.comando_substituir_imagens, primary=True, height=40)
        self.btn_substituir.grid(row=7, column=0, **pad)
        self.btn_restaurar_img = self._button(left, 'Restaurar originais', self.restaurar_imagens_originais)
        self.btn_restaurar_img.grid(row=8, column=0, pady=(8, 0), **pad)

        left.grid_rowconfigure(9, weight=1)
        self.btn_auto = self._button(left, 'Reaplicar ao abrir o jogo...', self.mostrar_reaplicar_auto)
        self.btn_auto.grid(row=10, column=0, pady=(0, 16), **pad)

        right = ctk.CTkFrame(body, fg_color=CARD, corner_radius=10)
        right.grid(row=0, column=1, sticky='nsew')
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(right, text='Preview: como fica no jogo', font=ctk.CTkFont(weight='bold'),
                     anchor='w').grid(row=0, column=0, sticky='ew', padx=16, pady=(14, 6))
        self.preview = ctk.CTkLabel(right, text='Selecione uma imagem para ver o preview',
                                    text_color=MUTED, width=PREVIEW_SIZE[0], height=PREVIEW_SIZE[1],
                                    fg_color=('#D5D5D5', '#16181C'), corner_radius=8)
        self.preview.grid(row=1, column=0, padx=16, pady=(0, 16))

        # Rodape
        footer = ctk.CTkFrame(root, fg_color='transparent')
        footer.grid(row=4, column=0, sticky='ew', padx=20, pady=(4, 14))
        footer.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(footer, textvariable=self.var_status, anchor='w', text_color=MUTED).grid(
            row=0, column=0, sticky='ew')
        self.progress = ctk.CTkProgressBar(footer, width=220, progress_color=ACCENT)
        self.progress.set(0)
        self.progress.grid(row=0, column=1, sticky='e')
        self.progress.grid_remove()  # so aparece durante uma tarefa

        self._refresh_buttons()

    def _refresh_buttons(self):
        livre = not self._busy
        tem_dir = self.diretorio_brawlhalla is not None and livre

        def set_state(widget, ok):
            widget.configure(state='normal' if ok else 'disabled')
            if widget in (self.btn_substituir, self.btn_reaplicar):
                # Botao principal desativado fica cinza, para nao parecer clicavel
                widget.configure(fg_color=ACCENT if ok else DISABLED,
                                 text_color_disabled=MUTED)

        set_state(self.selecao_btn, livre)
        set_state(self.btn_substituir, tem_dir and self.imagem_selecionada is not None)
        set_state(self.btn_restaurar_img, tem_dir)
        set_state(self.btn_reaplicar, tem_dir)
        set_state(self.btn_buscar, livre)
        set_state(self.btn_escolher_dir, livre)
        set_state(self.seg_fit, livre)
        self.combo_dir.configure(state='readonly' if livre else 'disabled')

    # ------------------------------------------------------------------ #
    # Pasta do jogo
    # ------------------------------------------------------------------ #

    def detectar_diretorio(self):
        encontrados = [str(p) for p in steam.find_backgrounds_dirs()]
        salvo = steam.normalize_game_dir(self.config.get('game_dir'))
        if salvo and str(salvo) not in encontrados:
            encontrados.insert(0, str(salvo))
        self.combo_dir.configure(values=encontrados)
        if salvo:
            self.definir_diretorio(str(salvo))
        elif encontrados:
            self.definir_diretorio(encontrados[0])
        else:
            self.diretorio_brawlhalla = None
            self.combo_dir.set('')
            self.var_status.set('Não achei o Brawlhalla nas pastas da Steam. Use "Escolher pasta...".')
            self._atualizar_aviso_reaplicar()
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
                'Pasta inválida',
                'Não achei mapArt/Backgrounds nessa pasta.\n\n'
                'Escolha a pasta de instalação do Brawlhalla, a mapArt ou a Backgrounds.')
            return
        valores = list(self.combo_dir.cget('values') or [])
        if str(normalizado) not in valores:
            self.combo_dir.configure(values=[str(normalizado)] + valores)
        self.definir_diretorio(str(normalizado), salvar=True)

    def definir_diretorio(self, caminho, salvar=False):
        caminho = Path(caminho)
        try:
            total = len(bg.list_backgrounds(caminho))
        except OSError as e:
            messagebox.showerror('Erro', str(e))
            return
        self.diretorio_brawlhalla = caminho
        self.combo_dir.set(str(caminho))
        if salvar or self.config.get('game_dir'):
            self.config['game_dir'] = str(caminho)
            paths.save_json(CONFIG_FILE, self.config)
        self.var_status.set(f'{total} backgrounds encontrados.')
        self._atualizar_aviso_reaplicar()
        self._refresh_buttons()

    def _registro_aplicado(self):
        return self.state.get('applied', {}).get(str(self.diretorio_brawlhalla))

    def _atualizar_aviso_reaplicar(self):
        rec = self._registro_aplicado() if self.diretorio_brawlhalla else None
        alterados = 0
        if rec:
            try:
                alterados = bg.count_modified(self.diretorio_brawlhalla, rec.get('hashes', []))
            except OSError:
                alterados = 0
        if alterados:
            self.lbl_reapply.configure(
                text=f'{alterados} backgrounds voltaram ao original (o jogo atualizou ou a Steam '
                     f'verificou os arquivos). Quer aplicar a sua imagem de novo?')
            self.reapply_bar.grid(row=2, column=0, sticky='ew', padx=20, pady=6)
        else:
            self.reapply_bar.grid_remove()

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
            messagebox.showerror('Erro', f'Não consegui abrir a imagem:\n{e}')
            return
        self.imagem_selecionada = caminho
        self._imagem_original = img
        largura, altura = img.size
        detalhes = f'{largura}x{altura}'
        if abs(largura / altura - 16 / 9) > 0.02:
            detalhes += ', proporção diferente de 16:9'
        if largura < 1280:
            detalhes += ', resolução baixa'
        self.lbl_imagem.configure(text=f'{Path(caminho).name}\n{detalhes}')
        self._update_preview()
        self._refresh_buttons()

    def _on_fit_change(self):
        self.config['fit'] = self.fit
        paths.save_json(CONFIG_FILE, self.config)
        self.lbl_fit.configure(text=FIT_HELP[self.fit])
        self._update_preview()

    def _update_preview(self):
        if self._imagem_original is None:
            return
        modo = self.fit
        if modo == bg.FIT_KEEP:
            modo = bg.FIT_STRETCH  # o jogo estica o arquivo na tela
        reduzida = self._imagem_original.copy()
        reduzida.thumbnail((PREVIEW_SIZE[0] * 2, PREVIEW_SIZE[1] * 2))
        quadro = bg.fit_image(reduzida, PREVIEW_SIZE, modo)
        foto = ctk.CTkImage(light_image=quadro, dark_image=quadro, size=PREVIEW_SIZE)
        self.preview.configure(image=foto, text='')
        self.preview.image = foto

    def tutorial(self):
        webbrowser.open(TUTORIAL_URL)

    # ------------------------------------------------------------------ #
    # Atualizacao do app
    # ------------------------------------------------------------------ #

    def _verificar_atualizacao(self):
        def worker():
            resultado = update.check_for_update()
            if resultado:
                self._tasks.put(('update', resultado))

        threading.Thread(target=worker, daemon=True).start()

    def _mostrar_atualizacao(self, resultado):
        versao, url = resultado
        self._release_url = url
        self.btn_atualizacao.configure(text=f'Nova versão {versao} disponível')
        self.btn_atualizacao.grid(row=0, column=2, sticky='e', padx=(0, 10))

    def _abrir_release(self):
        webbrowser.open(getattr(self, '_release_url', ''))

    # ------------------------------------------------------------------ #
    # Acoes demoradas em segundo plano
    # ------------------------------------------------------------------ #

    def _run_background(self, descricao, func, on_done):
        self._busy = True
        self._refresh_buttons()
        self.var_status.set(descricao)
        self.progress.set(0)
        self.progress.grid()

        def progress(i, total):
            self._tasks.put(('progress', i / total))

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
                    self.progress.set(item[1])
                elif item[0] == 'update':
                    self._mostrar_atualizacao(item[1])
                else:
                    _, on_done, result, error = item
                    self._busy = False
                    self.progress.set(0 if error else 1)
                    self.root.after(1500, self._esconder_progresso)
                    on_done(result, error)
                    self._refresh_buttons()
        except queue.Empty:
            pass
        self.root.after(50, self._poll_tasks)

    def _esconder_progresso(self):
        if not self._busy:
            self.progress.grid_remove()

    def _aplicar(self, imagem, modo, descricao):
        diretorio = self.diretorio_brawlhalla

        def tarefa(progress):
            return reapply.apply_and_record(imagem, diretorio, modo, self.state, progress=progress)

        def fim(total, error):
            if error:
                self.var_status.set('Falha ao aplicar.')
                messagebox.showerror('Erro', f'Falha ao substituir imagens:\n{error}')
                return
            paths.save_json(bg.STATE_FILE, self.state)
            self.var_status.set(f'Pronto: imagem aplicada em {total} mapas.')
            self._atualizar_aviso_reaplicar()

        self._run_background(descricao, tarefa, fim)

    def comando_substituir_imagens(self):
        if self.diretorio_brawlhalla and self.imagem_selecionada:
            self._aplicar(self.imagem_selecionada, self.fit, 'Aplicando a imagem nos mapas...')

    def comando_reaplicar(self):
        rec = self._registro_aplicado()
        if not rec or not Path(rec.get('image', '')).is_file():
            messagebox.showwarning('Reaplicar', 'Não achei a última imagem aplicada. Selecione a imagem de novo.')
            return
        self._aplicar(rec['image'], rec.get('fit', bg.FIT_FILL), 'Reaplicando a sua imagem...')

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
            self._atualizar_aviso_reaplicar()
            if faltando:
                messagebox.showwarning(
                    'Alguns ficaram de fora',
                    f'{len(faltando)} backgrounds não tinham cópia original e ficaram como estão:\n'
                    + ', '.join(faltando[:10]) + ('...' if len(faltando) > 10 else '')
                    + '\n\nPara recuperá-los, use "Verificar integridade dos arquivos" na Steam.')

        self._run_background('Restaurando os originais...', tarefa, fim)

    # ------------------------------------------------------------------ #
    # Reaplicar automatico pela Steam
    # ------------------------------------------------------------------ #

    def mostrar_reaplicar_auto(self):
        janela = ctk.CTkToplevel(self.root)
        janela.title('Reaplicar ao abrir o jogo')
        janela.geometry('640x400')
        janela.transient(self.root)
        janela.after(50, janela.grab_set)
        janela.grid_columnconfigure(0, weight=1)

        texto = (
            'Quando o jogo atualiza, os backgrounds podem voltar ao original. Para o app '
            'reaplicar a sua imagem sozinho sempre que o Brawlhalla abrir:\n\n'
            '1. Na Steam, clique com o botão direito no Brawlhalla e abra Propriedades.\n'
            '2. Em Geral, cole o texto abaixo em "Opções de inicialização".\n\n'
            'Se nada mudou, o jogo abre na hora. O que acontecer fica registrado em '
            f'{paths.user_data_dir() / reapply.LOG_FILE}.')
        ctk.CTkLabel(janela, text=texto, justify='left', anchor='w', wraplength=600).grid(
            row=0, column=0, sticky='ew', padx=20, pady=(18, 8))

        comandos = [reapply.launch_option()]
        override = reapply.flatpak_override_command(self.diretorio_brawlhalla or '')
        caixa = ctk.CTkTextbox(janela, height=70, wrap='word')
        caixa.insert('1.0', comandos[0])
        caixa.configure(state='disabled')
        caixa.grid(row=1, column=0, sticky='ew', padx=20)

        linha = 2
        if override:
            ctk.CTkLabel(
                janela, justify='left', anchor='w', wraplength=600,
                text='Sua Steam é Flatpak: rode este comando uma vez no terminal ANTES de colar a '
                     'opção de inicialização. Sem ele a Steam não enxerga o app e o jogo não abre. '
                     'Use o executável gerado pelo build, porque o Python de dentro da Steam não '
                     'tem o Pillow.').grid(
                row=linha, column=0, sticky='ew', padx=20, pady=(12, 4))
            caixa2 = ctk.CTkTextbox(janela, height=60, wrap='word')
            caixa2.insert('1.0', override)
            caixa2.configure(state='disabled')
            caixa2.grid(row=linha + 1, column=0, sticky='ew', padx=20)
            comandos.append(override)
            linha += 2

        def copiar(valor):
            self.root.clipboard_clear()
            self.root.clipboard_append(valor)
            self.var_status.set('Copiado para a área de transferência.')

        botoes = ctk.CTkFrame(janela, fg_color='transparent')
        botoes.grid(row=linha, column=0, sticky='e', padx=20, pady=16)
        self._button(botoes, 'Copiar opção de inicialização', lambda: copiar(comandos[0]),
                     primary=True).pack(side='left')
        if override:
            self._button(botoes, 'Copiar comando do Flatpak',
                         lambda: copiar(override)).pack(side='left', padx=(8, 0))
        self._button(botoes, 'Fechar', janela.destroy, width=90).pack(side='left', padx=(8, 0))

    def run(self):
        self.root.mainloop()
