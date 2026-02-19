import sys
import os
import requests
import yt_dlp
from PyQt6.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QWidget, 
                             QLineEdit, QPushButton, QLabel, QProgressBar, 
                             QMessageBox, QHBoxLayout, QFrame, QFileDialog, QButtonGroup)
from PyQt6.QtCore import QThread, pyqtSignal, Qt 
from PyQt6.QtGui import QPixmap, QImage, QIcon

class WorkerThumbnail(QThread):
    """
    Worker assíncrono para buscar e processar a thumbnail do vídeo do YouTube.
    Executado em uma thread separada para não bloquear o loop de eventos da interface gráfica (Main Thread).
    """
    imagem_pronta = pyqtSignal(QPixmap)

    def __init__(self, url):
        super().__init__()
        self.url = url

    def run(self):
        try:
            # Extração do ID do vídeo a partir da URL fornecida
            if "v=" in self.url:
                video_id = self.url.split("v=")[1].split("&")[0]
            elif "youtu.be/" in self.url:
                video_id = self.url.split("youtu.be/")[1].split("?")[0]
            else:
                return

            # Requisição HTTP para a API pública de thumbnails do YouTube
            thumb_url = f"https://img.youtube.com/vi/{video_id}/mqdefault.jpg"
            dados = requests.get(thumb_url).content
            
            # Conversão dos bytes em QPixmap para renderização no PyQt
            imagem = QImage()
            imagem.loadFromData(dados)
            pixmap = QPixmap.fromImage(imagem)
            self.imagem_pronta.emit(pixmap)
        except Exception:
            # Falhas na obtenção da thumbnail são ignoradas silenciosamente para não interromper a UX
            pass


class WorkerDownload(QThread):
    """
    Worker assíncrono responsável por gerenciar o motor de download (yt-dlp) 
    e o processamento de mídia (FFmpeg).
    """
    progresso = pyqtSignal(float) 
    mensagem_final = pyqtSignal(str) 
    erro = pyqtSignal(str)

    def __init__(self, url, destino, formato):
        super().__init__()
        self.url = url
        self.destino = destino
        self.formato = formato

    def run(self):
        # Resolução dinâmica de caminhos para compatibilidade com executáveis compilados via PyInstaller
        if getattr(sys, 'frozen', False):
            caminho_atual = os.path.dirname(sys.executable)
        else:
            caminho_atual = os.path.dirname(os.path.abspath(__file__))
            
        caminho_ffmpeg = os.path.join(caminho_atual, 'ffmpeg.exe')

        # Validação de dependências externas
        if not os.path.exists(caminho_ffmpeg):
            self.erro.emit("Erro Crítico: Binário 'ffmpeg.exe' não localizado no diretório de execução.")
            return
        
        # Configuração base do yt-dlp com headers anti-bloqueio (HTTP 403)
        opcoes = {
            'ffmpeg_location': caminho_ffmpeg,
            'outtmpl': f'{self.destino}/%(title)s.%(ext)s',
            'restrictfilenames': True, 
            'noplaylist': True,
            'progress_hooks': [self.hook_progresso],
            'http_headers': {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
            }
        }

        # Parametrização condicional baseada na seleção do usuário (Vídeo vs Áudio)
        if self.formato == "video":
            opcoes['format'] = 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best'
            opcoes['merge_output_format'] = 'mp4'
        elif self.formato == "audio":
            opcoes['format'] = 'bestaudio/best'
            opcoes['postprocessors'] = [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }]

        try:
            # Instanciação do yt-dlp e execução do processo de download
            with yt_dlp.YoutubeDL(opcoes) as ydl:
                ydl.download([self.url])
            
            tipo = "Vídeo" if self.formato == "video" else "Áudio (MP3)"
            self.mensagem_final.emit(f"Processo finalizado com sucesso. {tipo} salvo no diretório alvo.")
        except Exception as e:
            # Sanitização do output de erro terminal para exibição na interface gráfica
            erro_limpo = str(e).replace('[0;31mERROR:[0m', '').strip()
            self.erro.emit(f"Exceção capturada: {erro_limpo}")

    def hook_progresso(self, d):
        """Callback acionado pelo yt-dlp para atualização da barra de progresso."""
        if d['status'] == 'downloading':
            p = d.get('_percent_str', '0%').replace('%','')
            try:
                self.progresso.emit(float(p))
            except ValueError:
                pass


