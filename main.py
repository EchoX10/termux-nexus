
#!/usr/bin/env python3
"""Termux Nexus — personalizador leve para Termux."""

from __future__ import annotations

import datetime
import json
import os
import platform
import shutil
import socket
import subprocess
from pathlib import Path

# Modulos extras: funcionam no repositorio e na instalacao.
import sys
MODULES_HOME = Path(os.environ.get("PREFIX", "/data/data/com.termux/files/usr")) / "lib" / "termux-nexus"
if MODULES_HOME.is_dir():
    sys.path.insert(0, str(MODULES_HOME))

from modules.radar import run as radar_menu
from modules.lab import run as lab_menu
from modules.command_center import run as command_center_menu
from modules.terminal_mode import run as terminal_mode_menu
from modules.ascii_banner import render_ascii
from modules.image_banner import print_image_banner
from modules.nano_theme import apply_theme as apply_nano_theme, remove_theme as remove_nano_theme, theme_status as nano_theme_status
from modules.logs import run as logs_menu, log_event
from modules.editor import run as editor_menu
from modules.themes import run as themes_menu
from modules.discord_studio import run as discord_studio_menu
from modules.choice_world import run as choice_world_menu
from modules.plugin_hub import run as plugin_hub_menu

HOME = Path.home()
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config")) / "termux-nexus"
CONFIG_FILE = CONFIG_DIR / "config.json"

DEFAULTS = {
    "theme": "cyan",
    "banner": "COOLKID",
    "banner_ascii": False,
    "banner_image": "",
    "show_clock": True
}

COLORS = {
    "cyan": "\033[96m",
    "green": "\033[92m",
    "blue": "\033[94m",
    "magenta": "\033[95m",
    "white": "\033[97m",
    "cyber": "\033[96m",
    "matrix": "\033[92m",
    "minimal": "\033[97m",
    "bl5ck": "\033[95m"
}

RESET = "\033[0m"


def load_config():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)

    try:
        saved = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        return {**DEFAULTS, **saved}
    except (OSError, json.JSONDecodeError):
        return DEFAULTS.copy()


