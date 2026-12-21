"""NEXUS Plugin Hub: instalação e gestão de extensões locais.

Plugins são código de terceiros. A instalação nunca executa código automaticamente.
A opção Executar inicia o entrypoint explicitamente e NÃO é um sandbox.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

HOME = Path.home()
DATA_DIR = Path(os.environ.get("XDG_DATA_HOME", HOME / ".local" / "share")) / "termux-nexus"
PLUGIN_DIR = DATA_DIR / "plugins"
BACKUP_DIR = DATA_DIR / "plugin-backups"
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config")) / "termux-nexus"
REGISTRY_FILE = CONFIG_DIR / "plugins.json"
MAX_ARCHIVE_BYTES = 20 * 1024 * 1024
MAX_EXTRACTED_BYTES = 40 * 1024 * 1024
PLUGIN_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{1,47}$")


def _read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def _registry():
    data = _read_json(REGISTRY_FILE, {})
    return data if isinstance(data, dict) else {}


def _save_registry(data):
    _write_json(REGISTRY_FILE, data)


def _manifest(folder):
    data = _read_json(folder / "plugin.json", None)
    if not isinstance(data, dict):
        return None
    plugin_id = data.get("id")
    if not isinstance(plugin_id, str) or not PLUGIN_ID.fullmatch(plugin_id):
        return None
    if folder.name != plugin_id:
        return None
    return data


def _plugins():
    PLUGIN_DIR.mkdir(parents=True, exist_ok=True)
    result = []
    for folder in sorted(PLUGIN_DIR.iterdir()):
        if folder.is_dir():
            manifest = _manifest(folder)
            if manifest:
                result.append((folder, manifest))
    return result


def _enabled(plugin_id):
    return bool(_registry().get(plugin_id, {}).get("enabled", False))


def _set_enabled(plugin_id, enabled):
    data = _registry()
    state = data.setdefault(plugin_id, {})
    state["enabled"] = bool(enabled)
    _save_registry(data)


def _ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        return "0"


def _pause():
    _ask("\nPressione Enter para voltar...")


def _confirm(prompt):
    return _ask(prompt + " [s/N] > ").lower() in ("s", "sim")


def _safe_extract(archive, destination):
    total = 0
    with zipfile.ZipFile(archive) as zf:
        infos = zf.infolist()
        if not infos or len(infos) > 500:
            raise ValueError("Pacote vazio ou com arquivos demais.")
        for info in infos:
            raw = info.filename.replace("\\", "/")
            item = PurePosixPath(raw)
            mode = (info.external_attr >> 16) & 0o170000
            if item.is_absolute() or ".." in item.parts or not item.parts:
                raise ValueError("O ZIP contém um caminho inseguro.")
            if mode == 0o120000:
                raise ValueError("Links simbólicos não são permitidos no pacote.")
            total += info.file_size
            if total > MAX_EXTRACTED_BYTES:
                raise ValueError("O pacote descompactado excede 40 MB.")
        zf.extractall(destination)


def _validate_package(folder):
    manifest = _read_json(folder / "plugin.json", None)
    if not isinstance(manifest, dict):
        raise ValueError("plugin.json ausente ou inválido.")
    plugin_id = manifest.get("id")
    if not isinstance(plugin_id, str) or not PLUGIN_ID.fullmatch(plugin_id):
        raise ValueError("O id do plugin é inválido.")
    for key in ("name", "version", "description"):
        if not isinstance(manifest.get(key), str) or not manifest[key].strip():
            raise ValueError("plugin.json precisa conter name, version e description.")
    entry = manifest.get("entrypoint", "")
    if entry:
        entry_path = (folder / entry).resolve()
        if not entry_path.is_relative_to(folder.resolve()) or not entry_path.is_file():
            raise ValueError("O entrypoint informado não existe ou sai da pasta do plugin.")
    return manifest


def _backup_plugin(folder, plugin_id):
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = BACKUP_DIR / f"{plugin_id}-{stamp}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in folder.rglob("*"):
            if path.is_file():
                zf.write(path, path.relative_to(folder))
    return target


def _install_archive(archive, expected_id=None):
    PLUGIN_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="nexus-plugin-") as temporary:
        extracted = Path(temporary) / "package"
        extracted.mkdir()
        _safe_extract(archive, extracted)
        manifest = _validate_package(extracted)
        plugin_id = manifest["id"]
        if expected_id and plugin_id != expected_id:
            raise ValueError("O id do pacote não corresponde ao plugin selecionado.")
        destination = PLUGIN_DIR / plugin_id
        if destination.exists():
            if not _confirm(f"Plugin {plugin_id} já existe. Criar backup e substituir?"):
                return False
            backup = _backup_plugin(destination, plugin_id)
            print(f"Backup criado: {backup}")
            shutil.rmtree(destination)
        shutil.copytree(extracted, destination)
        state = _registry()
        state.setdefault(plugin_id, {})["enabled"] = False
        _save_registry(state)
        print(f"Plugin {manifest['name']} {manifest['version']} instalado.")
        print("Ele ficou DESATIVADO. Inspecione antes de ativar.")
        return True


def _download_https(url):
    if not isinstance(url, str) or not url.startswith("https://"):
        raise ValueError("Somente URLs HTTPS são aceitas.")
    request = urllib.request.Request(url, headers={"User-Agent": "Termux-Nexus-PluginHub/1.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        if response.status != 200:
            raise ValueError(f"Download retornou HTTP {response.status}.")
        if not response.geturl().startswith("https://"):
            raise ValueError("O servidor redirecionou para uma conexão não HTTPS.")
        data = response.read(MAX_ARCHIVE_BYTES + 1)
    if len(data) > MAX_ARCHIVE_BYTES:
        raise ValueError("Download excede o limite de 20 MB.")
    return data


def _import_zip():
    source = Path(_ask("Caminho do arquivo ZIP > ")).expanduser()
    if not source.is_file() or source.suffix.lower() != ".zip":
        print("Arquivo ZIP não encontrado.")
        return
    if source.stat().st_size > MAX_ARCHIVE_BYTES:
        print("O ZIP excede o limite de 20 MB.")
        return
    _install_archive(source)


def _catalog():
    url = _ask("URL HTTPS do catálogo JSON > ")
    try:
        raw = _download_https(url)
        data = json.loads(raw.decode("utf-8"))
        entries = data.get("plugins", []) if isinstance(data, dict) else []
        if not isinstance(entries, list):
            raise ValueError("Formato inválido: 'plugins' precisa ser uma lista.")
        valid = []
        for item in entries:
            if not isinstance(item, dict):
                continue
            if not isinstance(item.get("id"), str) or not PLUGIN_ID.fullmatch(item["id"]):
                continue
            if isinstance(item.get("name"), str) and isinstance(item.get("download_url"), str):
                valid.append(item)
        if not valid:
            print("O catálogo não contém plugins válidos.")
            return
        for index, item in enumerate(valid, 1):
            print(f"[{index}] {item['name']} • {item.get('version', '?')} — {item.get('description', '')}")
        choice = _ask("\nNúmero para instalar (0 cancela) > ")
        if not choice.isdigit() or int(choice) < 1 or int(choice) > len(valid):
            return
        item = valid[int(choice) - 1]
        print("\nATENÇÃO: um plugin é código executável de terceiros.")
        print("Confira a origem e o conteúdo do pacote antes de ativá-lo.")
        if not _confirm(f"Baixar e instalar {item['name']}?"):
            return
        package = _download_https(item["download_url"])
        with tempfile.NamedTemporaryFile(suffix=".zip") as temp:
            temp.write(package)
            temp.flush()
            _install_archive(Path(temp.name), expected_id=item["id"])
    except (OSError, ValueError, KeyError, UnicodeError, zipfile.BadZipFile) as error:
        print(f"Falha ao consultar/instalar catálogo: {error}")


def _inspect():
    plugins = _plugins()
    if not plugins:
        print("Nenhum plugin instalado.")
        return
    for index, (folder, manifest) in enumerate(plugins, 1):
        status = "ATIVO" if _enabled(manifest["id"]) else "DESATIVADO"
        print(f"[{index}] {manifest['name']} v{manifest['version']} • {status}")
    choice = _ask("\nPlugin para inspecionar (0 volta) > ")
    if not choice.isdigit() or int(choice) < 1 or int(choice) > len(plugins):
        return
    folder, manifest = plugins[int(choice) - 1]
    print("\nPLUGIN INSPECTOR")
    for key in ("id", "name", "version", "author", "description", "entrypoint", "permissions", "update_url"):
        if key in manifest:
            print(f"{key}: {manifest[key]}")
    print("\nArquivos:")
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            print(f"  {path.relative_to(folder)} ({path.stat().st_size} bytes)")
    _pause()


def _toggle():
    plugins = _plugins()
    if not plugins:
        print("Nenhum plugin instalado.")
        return
    for index, (_, manifest) in enumerate(plugins, 1):
        status = "ATIVO" if _enabled(manifest["id"]) else "DESATIVADO"
        print(f"[{index}] {manifest['name']} • {status}")
    choice = _ask("\nNúmero do plugin (0 volta) > ")
    if not choice.isdigit() or int(choice) < 1 or int(choice) > len(plugins):
        return
    _, manifest = plugins[int(choice) - 1]
    plugin_id = manifest["id"]
    enabled = not _enabled(plugin_id)
    if enabled and not _confirm("Ativar plugin? Isso autoriza o Nexus a disponibilizá-lo aos módulos compatíveis."):
        return
    _set_enabled(plugin_id, enabled)
    print(f"{manifest['name']}: {'ATIVO' if enabled else 'DESATIVADO'}.")


def _settings():
    plugins = _plugins()
    if not plugins:
        print("Nenhum plugin instalado.")
        return
    for index, (_, manifest) in enumerate(plugins, 1):
        print(f"[{index}] {manifest['name']}")
    choice = _ask("\nNúmero do plugin (0 volta) > ")
    if not choice.isdigit() or int(choice) < 1 or int(choice) > len(plugins):
        return
    folder, manifest = plugins[int(choice) - 1]
    path = folder / "settings.json"
    data = _read_json(path, {})
    if not isinstance(data, dict):
        data = {}
    print("\nConfigurações atuais:")
    print(json.dumps(data, indent=2, ensure_ascii=False) if data else "(vazio)")
    key = _ask("\nChave para editar (vazio cancela) > ")
    if not key:
        return
    raw = _ask("Novo valor em JSON (ex.: true, 12, \"texto\", [1,2]) > ")
    try:
        data[key] = json.loads(raw)
        _write_json(path, data)
        print("Configuração salva.")
    except json.JSONDecodeError:
        print("Valor JSON inválido. Nada foi alterado.")


def _dependencies():
    plugins = _plugins()
    if not plugins:
        print("Nenhum plugin instalado.")
        return
    for index, (_, manifest) in enumerate(plugins, 1):
        print(f"[{index}] {manifest['name']}")
    choice = _ask("\nNúmero do plugin (0 volta) > ")
    if not choice.isdigit() or int(choice) < 1 or int(choice) > len(plugins):
        return
    folder, manifest = plugins[int(choice) - 1]
    req = folder / "requirements.txt"
    if not req.is_file():
        print("Este plugin não possui requirements.txt.")
        return
    packages = []
    for line in req.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("-") or "://" in line or re.search(r"[;\s]", line):
            raise ValueError("requirements.txt contém opções ou fontes não permitidas.")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+(?:[<>=!~][A-Za-z0-9_.-]+)*", line):
            raise ValueError(f"Dependência inválida: {line}")
        packages.append(line)
    if not packages:
        print("Nenhuma dependência válida encontrada.")
        return
    print("Dependências:", ", ".join(packages))
    print("Elas serão instaladas no ambiente Python do Termux.")
    if _confirm("Continuar?"):
        subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *packages], check=False)


def _run_plugin():
    plugins = _plugins()
    runnable = [(folder, manifest) for folder, manifest in plugins if manifest.get("entrypoint")]
    if not runnable:
        print("Nenhum plugin possui entrypoint configurado.")
        return
    for index, (_, manifest) in enumerate(runnable, 1):
        print(f"[{index}] {manifest['name']} • {'ATIVO' if _enabled(manifest['id']) else 'DESATIVADO'}")
    choice = _ask("\nNúmero do plugin para executar (0 volta) > ")
    if not choice.isdigit() or int(choice) < 1 or int(choice) > len(runnable):
        return
    folder, manifest = runnable[int(choice) - 1]
    if not _enabled(manifest["id"]):
        print("Ative o plugin primeiro.")
        return
    entry = (folder / manifest["entrypoint"]).resolve()
    if not entry.is_relative_to(folder.resolve()) or not entry.is_file():
        print("Entry point inválido.")
        return
    print("\nAVISO: plugins executam código Python com as permissões do Termux.")
    print("O NEXUS não oferece isolamento de sandbox para esta execução.")
    if not _confirm(f"Executar {manifest['name']} agora?"):
        return
    env = {key: os.environ[key] for key in ("PATH", "HOME", "PREFIX", "TMPDIR", "LANG") if key in os.environ}
    try:
        subprocess.run([sys.executable, str(entry)], cwd=str(folder), env=env, timeout=60, check=False)
    except subprocess.TimeoutExpired:
        print("Tempo limite de 60 segundos atingido.")
    except OSError as error:
        print(f"Não foi possível iniciar: {error}")


def _update():
    plugins = _plugins()
    candidates = [(folder, manifest) for folder, manifest in plugins if manifest.get("update_url")]
    if not candidates:
        print("Nenhum plugin instalado informa update_url no plugin.json.")
        return
    for index, (_, manifest) in enumerate(candidates, 1):
        print(f"[{index}] {manifest['name']} • v{manifest['version']}")
    choice = _ask("\nNúmero do plugin para atualizar (0 volta) > ")
    if not choice.isdigit() or int(choice) < 1 or int(choice) > len(candidates):
        return
    folder, manifest = candidates[int(choice) - 1]
    if not _confirm(f"Consultar atualização de {manifest['name']}?"):
        return
    try:
        package = _download_https(manifest["update_url"])
        with tempfile.NamedTemporaryFile(suffix=".zip") as temp:
            temp.write(package)
            temp.flush()
            _install_archive(Path(temp.name), expected_id=manifest["id"])
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        print(f"Falha na atualização: {error}")


def _remove():
    plugins = _plugins()
    if not plugins:
        print("Nenhum plugin instalado.")
        return
    for index, (_, manifest) in enumerate(plugins, 1):
        print(f"[{index}] {manifest['name']} • v{manifest['version']}")
    choice = _ask("\nNúmero do plugin para remover (0 volta) > ")
    if not choice.isdigit() or int(choice) < 1 or int(choice) > len(plugins):
        return
    folder, manifest = plugins[int(choice) - 1]
    if not _confirm(f"Criar backup e remover {manifest['name']}?"):
        return
    backup = _backup_plugin(folder, manifest["id"])
    shutil.rmtree(folder)
    state = _registry()
    state.pop(manifest["id"], None)
    _save_registry(state)
    print(f"Plugin removido. Backup: {backup}")


def _backup_all():
    plugins = _plugins()
    if not plugins:
        print("Nenhum plugin para salvar.")
        return
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = BACKUP_DIR / f"nexus-plugins-{stamp}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for folder, _ in plugins:
            for path in folder.rglob("*"):
                if path.is_file():
                    zf.write(path, Path("plugins") / folder.name / path.relative_to(folder))
        if REGISTRY_FILE.exists():
            zf.write(REGISTRY_FILE, "config/plugins.json")
    print(f"Backup criado: {target}")


def _list():
    plugins = _plugins()
    print(f"PLUGINS INSTALADOS: {len(plugins)}")
    if not plugins:
        print("Ainda não há plugins instalados.")
    for folder, manifest in plugins:
        print(f"• {manifest['name']} v{manifest['version']} — {'ATIVO' if _enabled(manifest['id']) else 'DESATIVADO'}")
        print(f"  {manifest.get('description', '')}")


def run(cfg=None):
    actions = {
        "1": ("Plugins instalados", _list),
        "2": ("Importar plugin ZIP", _import_zip),
        "3": ("Abrir catálogo", _catalog),
        "4": ("Ativar/desativar", _toggle),
        "5": ("Configurações", _settings),
        "6": ("Dependências", _dependencies),
        "7": ("Atualizar plugins", _update),
        "8": ("Inspecionar plugin", _inspect),
        "9": ("Executar plugin", _run_plugin),
        "10": ("Remover plugin", _remove),
        "11": ("Backup de plugins", _backup_all),
    }
    while True:
        os.system("clear")
        print("╔══════════════════════════════════════════════╗")
        print("║              NEXUS PLUGIN HUB                ║")
        print("║         EXTENSION MANAGEMENT CENTER          ║")
        print("╚══════════════════════════════════════════════╝")
        plugins = _plugins()
        active = sum(1 for _, item in plugins if _enabled(item["id"]))
        print(f"\nInstalados: {len(plugins)}  •  Ativos: {active}\n")
        for number, (label, _) in actions.items():
            print(f"[{number}] {label}")
        print("[0] Voltar")
        choice = _ask("\nNexus/plugins > ")
        if choice == "0":
            return
        selected = actions.get(choice)
        if selected:
            os.system("clear")
            print(f"NEXUS PLUGIN HUB • {selected[0]}\n")
            try:
                selected[1]()
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
                print(f"\nOperação não concluída: {error}")
            _pause()
