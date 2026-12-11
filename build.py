"""Gera o executavel com o PyInstaller, levando os backgrounds originais junto.

Uso: pip install pyinstaller && python build.py
"""
import os

import PyInstaller.__main__

PyInstaller.__main__.run([
    'main.py',
    '--name', 'BackgroundChanger',
    '--onefile',
    '--windowed',
    '--noconfirm',
    '--add-data', f'original_backgrounds{os.pathsep}original_backgrounds',
    # Temas e fontes do CustomTkinter sao arquivos de dados do pacote
    '--collect-data', 'customtkinter',
])
