"""Abre o Professor de Exatas numa janela nativa do Windows: sem navegador, sem abas,
sem extensões e sem modo escuro forçado — só o app, com as cores do nosso layout.

Uso (o atalho da Área de Trabalho faz isso escondido): pythonw janela.py
"""

import ctypes
import subprocess
import sys
import urllib.request
from pathlib import Path

import webview

PORTA = 8510
PASTA = Path(__file__).resolve().parent
DADOS = PASTA / "dados"
ENDERECO = f"http://localhost:{PORTA}"
ICONE = PASTA / "assets" / "icone.ico"
CARREGANDO = PASTA / "assets" / "carregando.html"
FUNDO = "#0e1117"  # mesma cor do app, para não piscar branco ao abrir


def servidor_respondendo() -> bool:
    try:
        with urllib.request.urlopen(f"{ENDERECO}/_stcore/health", timeout=2) as resposta:
            return resposta.status == 200
    except OSError:
        return False


def iniciar_servidor() -> subprocess.Popen:
    """Sobe o Streamlit escondido, aceitando conexões só deste computador."""
    DADOS.mkdir(exist_ok=True)
    # O processo filho herda uma cópia do arquivo; a nossa pode ser fechada logo após o Popen
    with open(DADOS / "servidor.log", "w", encoding="utf-8") as log:
        return subprocess.Popen(
            [
                sys.executable, "-m", "streamlit", "run", "app.py",
                "--server.port", str(PORTA),
                "--server.address", "localhost",
                "--server.headless", "true",  # nunca abre aba no navegador
                "--browser.gatherUsageStats", "false",
            ],
            cwd=PASTA,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )  # fmt: skip


def aplicar_icone(janela: webview.Window) -> None:
    """Coloca o ícone do π na janela e na barra de tarefas (em vez do ícone do Python)."""
    try:
        user32 = ctypes.windll.user32
        user32.LoadImageW.restype = ctypes.c_void_p
        user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
        hwnd = ctypes.c_void_p(janela.native.Handle.ToInt64())  # type: ignore[attr-defined]
        for tipo, tamanho in ((1, 32), (0, 16)):  # ICON_BIG, ICON_SMALL
            icone = user32.LoadImageW(None, str(ICONE), 1, tamanho, tamanho, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
            user32.SendMessageW(hwnd, 0x80, tipo, icone)  # WM_SETICON
    except Exception:
        pass  # sem ícone personalizado, a janela funciona igual


def main() -> None:
    # Identidade própria na barra de tarefas (não agrupa com o Python)
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ProfessorDeExatas")

    servidor = None if servidor_respondendo() else iniciar_servidor()

    janela = webview.create_window(
        "Professor de Exatas",
        html=CARREGANDO.read_text(encoding="utf-8"),  # espera o servidor e redireciona sozinha
        maximized=True,
        min_size=(1100, 700),
        background_color=FUNDO,
        text_select=True,
    )
    assert janela is not None  # create_window só devolve None se a janela não puder ser criada
    janela.events.shown += lambda: aplicar_icone(janela)

    try:
        webview.start(
            gui="edgechromium",
            private_mode=False,  # guarda o histórico da calculadora
            storage_path=str(DADOS / "janela_app"),
        )
    finally:
        # Janela fechada: encerra o servidor que abrimos
        if servidor and servidor.poll() is None:
            servidor.terminate()
            try:
                servidor.wait(timeout=5)
            except subprocess.TimeoutExpired:
                servidor.kill()


if __name__ == "__main__":
    main()