class BaixadorMatt(QMainWindow):
    """
    Classe principal de UI (User Interface) instanciando os widgets e gerenciando os layouts.
    """
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Youtube Downloader ⚡")
        self.setFixedSize(500, 600) 
        
        # Configuração do ícone da aplicação
        caminho_icone = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'icone.ico')
        if os.path.exists(caminho_icone):
            self.setWindowIcon(QIcon(caminho_icone))
        
        self._configurar_estilo()
        self._construir_ui()

    def _configurar_estilo(self):
        """Define as propriedades CSS para os componentes da interface."""
        self.setStyleSheet("""
            QMainWindow { background-color: #121212; }
            QLabel { color: white; font-family: 'Segoe UI', sans-serif; font-size: 14px; }
            QLineEdit { 
                background-color: #1e1e1e; color: #ff0000; border: 2px solid #333; 
                border-radius: 10px; padding: 10px; font-size: 14px;
            }
            QLineEdit:focus { border: 2px solid #ff0000; }
            QProgressBar {
                border: none; border-radius: 5px; background-color: #333; 
                height: 10px; text-align: center;
            }
            QProgressBar::chunk { 
                background-color: qlineargradient(spread:pad, x1:0, y1:0, x2:1, y2:0, stop:0 #cc0000, stop:1 #ff4444);
                border-radius: 5px; 
            }
            QPushButton#BtnAcao {
                background-color: #ff0000; color: white; font-weight: bold; 
                border-radius: 10px; padding: 12px; font-size: 14px;
            }
            QPushButton#BtnAcao:hover { background-color: #cc0000; border: 2px solid white; }
            QPushButton#BtnAcao:pressed { background-color: #990000; margin-top: 2px; }
            QPushButton#BtnAcao:disabled { background-color: #444; color: #888; border: none; }
            
            QPushButton#BtnFormato {
                background-color: #1e1e1e; color: white; border: 2px solid #333;
                border-radius: 10px; padding: 15px; font-size: 14px; font-weight: bold;
            }
            QPushButton#BtnFormato:hover { background-color: #2a2a2a; }
            QPushButton#BtnFormato:checked {
                border: 2px solid #ff0000; background-color: #1e1e1e; color: #ff0000;
            }
            QFrame#CapaContainer {
                background-color: #1e1e1e; border: 2px dashed #444; border-radius: 15px;
            }
        """)

    def _construir_ui(self):
        """Constrói e posiciona os widgets no layout central."""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        layout.setSpacing(15)
        layout.setContentsMargins(30, 30, 30, 30)

        # Cabeçalho
        lbl_titulo = QLabel("YOUTUBE DOWNLOADER")
        lbl_titulo.setStyleSheet("font-size: 24px; font-weight: bold; color: #ff0000; letter-spacing: 2px;")
        lbl_titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(lbl_titulo)

        # Entrada de URL
        self.input_url = QLineEdit()
        self.input_url.setPlaceholderText("🔗 Insira a URL do vídeo aqui...")
        self.input_url.textChanged.connect(self.solicitar_preview)
        layout.addWidget(self.input_url)

        # Seletor de Formato (Vídeo vs Áudio)
        layout_formato = QHBoxLayout()
        layout_formato.setSpacing(15)
        
        self.btn_video = QPushButton("🎬 VÍDEO (MP4)")
        self.btn_video.setObjectName("BtnFormato")
        self.btn_video.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_video.setCheckable(True)
        self.btn_video.setChecked(True) 
        
        self.btn_audio = QPushButton("🎵 ÁUDIO (MP3)")
        self.btn_audio.setObjectName("BtnFormato")
        self.btn_audio.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_audio.setCheckable(True)
        
        self.grupo_formato = QButtonGroup(self)
        self.grupo_formato.addButton(self.btn_video)
        self.grupo_formato.addButton(self.btn_audio)
        
        layout_formato.addWidget(self.btn_video)
        layout_formato.addWidget(self.btn_audio)
        layout.addLayout(layout_formato)

        # Container de Thumbnail
        self.frame_capa = QFrame()
        self.frame_capa.setObjectName("CapaContainer")
        self.frame_capa.setFixedSize(440, 247)
        layout_capa = QVBoxLayout(self.frame_capa)
        
        self.lbl_capa = QLabel("Aguardando input...")
        self.lbl_capa.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_capa.setStyleSheet("color: #666; font-style: italic;")
        
        layout_capa.addWidget(self.lbl_capa)
        layout.addWidget(self.frame_capa, alignment=Qt.AlignmentFlag.AlignCenter)

        # Feedback de Progresso e Ação
        self.progress = QProgressBar()
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)

        self.btn_baixar = QPushButton("INICIAR DOWNLOAD")
        self.btn_baixar.setObjectName("BtnAcao")
        self.btn_baixar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_baixar.clicked.connect(self.iniciar_processo)
        layout.addWidget(self.btn_baixar)

    def solicitar_preview(self):
        """Slot para inicializar a busca da thumbnail via WorkerThumbnail."""
        url = self.input_url.text().strip()
        if len(url) > 15:
            self.lbl_capa.setText("Processando metadados... 🔎")
            self.worker_thumb = WorkerThumbnail(url)
            self.worker_thumb.imagem_pronta.connect(self.renderizar_capa)
            self.worker_thumb.start()

    def renderizar_capa(self, pixmap):
        """Slot para aplicar a imagem carregada no widget de label."""
        pixmap_redim = pixmap.scaled(420, 236, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.lbl_capa.setPixmap(pixmap_redim)
        self.lbl_capa.setText("")

    def iniciar_processo(self):
        """Valida entradas e inicia o WorkerDownload no diretório selecionado."""
        url = self.input_url.text().strip()
        if not url:
            QMessageBox.warning(self, "Aviso de Validação", "É necessário fornecer uma URL válida.")
            return

        pasta_destino = QFileDialog.getExistingDirectory(self, "Selecione o diretório de destino 📁")
        if not pasta_destino:
            return

        formato_escolhido = "video" if self.btn_video.isChecked() else "audio"

        self.btn_baixar.setEnabled(False)
        self.btn_baixar.setText("EXECUTANDO...")
        self.progress.setValue(0)

        # Instanciação da Thread de download
        self.thread = WorkerDownload(url, pasta_destino, formato_escolhido)
        self.thread.progresso.connect(self.atualizar_progresso)
        self.thread.mensagem_final.connect(self.notificar_sucesso)
        self.thread.erro.connect(self.notificar_erro)
        self.thread.start()

    def atualizar_progresso(self, val):
        self.progress.setValue(int(val))

    def notificar_sucesso(self, msg):
        QMessageBox.information(self, "Operação Concluída", msg)
        self.redefinir_estado()

    def notificar_erro(self, msg):
        QMessageBox.critical(self, "Erro de Execução", msg)
        self.redefinir_estado()

    def redefinir_estado(self):
        """Restaura o estado inicial da UI após a finalização de um processo."""
        self.btn_baixar.setEnabled(True)
        self.btn_baixar.setText("INICIAR DOWNLOAD")
        self.progress.setValue(0)
        self.input_url.clear()
        self.lbl_capa.clear()
        self.lbl_capa.setText("Aguardando input...")

if __name__ == "__main__":
    # Suporte para monitores com escala de DPI alta (High DPI displays)
    if hasattr(Qt, 'AA_EnableHighDpiScaling'):
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    if hasattr(Qt, 'AA_UseHighDpiPixmaps'):
        QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    janela = BaixadorMatt()
    janela.show()
    sys.exit(app.exec())