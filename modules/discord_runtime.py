"""Gerenciador de processos dos bots do NEXUS Discord Studio."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path.home() / "NexusDiscordBots"
RUNTIME = ROOT / ".runtime"


def _read_token(folder: Path) -> str:
    env_file = folder / ".env"
    try:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("DISCORD_BOT_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def _pid_file(folder: Path) -> Path:
    return RUNTIME / (folder.name + ".pid")


def _log_file(folder: Path) -> Path:
    return folder / "runtime.log"


def _pid_alive(pid: int, folder: Path) -> bool:
    try:
        os.kill(pid, 0)
        process_cwd = (Path("/proc") / str(pid) / "cwd").resolve()
        return process_cwd == folder.resolve()
    except (OSError, ProcessLookupError, ValueError):
        return False

def bot_status(folder: Path) -> str:
    try:
        pid = int(_pid_file(folder).read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return "stopped"
    if _pid_alive(pid, folder):
        return "running"
    try:
        _pid_file(folder).unlink()
    except OSError:
        pass
    return "stopped"



def install_dependencies(folder: Path) -> tuple[bool, str]:
    requirements = folder / "requirements.txt"
    if not requirements.is_file():
        return False, "requirements.txt não encontrado; gere os arquivos do projeto."
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", str(requirements)],
            cwd=str(folder),
            text=True,
            capture_output=True,
            timeout=300,
        )
        if result.returncode != 0:
            details = (result.stderr or result.stdout or "erro desconhecido").strip()
            return False, details[-1200:]
        return True, "dependências instaladas/atualizadas"
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)


def restart_bot(folder: Path) -> tuple[bool, str]:
    if bot_status(folder) == "running":
        stopped, message = stop_bot(folder)
        if not stopped:
            return False, message
        import time
        deadline = time.monotonic() + 8
        pid_file = _pid_file(folder)
        while time.monotonic() < deadline:
            try:
                old_pid = int(pid_file.read_text(encoding="ascii").strip())
            except (OSError, ValueError):
                break
            if not _pid_alive(old_pid, folder):
                try:
                    pid_file.unlink()
                except OSError:
                    pass
                break
            time.sleep(0.25)
        else:
            return False, "o processo antigo não encerrou dentro do tempo esperado"
    return start_bot(folder)

def start_bot(folder: Path) -> tuple[bool, str]:
    if bot_status(folder) == "running":
        return True, "já estava iniciado"
    if not (folder / "bot.py").is_file():
        return False, "arquivo bot.py não encontrado"
    if not _read_token(folder):
        return False, "token não configurado"
    try:
        import importlib.util
        if importlib.util.find_spec("discord") is None or importlib.util.find_spec("dotenv") is None:
            return False, "dependências ausentes; instale com pip install -r requirements.txt"
    except (ImportError, ValueError):
        return False, "não foi possível verificar as dependências Python"
    RUNTIME.mkdir(parents=True, exist_ok=True)
    log = _log_file(folder)
    try:
        with log.open("a", encoding="utf-8") as output:
            output.write("\n\n[NEXUS] Inicialização do bot\n")
            process = subprocess.Popen(
                [sys.executable, "-u", "bot.py"],
                cwd=str(folder),
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                close_fds=True,
            )
        _pid_file(folder).write_text(str(process.pid), encoding="ascii")
        return True, "processo iniciado"
    except OSError as error:
        return False, "falha ao iniciar: " + str(error)


def stop_bot(folder: Path) -> tuple[bool, str]:
    try:
        pid = int(_pid_file(folder).read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return False, "bot não está iniciado"
    if not _pid_alive(pid):
        try:
            _pid_file(folder).unlink()
        except OSError:
            pass
        return False, "bot já estava parado"
    try:
        os.kill(pid, signal.SIGTERM)
        return True, "sinal de parada enviado"
    except OSError as error:
        return False, "não foi possível parar: " + str(error)


def start_autobots() -> list[tuple[str, bool, str]]:
    results = []
    for folder in sorted(ROOT.iterdir()) if ROOT.exists() else []:
        if not folder.is_dir() or not (folder / "bot.json").is_file():
            continue
        try:
            import json
            config = json.loads((folder / "bot.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if config.get("auto_start"):
            ok, message = start_bot(folder)
            results.append((config.get("name", folder.name), ok, message))
    return results


def notify_startup(results: list[tuple[str, bool, str]]) -> bool:
    if not results:
        return False
    started = [name for name, ok, _ in results if ok]
    failed = [(name, message) for name, ok, message in results if not ok]
    lines = [f"Iniciados: {len(started)} | Falhas: {len(failed)}"]
    lines.extend("✓ " + name for name in started)
    lines.extend("✗ " + name + " — " + message for name, message in failed)
    content = "\n".join(lines)
    command = [
        "termux-notification",
        "--id", "7171",
        "--title", "NEXUS • Discord Studio",
        "--content", content,
        "--priority", "high",
    ]
    try:
        return subprocess.run(
            command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            check=False, timeout=8
        ).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False