def save_config(cfg):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)

    CONFIG_FILE.write_text(
        json.dumps(cfg, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8"
    )


def paint(cfg):
    return COLORS.get(cfg.get("theme"), COLORS["cyan"])


def live_input(prompt_text, cfg):
    """Entrada com relógio dinâmico usando Prompt Toolkit."""

    if not cfg.get("show_clock", True):
        try:
            return input(prompt_text).strip()
        except EOFError:
            return "0"

    try:
        from prompt_toolkit import prompt
        from prompt_toolkit.styles import Style

        theme_colors = {
            "cyan": "#00ffff",
            "green": "#00ff66",
            "blue": "#5599ff",
            "magenta": "#ff55ff",
            "white": "#ffffff",
            "cyber": "#00e5ff",
            "matrix": "#39ff14",
            "minimal": "#d6d6d6",
            "bl5ck": "#b56cff"
        }

        clock_color = theme_colors.get(
            cfg.get("theme"),
            "#00ffff"
        )

        style = Style.from_dict({
            "prompt": f"fg:{clock_color} bold",
            "bottom-toolbar": f"fg:{clock_color} bg:#151515"
        })

        def clock_toolbar():
            now = datetime.datetime.now().astimezone()
            clock = now.strftime("%d/%m/%Y  •  %H:%M:%S %Z")

            return [
                ("class:bottom-toolbar", f"  {clock}  ")
            ]

        return prompt(
            prompt_text,
            bottom_toolbar=clock_toolbar,
            refresh_interval=1,
            style=style
        ).strip()

    except ImportError:
        print("Prompt Toolkit não encontrado. Usando entrada normal.")
        try:
            return input(prompt_text).strip()
        except EOFError:
            return "0"


def banner(cfg):
    c = paint(cfg)
    image_path = cfg.get("banner_image", "").strip()

    if image_path:
        try:
            print_image_banner(image_path)
            print(c + "  TERMUX NEXUS  •  1.0.0" + RESET)
            print()
            return
        except (OSError, ValueError, RuntimeError) as error:
            print(c + f"  Banner por imagem indisponível: {error}" + RESET)
            print(c + "  TERMUX NEXUS  •  1.0.0" + RESET)
            print()
            return

    print(c + r"""
╔════════════════════════════════════════════════════════════╗
║                                                            ║
║  ████████╗███████╗██████╗ ███╗   ███╗██╗   ██╗██╗  ██╗    ║
║     ██╔══╝██╔════╝██╔══██╗████╗ ████║██║   ██║╚██╗██╔╝    ║
║     ██║   █████╗  ██████╔╝██╔████╔██║██║   ██║ ╚███╔╝     ║
║     ██║   ██╔══╝  ██╔══██╗██║╚██╔╝██║██║   ██║ ██╔██╗     ║
║     ██║   ███████╗██║  ██║██║ ╚═╝ ██║╚██████╔╝██╔╝ ██╗    ║
║     ╚═╝   ╚══════╝╚═╝  ╚═╝╚═╝     ╚═╝ ╚═════╝ ╚═╝  ╚═╝    ║
║                                                            ║
║                    TERMUX NEXUS  •  1.0.0                  ║
╚════════════════════════════════════════════════════════════╝
""" + RESET)

    label = cfg.get("banner", "NEXUS")[:24]
    if cfg.get("banner_ascii", False):
        art = render_ascii(label)
        for line in art.splitlines():
            print(c + "  " + line + RESET)
    else:
        print(c + f"  {label}" + RESET)
    print()


NEXUS_HUB_URL = "https://echox10.github.io/termux-nexus/"


def open_nexus_page(page, cfg):
    """Abre uma página do NEXUS HUB no navegador Android."""
    pages = {
        "inicio": "",
        "ajuda": "ajuda.html",
        "documentacao": "documentacao.html",
        "novidades": "novidades.html",
        "sobre": "sobre.html",
    }
    path = pages.get(page)
    if path is None:
        return
    url = NEXUS_HUB_URL + path
    opener = shutil.which("termux-open-url")
    if not opener:
        print("\\ntermux-open-url não encontrado. Instale o pacote termux-tools.")
        pause()
        return
    try:
        subprocess.run([opener, url], check=True)
        print(f"\\nAbrindo: {url}")
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"\\nNão foi possível abrir a página: {error}")
        pause()


def nexus_hub_menu(cfg):
    pages = [
        ("1", "Início", "inicio"),
        ("2", "Central de ajuda", "ajuda"),
        ("3", "Documentação", "documentacao"),
        ("4", "Novidades e atualizações", "novidades"),
        ("5", "Sobre o NEXUS", "sobre"),
    ]
    while True:
        os.system("clear")
        banner(cfg)
        print("NEXUS HUB • CENTRAL ONLINE\\n")
        for number, label, _ in pages:
            print(f"[{number}] {label}")
        print("[0] Voltar")
        choice = live_input("\\nNexus/online > ", cfg)
        if choice == "0":
            return
        selected = next((item for item in pages if item[0] == choice), None)
        if selected:
            log_event(f"Abriu NEXUS HUB: {selected[1]}")
            open_nexus_page(selected[2], cfg)


def pause():
    try:
        input("\nPressione Enter para voltar...")
    except EOFError:
        pass


def show_system(cfg):
    os.system("clear")
    banner(cfg)

    print("INFORMAÇÕES DO SISTEMA\n")
    print(f"Sistema: {platform.system()} {platform.release()}")
    print(f"Arquitetura: {platform.machine()}")
    print(f"Python: {platform.python_version()}")
    print(f"Host: {socket.gethostname()}")

    usage = shutil.disk_usage(HOME)
    print(f"Espaço livre: {usage.free // (1024**3)} GB")

    pause()


