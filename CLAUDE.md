# Plugin Djungle (Agent OS e Cassia) per Claude (djungle-plugins)

Istruzioni per chi sviluppa in questo repository (Claude Code in locale, thread dei progetti Claude nel cloud, Codex). Le regole stanno qui perché il clone di GitHub è l'unica cosa che ogni esecutore trova (ADR-051 D1). Il contesto locale (`.context/`, file sul Mac) resta per segreti e appunti, non per regole.

## Registro Agent OS (obbligatorio, vale anche nei thread dei progetti Claude)

Progetto in anagrafica: djungle-plugins, tenant djungle. Le decisioni stanno in Agent OS
(connettore djungle-agent-os), non in file locali. Passa sempre tenant_slug "djungle".

Prima di scrivere codice
- Serve un BKL in_progress o un ADR in_implementation di questo progetto:
  get_next_adr({project_slug: "djungle-plugins"}) oppure
  list_backlog({project_slug: "djungle-plugins", status: "in_progress"}).
- Se non c'è: create_backlog_item con titolo e brief (source "agente"),
  poi fermati e chiedi l'ok. Non decidere da solo cosa sviluppare.
- Lavoro strutturale (schema, nuovo servizio, cambio di flusso): serve un ADR,
  e lo scrive Doc (invoke_agent con agent_name "Doc"), non tu.
- Non cambiare lo stato degli ADR prima del merge.

PR
- Titolo con il codice: "BKL-NNNN: ..." oppure "ADR-NNN: ...".
- Corpo: cosa cambia, come si verifica, e una riga a sé "Chiude ADR-NNN" o
  "Chiude BKL-NNNN" quando la PR completa il lavoro.
- Si citano solo ADR di Agent OS di questo progetto.
- Merge solo con la CI verde.

Dopo il merge
- Se il codice va in produzione con Vercel, la chiusura la fa il server al deploy.
- Altrimenti (worker su Render, app iOS): close_backlog_item con il riferimento
  della PR; update_adr_status implemented, implemented_by "claude-code" e
  github_ref, quando i criteri della sezione Verifica sono veri in produzione.
- Difetti o idee emersi e non fatti: create_backlog_item, un item per guasto.
- Prima di chiudere il thread salva la sessione: nel cloud l'hook non scatta.

## Come si lavora (BKL-0322)

Regole valide in tutti i repo del gruppo. Sono le stesse che Doc usa quando scrive BKL e ADR.

1. **Interpretazione dichiarata.** Prima di scrivere codice scegli l'interpretazione più probabile della richiesta, scrivila nella PR o nella risposta e vai avanti. Ti fermi solo dove lo chiede il Registro qui sopra (BKL/ADR, ok di Alessandro) o davanti a un passo irreversibile.
2. **Semplicità.** Scegli la soluzione più semplice che risolve il problema. Niente astrazioni, opzioni o configurazioni "per il futuro".
3. **Modifiche chirurgiche.** Tocca solo ciò che serve al BKL o all'ADR. Niente refactor, riformattazioni o pulizie non richieste. Un difetto visto e non sistemato diventa un create_backlog_item.
4. **Obiettivo verificabile.** Per un bug scrivi prima il test che lo riproduce e fallisce, poi la correzione che lo fa passare. Per una feature fissa prima il criterio che la dimostra. Poi CI verde prima del merge.
