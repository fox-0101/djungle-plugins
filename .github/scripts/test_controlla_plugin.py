"""Un caso rotto per ogni regola: il controllo deve fermarlo (BKL-0647)."""
import json
import tempfile
import unittest
from pathlib import Path

from controlla_plugin import controlla

SKILL = "---\nname: {nome}\ndescription: |\n  Cosa fa: la prova.\n---\n\nLeggi `skills/_shared/nota.md`.\n"


class Controllo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.radice = Path(tmp.name)
        voce = {"name": "uno", "version": "1.0.0", "description": "Prova"}
        hook = {"type": "command", "command": '"${CLAUDE_PLUGIN_ROOT}"/scripts/via.sh'}
        self.scrivi(".claude-plugin/marketplace.json",
                    {"plugins": [{**voce, "source": "./uno", "icon": "./uno/icon.png"}]})
        self.scrivi("uno/.claude-plugin/plugin.json",
                    {**voce, "icon": "./icon.png", "hooks": {"Stop": [{"hooks": [hook]}]}})
        self.scrivi("uno/.mcp.json", {"mcpServers": {"uno": {"type": "http", "url": "https://esempio.it/mcp"}}})
        self.scrivi("uno/icon.png", "")
        self.scrivi("uno/skills/prova/SKILL.md", SKILL.format(nome="prova"))
        self.scrivi("uno/skills/_shared/nota.md", "nota")
        self.scrivi("uno/scripts/lib.sh", "x=1\n")
        self.scrivi("uno/scripts/via.sh", '#!/usr/bin/env bash\n. "$(dirname "$0")/lib.sh"\n')
        (self.radice / "uno/scripts/via.sh").chmod(0o755)

    def scrivi(self, percorso, contenuto):
        file = self.radice / percorso
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(contenuto if isinstance(contenuto, str) else json.dumps(contenuto), encoding="utf-8")

    def cambia(self, percorso, **campi):
        dati = json.loads((self.radice / percorso).read_text(encoding="utf-8"))
        self.scrivi(percorso, {**dati, **campi})

    def rosso(self, atteso):
        errori = controlla(self.radice)
        self.assertEqual(len(errori), 1, errori)
        self.assertIn(atteso, errori[0])

    def test_plugin_a_posto(self):
        self.assertEqual(controlla(self.radice), [])

    def test_marketplace_non_valido(self):
        self.scrivi(".claude-plugin/marketplace.json", "{")
        self.rosso("JSON non valido")

    def test_plugin_json_non_valido(self):
        self.scrivi("uno/.claude-plugin/plugin.json", '{"name": "uno",}')
        self.rosso("JSON non valido")

    def test_mcp_non_valido(self):
        self.scrivi("uno/.mcp.json", "[")
        self.rosso("JSON non valido")

    def test_mcp_senza_https(self):
        self.scrivi("uno/.mcp.json", {"mcpServers": {"uno": {"url": "http://esempio.it"}}})
        self.rosso("senza url https")

    def test_versioni_diverse(self):
        self.cambia("uno/.claude-plugin/plugin.json", version="1.0.1")
        self.rosso("version diverso")

    def test_plugin_fuori_dal_marketplace(self):
        self.scrivi("due/.claude-plugin/plugin.json", {"name": "due"})
        self.rosso("assente da marketplace.json")

    def test_icona_mancante(self):
        self.cambia("uno/.claude-plugin/plugin.json", icon="./altra.png")
        self.rosso("altra.png non esiste")

    def test_skill_senza_file(self):
        (self.radice / "uno/skills/vuota").mkdir()
        self.rosso("vuota/SKILL.md: manca")

    def test_skill_senza_intestazione(self):
        self.scrivi("uno/skills/prova/SKILL.md", "# Prova\n")
        self.rosso("manca l'intestazione")

    def test_skill_con_nome_sbagliato(self):
        self.scrivi("uno/skills/prova/SKILL.md", SKILL.format(nome="altra"))
        self.rosso("name deve essere «prova»")

    def test_skill_senza_descrizione(self):
        self.scrivi("uno/skills/prova/SKILL.md", "---\nname: prova\ndescription: |\n---\n")
        self.rosso("manca description")

    def test_file_citato_da_una_skill(self):
        (self.radice / "uno/skills/_shared/nota.md").unlink()
        self.rosso("cita skills/_shared/nota.md")

    def test_file_citato_dal_manifest(self):
        (self.radice / "uno/scripts/via.sh").unlink()
        self.rosso("cita scripts/via.sh")

    def test_libreria_mancante(self):
        (self.radice / "uno/scripts/lib.sh").unlink()
        self.rosso("carica lib.sh")

    def test_hook_non_eseguibile(self):
        (self.radice / "uno/scripts/via.sh").chmod(0o644)
        self.rosso("non è eseguibile")

    def test_script_con_sintassi_rotta(self):
        self.scrivi("uno/scripts/lib.sh", "if true; then\n")
        self.rosso("sintassi non valida")


if __name__ == "__main__":
    unittest.main()