# ============================================================
# FFmpeg GLITCH VIDEO
# ============================================================

def ask_effect(cfg, description):
    answer = live_input(
        f"{description} [s/N]: ",
        cfg
    ).lower()

    return answer in ("s", "sim", "y", "yes")


def ensure_ffmpeg():
    """Verifica e instala automaticamente FFmpeg no Termux."""

    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return True

    os.system("clear")

    print("FFMPEG NÃO ENCONTRADO")
    print("\nO Termux Nexus precisa instalar o FFmpeg.")
    print("Iniciando instalação automática...\n")

    if not shutil.which("pkg"):
        print("Gerenciador de pacotes do Termux não encontrado.")
        return False

    try:
        subprocess.run(
            ["pkg", "update", "-y"],
            check=True
        )

        subprocess.run(
            ["pkg", "install", "ffmpeg", "-y"],
            check=True
        )

    except subprocess.CalledProcessError as error:
        print(f"\nFalha na instalação: {error}")
        print("Verifique sua conexão com a internet.")
        return False

    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        print("\nFFmpeg instalado com sucesso!")
        return True

    print("\nNão foi possível confirmar a instalação.")
    return False


def ffmpeg_glitch_video(cfg):
    os.system("clear")
    banner(cfg)

    print("FFMPEG GLITCH VIDEO")
    print("Modo manual • Intensidade extrema\n")
    
    if not ensure_ffmpeg():
        pause()
        return

    ffmpeg = shutil.which("ffmpeg")

    print("Digite o caminho completo do vídeo.")
    print("Exemplo: /sdcard/Movies/video.mp4\n")

    input_path = live_input("Caminho do vídeo > ", cfg)

    if not input_path:
        print("\nNenhum arquivo selecionado.")
        pause()
        return

    video = Path(input_path).expanduser()

    if not video.is_file():
        print("\nArquivo não encontrado!")
        pause()
        return

    # Verificar se existe uma faixa de vídeo.
    try:
        probe = subprocess.run(
            [
                "ffprobe",
                "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=codec_type",
                "-of", "csv=p=0",
                str(video)
            ],
            capture_output=True,
            text=True,
            check=True
        )

        if not probe.stdout.strip():
            print("\nO arquivo não contém uma faixa de vídeo válida.")
            pause()
            return

    except (subprocess.CalledProcessError, FileNotFoundError):
        print("\nNão foi possível analisar o vídeo.")
        print("Verifique se o FFprobe está disponível.")
        pause()
        return

    # Efeitos visuais.
    video_effects = [
        (
            "RGB Split",
            "Separação extrema das cores RGB",
            "rgbashift=rh=24:rv=0:bh=-24:bv=0"
        ),
        (
            "Digital Noise",
            "Ruído digital intenso",
            "noise=alls=80:allf=t+u"
        ),
        (
            "Color Corruption",
            "Saturação e contraste extremos",
            "eq=contrast=2.0:saturation=3.0:gamma=0.7"
        ),
        (
            "Hue Distortion",
            "Distorção extrema de tonalidade",
            "hue=h=90:s=2"
        ),
        (
            "Negative",
            "Inversão das cores",
            "negate"
        ),
        (
            "Pixelation",
            "Pixelização pesada",
            "scale=iw/4:ih/4:flags=neighbor,scale=iw*4:ih*4:flags=neighbor"
        )
    ]

    # Efeitos sonoros.
    audio_effects = [
        (
            "Bitcrusher",
            "Redução extrema da qualidade digital",
            "acrusher=bits=4:mix=1"
        ),
        (
            "Echo",
            "Eco exagerado",
            "aecho=0.8:0.9:1000|1800:0.8|0.5"
        ),
        (
            "Lowpass",
            "Corte extremo das frequências altas",
            "lowpass=f=1200"
        ),
        (
            "Highpass",
            "Corte extremo das frequências baixas",
            "highpass=f=500"
        ),
        (
            "Distorted Sound",
            "Distorção e saturação sonora",
            "asoftclip=type=hard:threshold=0.3"
        )
    ]

    selected_video = []
    selected_audio = []

    os.system("clear")
    banner(cfg)

    print("SELEÇÃO DE EFEITOS VISUAIS")
    print("Responda S para ativar ou N para ignorar.\n")

    for name, description, filter_value in video_effects:
        print(f"\n[{name}]")
        if ask_effect(cfg, description):
            selected_video.append(filter_value)

    os.system("clear")
    banner(cfg)

    print("SELEÇÃO DE EFEITOS SONOROS")
    print("Responda S para ativar ou N para ignorar.\n")

    for name, description, filter_value in audio_effects:
        print(f"\n[{name}]")
        if ask_effect(cfg, description):
            selected_audio.append(filter_value)

    if not selected_video and not selected_audio:
        print("\nNenhum efeito foi selecionado.")
        pause()
        return

    # Criar nome de saída sem sobrescrever arquivos.
    default_output = video.with_name(
        video.stem + "_GLITCH.mp4"
    )

    print("\nARQUIVO DE SAÍDA")
    print(f"Destino sugerido: {default_output}")

    output_input = live_input(
        "\nNovo caminho (Enter para usar o sugerido) > ",
        cfg
    )

    output = (
        Path(output_input).expanduser()
        if output_input
        else default_output
    )

    if output.resolve() == video.resolve():
        print("\nO arquivo de saída não pode ser o próprio original.")
        pause()
        return

    if output.exists():
        print("\nEsse arquivo já existe. Escolha outro nome.")
        pause()
        return

    if output.suffix.lower() != ".mp4":
        output = output.with_suffix(".mp4")

        if output.exists():
            print("\nO arquivo de saída já existe.")
            pause()
            return

    output.parent.mkdir(parents=True, exist_ok=True)

    # Montar comando FFmpeg.
    command = [
        ffmpeg,
        "-hide_banner",
        "-i", str(video),
        "-map", "0:v:0",
        "-map", "0:a?",
    ]

    if selected_video:
        command.extend([
            "-vf", ",".join(selected_video)
        ])

    if selected_audio:
        command.extend([
            "-af", ",".join(selected_audio)
        ])

    command.extend([
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "96k",
        "-movflags", "+faststart",
        "-n",
        str(output)
    ])

    os.system("clear")
    banner(cfg)

    print("PROCESSAMENTO GLITCH")
    print(f"\nVídeo original: {video}")
    print(f"Arquivo final: {output}")

    print("\nEfeitos visuais:")
    for effect in selected_video:
        print(f"  + {effect}")

    print("\nEfeitos sonoros:")
    for effect in selected_audio:
        print(f"  + {effect}")

    print("\nIniciando FFmpeg...\n")

    try:
        result = subprocess.run(command)

        if result.returncode == 0 and output.exists():
            print("\nVídeo glitch criado com sucesso!")
            print(f"\nArquivo: {output}")
            print(f"Tamanho: {output.stat().st_size // 1024} KB")
        else:
            print("\nO FFmpeg encontrou um erro.")
            print("O arquivo original foi preservado.")

            if output.exists():
                output.unlink()

    except KeyboardInterrupt:
        print("\nProcessamento interrompido.")

        if output.exists():
            output.unlink()

    except Exception as error:
        print(f"\nErro inesperado: {error}")

        if output.exists():
            output.unlink()

    pause()


