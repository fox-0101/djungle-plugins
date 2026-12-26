#!/usr/bin/env python3
"""Controlli sui plugin del marketplace (BKL-0647).

Uso: python3 .github/scripts/controlla_plugin.py [cartella del repo]
Legge i file e basta: gli script dei plugin non vengono mai eseguiti (bash -n
controlla solo la sintassi). Solo libreria standard di Python.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

# File citati dentro il plugin: skills/..., scripts/..., ${CLAUDE_PLUGIN_ROOT}/...
# Il carattere prima esclude i percorsi più lunghi (altro/skills/...) e gli URL.
CITATO = re.compile(
    r'(?:\$\{CLAUDE_PLUGIN_ROOT\}(?:\\?")?/|(?<![\w./~>}-])(?=(?:skills|scripts)/))'
    r"([\w.-]+(?:/[\w.-]+)*\.\w+)"
)
# Librerie caricate da uno script: . "$(dirname "$0")/lib.sh"
LIBRERIA = re.compile(r'\$\(dirname "\$0"\)/([\w./-]+)')


def leggi_json(file, errori):
    try:
        dati = json.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        errori.append(f"{file}: manca")
    except ValueError as e:
        errori.append(f"{file}: JSON non valido ({e})")
    else:
        if isinstance(dati, dict):
            return dati
        errori.append(f"{file}: deve essere un oggetto JSON")
    return None


def intestazione(testo):
    """Nome e descrizione dal frontmatter, nelle due forme usate qui: su una riga o a blocco."""
    m = re.match(r"---\n(.*?)\n---(?:\n|$)", testo, re.S)
    if not m:
        return None
    campi = {}
    chiave = None
    for riga in m.group(1).split("\n"):
        campo = re.match(r"([\w-]+):(?:\s+(.*))?$", riga)
        if campo:
            chiave, valore = campo.group(1), (campo.group(2) or "").strip()
            campi[chiave] = "" if re.fullmatch(r"[|>][+-]?", valore) else valore
        elif chiave and riga.startswith(" "):
            campi[chiave] = f"{campi[chiave]} {riga.strip()}".strip()
    return campi


def controlla_skill(plugin, errori):
    for cartella in sorted((plugin / "skills").glob("*/")):
        if cartella.name.startswith("_"):  # materiale condiviso, non una skill
            continue
        file = cartella / "SKILL.md"
        if not file.is_file():
            errori.append(f"{file}: manca")
            continue
        campi = intestazione(file.read_text(encoding="utf-8"))
        if campi is None:
            errori.append(f"{file}: manca l'intestazione fra due righe ---")
            continue
        if campi.get("name", "").strip("\"'") != cartella.name:
            errori.append(f"{file}: name deve essere «{cartella.name}», come la cartella")
        if not campi.get("description", "").strip("\"'"):
            errori.append(f"{file}: manca description")


def controlla_riferimenti(plugin, errori):
    for file in sorted(plugin.rglob("*")):
        if file.suffix not in (".md", ".sh", ".json") or not file.is_file():
            continue
        testo = file.read_text(encoding="utf-8")
        for citato in sorted(set(CITATO.findall(testo))):
            if not (plugin / citato).is_file():
                errori.append(f"{file}: cita {citato}, che non esiste nel plugin")
        if file.suffix == ".sh":
            for citato in sorted(set(LIBRERIA.findall(testo))):
                if not (file.parent / citato).is_file():
                    errori.append(f"{file}: carica {citato}, che non esiste")


def controlla_script(plugin, errori):
    for file in sorted(plugin.rglob("*.sh")):
        esito = subprocess.run(["bash", "-n", str(file)], capture_output=True, text=True)
        if esito.returncode:
            errori.append(f"{file}: sintassi non valida\n{esito.stderr.strip()}")


def controlla_plugin(radice, voce, errori):
    nome, source = voce.get("name"), voce.get("source")
    if not nome or not isinstance(source, str) or not source.startswith("./"):
        errori.append(f"marketplace.json: voce senza name o con source non locale: {nome} {source}")
        return None
    plugin = radice / source
    manifest = leggi_json(plugin / ".claude-plugin/plugin.json", errori)
    if manifest is None:
        return plugin
    for campo in ("name", "version", "description"):
        if not manifest.get(campo):
            errori.append(f"{plugin}: manca {campo} in plugin.json")
        elif manifest[campo] != voce.get(campo):
            errori.append(f"{plugin}: {campo} diverso fra plugin.json e marketplace.json")
    for dove, icona in ((plugin, manifest.get("icon")), (radice, voce.get("icon"))):
        if icona and not (dove / icona).is_file():
            errori.append(f"{plugin}: l'icona {icona} non esiste")
    # Un hook parte come comando: lo script deve avere il permesso di esecuzione.
    for citato in sorted(set(CITATO.findall(json.dumps(manifest.get("hooks", {}))))):
        file = plugin / citato
        if file.is_file() and not os.access(file, os.X_OK):
            errori.append(f"{file}: è un hook ma non è eseguibile (chmod +x)")

    mcp = leggi_json(plugin / ".mcp.json", errori)
    if mcp is not None:
        server = mcp.get("mcpServers")
        if not isinstance(server, dict) or not server:
            errori.append(f"{plugin}/.mcp.json: manca mcpServers")
        else:
            for chiave, dati in server.items():
                if not str(dati.get("url", "")).startswith("https://"):
                    errori.append(f"{plugin}/.mcp.json: {chiave} senza url https")

    controlla_skill(plugin, errori)
    controlla_riferimenti(plugin, errori)
    controlla_script(plugin, errori)
    return plugin


def controlla(radice):
    radice = Path(radice)
    errori = []
    marketplace = leggi_json(radice / ".claude-plugin/marketplace.json", errori)
    if marketplace is None:
        return errori
    if not marketplace.get("plugins"):
        errori.append("marketplace.json: nessun plugin")
    visti = {
        plugin.resolve()
        for voce in marketplace.get("plugins", [])
        if (plugin := controlla_plugin(radice, voce, errori))
    }
    for manifest in sorted(radice.glob("*/.claude-plugin/plugin.json")):
        if manifest.parent.parent.resolve() not in visti:
            errori.append(f"{manifest}: plugin assente da marketplace.json")
    return errori


if __name__ == "__main__":
    trovati = controlla(sys.argv[1] if len(sys.argv) > 1 else ".")
    for errore in trovati:
        print(f"ERRORE {errore}")
    print(f"{len(trovati)} errori" if trovati else "Plugin a posto")
    sys.exit(1 if trovati else 0)