# ============================================================
# FERRAMENTAS
# ============================================================

def tools_menu(cfg):
    while True:
        os.system("clear")
        banner(cfg)

        print(
            "FERRAMENTAS\n"
            "[1] Listar arquivos\n"
            "[2] Testar conexão\n"
            "[3] Verificar FFmpeg\n"
            "[4] Informações do sistema\n"
            "[5] FFmpeg Glitch Video\n"
            "[6] NEXUS RADAR\n"
            "[7] NEXUS LAB\n"
            "[8] NEXUS COMMAND CENTER\n"
            "[0] Voltar"
        )

        choice = live_input("\nNexus/tools > ", cfg)

        if choice == "1":
            subprocess.run(["ls", "-lah"])
            pause()

        elif choice == "2":
            os.system("clear")

            result = subprocess.run(
                ["ping", "-c", "1", "-W", "3", "1.1.1.1"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

            print(
                "Conexão respondeu."
                if result.returncode == 0
                else "Não foi possível confirmar a conexão."
            )

            pause()

        elif choice == "3":
            os.system("clear")

            found = shutil.which("ffmpeg")

            print(
                f"FFmpeg disponível em: {found}"
                if found
                else "FFmpeg não encontrado. Instale com: pkg install ffmpeg -y"
            )

            pause()

        elif choice == "4":
            show_system(cfg)

        elif choice == "5":
            ffmpeg_glitch_video(cfg)

        elif choice == "6":
            radar_menu(cfg)

        elif choice == "7":
            lab_menu(cfg)

        elif choice == "8":
            command_center_menu(cfg)

        elif choice == "0":
            return


# ============================================================
# CONFIGURAÇÕES
# ============================================================

def settings(cfg):
    while True:
        os.system("clear")
        banner(cfg)

        print("CONFIGURAÇÕES\n")
        banner_mode = "imagem" if cfg.get("banner_image") else ("ASCII grande" if cfg.get("banner_ascii", False) else "normal")
        print(f"[1] Cor: {cfg['theme']}")
        print(f"[2] Editar banner de texto: {cfg['banner']} ({banner_mode})")
        print("[3] Banner por imagem (ANSI True Color)")
        print(f"[4] Relógio: {'ligado' if cfg['show_clock'] else 'desligado'}")
        print("[5] Caixa de ferramentas")
        print("[6] Informações do sistema")
        print("[7] Restaurar padrões")
        print(f"[8] Tema do Nano: {'NEXUS CYBER ativo' if nano_theme_status() else 'desativado'}")
        print(f"[9] NEXUS Themes: {cfg.get('theme', 'cyan').upper()}")
        print("[0] Sair")

        choice = live_input("\nNexus/config > ", cfg)

        if choice == "1":
            print("\nOpções: " + ", ".join(COLORS))
            value = input("Escolha uma cor: ").strip().lower()
            if value in COLORS:
                cfg["theme"] = value
                save_config(cfg)

        elif choice == "2":
            print("\nEDITOR DE BANNER")
            print("[1] Texto normal")
            print("[2] Texto grande em ASCII")
            mode = input("Escolha o estilo > ").strip()

            if mode == "1":
                value = input("Digite o banner (máximo 24 caracteres): ").strip()[:24]
                if value:
                    cfg["banner"] = value
                    cfg["banner_ascii"] = False
                    cfg["banner_image"] = ""
                    save_config(cfg)

            elif mode == "2":
                value = input("Digite o texto para transformar em ASCII (máximo 8 caracteres): ").strip()
                if value:
                    value = value[:8].upper()
                    print("\nPRÉVIA DO BANNER:\n")
                    print(paint(cfg) + render_ascii(value) + RESET)
                    confirm = input("\nSalvar esse banner? [S/N] > ").strip().lower()
                    if confirm in ("s", "sim"):
                        cfg["banner"] = value
                        cfg["banner_ascii"] = True
                        cfg["banner_image"] = ""
                        save_config(cfg)
                        print("Banner ASCII salvo!")
                    else:
                        print("Alteração cancelada.")
                    pause()

        elif choice == "3":
            print("\nBANNER POR IMAGEM • ANSI TRUE COLOR")
            print("Formatos suportados: PNG, JPG, JPEG, WEBP, BMP e GIF (primeiro quadro).")
            print("\nPreparando o seletor de imagens do Android...")

            try:
                from modules.image_banner import pick_image, render_image
                image_path = pick_image(CONFIG_DIR / "banner-selected.img")
                if image_path is None:
                    print("\nNenhuma imagem foi selecionada.")
                    pause()
                else:
                    preview = render_image(image_path)
                    print("\nPRÉVIA (ajustada à largura atual):\n")
                    for line in preview:
                        print(line)
                    confirm = input("\nUsar essa imagem como banner? [S/N] > ").strip().lower()
                    if confirm in ("s", "sim"):
                        cfg["banner_image"] = str(image_path.resolve())
                        cfg["banner_ascii"] = False
                        save_config(cfg)
                        print("Banner por imagem salvo!")
                    else:
                        print("Alteração cancelada.")
                    pause()
            except (OSError, ValueError, RuntimeError) as error:
                print(f"\nNão foi possível selecionar/converter a imagem: {error}")
                pause()

        elif choice == "4":
            cfg["show_clock"] = not cfg["show_clock"]
            save_config(cfg)

        elif choice == "5":
            tools_menu(cfg)

        elif choice == "6":
            show_system(cfg)

        elif choice == "7":
            cfg = DEFAULTS.copy()
            save_config(cfg)

        elif choice == "8":
            while True:
                os.system("clear")
                banner(cfg)
                print("NEXUS CYBER • NANO EDITOR\n")
                print("[1] Ativar tema NEXUS CYBER")
                print("[2] Remover tema do Nano")
                print("[3] Ver estado atual")
                print("[0] Voltar")
                nano_choice = live_input("\nNexus/nano > ", cfg)

                if nano_choice == "1":
                    try:
                        message = apply_nano_theme()
                        print(f"\n{message}")
                    except OSError as error:
                        print(f"\nNão foi possível configurar o Nano: {error}")
                    pause()
                elif nano_choice == "2":
                    try:
                        print(f"\n{remove_nano_theme()}")
                    except OSError as error:
                        print(f"\nNão foi possível remover o tema: {error}")
                    pause()
                elif nano_choice == "3":
                    print("\nTema NEXUS CYBER: " + ("ATIVO" if nano_theme_status() else "DESATIVADO"))
                    print("Arquivo do tema: ~/.config/nano/nexus.nanorc")
                    print("Integração: ~/.nanorc")
                    pause()
                elif nano_choice == "0":
                    break

        elif choice == "9":
            themes_menu(cfg, save_config)

        elif choice == "0":
            return

# ============================================================
# ATUALIZADOR
# ============================================================


def update_nexus(cfg):
    os.system("clear")
    banner(cfg)

    repo = Path.home() / "termux-nexus"
    prefix = Path(
        os.environ.get(
            "PREFIX",
            "/data/data/com.termux/files/usr"
        )
    )
    installed_file = prefix / "bin" / "termux-nexus"
    source_file = repo / "main.py"
    stash_ref = None

    print("ATUALIZADOR DO TERMUX NEXUS\n")

    if not (repo / ".git").exists():
        print("Repositório não encontrado!")
        print(f"Esperado em: {repo}")
        pause()
        return

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(repo), *args],
            check=True,
            text=True,
            capture_output=True
        ).stdout.strip()

    def restore_local_changes():
        nonlocal stash_ref
        if not stash_ref:
            return True
        result = subprocess.run(
            ["git", "-C", str(repo), "stash", "apply", stash_ref],
            text=True,
            capture_output=True
        )
        if result.returncode != 0:
            print("\nATENÇÃO: algumas alterações locais não puderam ser reaplicadas automaticamente.")
            print("Elas continuam protegidas no Git stash. Não execute git stash drop.")
            print("Backup: " + stash_ref)
            if result.stderr:
                print(result.stderr.strip())
            return False
        subprocess.run(
            ["git", "-C", str(repo), "stash", "drop", "stash@{0}"],
            text=True,
            capture_output=True
        )
        stash_ref = None
        return True

    try:
        branch = git("branch", "--show-current")
        supported_branches = ("main", "feature/discord-studio-upgrade")
        if branch not in supported_branches:
            print(f"Branch atual: {branch or '(desanexada)'}")
            print("Branches aceitas: main e feature/discord-studio-upgrade.")
            print("Entre em uma dessas branches antes de atualizar.")
            pause()
            return

        print("CANAL DE ATUALIZAÇÃO")
        print("[1] Estável • main")
        print("[2] Testes • feature/discord-studio-upgrade")
        print(f"\nBranch atual: {branch}")
        selected = live_input("Escolha o canal [1/2] > ", cfg).strip()
        target_branch = {
            "1": "main",
            "2": "feature/discord-studio-upgrade"
        }.get(selected)
        if target_branch is None:
            print("\nOpção inválida. Atualização cancelada.")
            pause()
            return
        if target_branch != branch:
            print(f"\nPara atualizar pelo canal escolhido, primeiro troque para:")
            print(f"git -C {repo} switch {target_branch}")
            print("Nenhum arquivo foi alterado.")
            pause()
            return

        # Preservar alterações rastreadas e arquivos novos antes de atualizar.
        changes = git("status", "--porcelain")
        if changes:
            print("Alterações locais encontradas.")
            print("Criando backup temporário para atualizar sem apagar seus arquivos...")
            saved = subprocess.run(
                ["git", "-C", str(repo), "stash", "push", "--include-untracked",
                 "-m", "NEXUS updater auto-backup"],
                text=True,
                capture_output=True
            )
            if saved.returncode != 0:
                raise subprocess.CalledProcessError(
                    saved.returncode, saved.args, saved.stdout, saved.stderr
                )
            remaining = git("status", "--porcelain")
            if remaining:
                print("\nNão foi possível deixar o repositório limpo com segurança.")
                print("Nenhuma atualização foi aplicada. Suas alterações continuam no local.")
                pause()
                return
            stash_ref = git("rev-parse", "refs/stash")

        print("Verificando atualizações no GitHub...\n")
        git("fetch", "--prune", "origin")

        local = git("rev-parse", "HEAD")
        remote = git("rev-parse", f"origin/{target_branch}")
        relation = git(
            "rev-list", "--left-right", "--count", f"HEAD...origin/{target_branch}"
        )
        ahead, behind = map(int, relation.split())

        if ahead > 0:
            print("A versão local possui commits que não estão no GitHub.")
            print("Não é seguro atualizar automaticamente.")
            restore_local_changes()
            pause()
            return

        update_available = local != remote
        installed_ok = (
            installed_file.is_file()
            and source_file.is_file()
            and installed_file.read_bytes() == source_file.read_bytes()
        )

        if not update_available and installed_ok:
            print("O Termux Nexus já está atualizado!")
            print("Repositório e programa instalado estão sincronizados.")
            restore_local_changes()
            pause()
            return

        if update_available:
            print("Uma nova atualização foi encontrada!")
            print(f"Commits novos: {behind}")
            answer = live_input(
                "\nDeseja atualizar? [S/N] > ",
                cfg
            ).lower()
            if answer not in ("s", "sim"):
                print("\nAtualização cancelada.")
                restore_local_changes()
                pause()
                return
            print("\nBaixando atualização...\n")
            git("pull", "--ff-only", "origin", target_branch)
            local = git("rev-parse", "HEAD")
            remote = git("rev-parse", f"origin/{target_branch}")
            if local != remote:
                raise RuntimeError("O repositório não chegou à versão esperada.")
        else:
            print("O repositório já está atualizado.")
            print("O programa instalado está desatualizado.")
            print("Iniciando sincronização dos arquivos...\n")

        # Reaplicar os arquivos pessoais. Em caso de conflito, manter o backup
        # no stash e não instalar uma árvore de trabalho parcialmente mesclada.
        if not restore_local_changes():
            pause()
            return

        print("\nInstalando arquivos...\n")
        subprocess.run(
            ["bash", str(repo / "install.sh")],
            check=True
        )

        if not installed_file.is_file():
            raise RuntimeError(f"O arquivo instalado não foi encontrado: {installed_file}")
        if installed_file.read_bytes() != source_file.read_bytes():
            raise RuntimeError("O arquivo instalado não corresponde ao main.py. Verifique o install.sh.")

        print("\nAtualização concluída e verificada!")
        print(f"Commit: {local[:12]}")
        print("Repositório e programa instalado estão sincronizados.")
        print("\nFeche e abra novamente o Nexus para carregar tudo.")

    except subprocess.CalledProcessError as error:
        print("\nERRO durante a atualização.")
        print(f"Comando: {error.cmd}")
        print(f"Detalhes: {error.stderr or error.stdout or error}")
        restore_local_changes()

    except FileNotFoundError:
        print("\nGit ou algum arquivo necessário não foi encontrado.")
        print("Verifique a instalação do Git e do Termux Nexus.")
        restore_local_changes()

    except (OSError, RuntimeError) as error:
        print(f"\nErro ao verificar os arquivos: {error}")
        restore_local_changes()

    pause()


# ============================================================
# MENU PRINCIPAL
# ============================================================

def main():
    cfg = load_config()

    # Iniciar em segundo plano somente os bots marcados no Discord Studio.
    try:
        from modules.discord_runtime import start_autobots, notify_startup
        startup_results = start_autobots()
        if startup_results:
            notify_startup(startup_results)
            for bot_name, ok, message in startup_results:
                log_event("Discord Auto Startup: " + bot_name + " — " + message)
    except Exception as error:
        log_event("Discord Auto Startup falhou: " + str(error))

    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "config":
        settings(cfg)
        return

    while True:
        os.system("clear")
        banner(cfg)

        print("CENTRAL DE CONTROLE\n")
        print("[1] Personalização")
        print("[2] Caixa de ferramentas")
        print("[3] Informações do sistema")
        print("[4] Atualizar Termux Nexus")
        print("[5] Digitar comandos no Termux")
        print("[6] NEXUS Logs")
        print("[7] NEXUS Editor")
        print("[8] NEXUS Discord Bot Studio")
        print("[9] NEXUS HUB • Central online")
        print("[10] NEXUS WORLD OF CHOICES • Aventura")
        print("[11] NEXUS PLUGIN HUB • Extensões")
        print("[0] Sair")

        choice = live_input("\nNexus > ", cfg)

        if choice == "1":
            log_event("Abriu Personalização")
            settings(cfg)
            cfg = load_config()

        elif choice == "2":
            log_event("Abriu Caixa de ferramentas")
            tools_menu(cfg)

        elif choice == "3":
            show_system(cfg)

        elif choice == "4":
            log_event("Iniciou verificação de atualização")
            update_nexus(cfg)

        elif choice == "5":
            log_event("Entrou no NEXUS Terminal")
            terminal_mode_menu(cfg)

        elif choice == "6":
            logs_menu(cfg)

        elif choice == "7":
            log_event("Abriu NEXUS Editor")
            editor_menu(cfg)

        elif choice == "8":
            log_event("Abriu NEXUS Discord Bot Studio")
            discord_studio_menu(cfg)

        elif choice == "9":
            nexus_hub_menu(cfg)

        elif choice == "10":
            log_event("Abriu NEXUS World of Choices")
            choice_world_menu(cfg)

        elif choice == "11":
            log_event("Abriu NEXUS Plugin Hub")
            plugin_hub_menu(cfg)

        elif choice == "0":
            break


if __name__ == "__main__":
    main()
