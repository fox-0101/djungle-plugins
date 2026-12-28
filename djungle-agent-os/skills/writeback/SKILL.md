---
name: writeback
description: |
  Salva la sessione Agent OS e la chiude. Usa questa skill quando l'utente dice "/wb", "wb", "/writeback", "writeback", "salva e chiudi", "salva sessione", "chiudi sessione", "session log", o comunque vuole salvare e chiudere quello che è successo in una sessione con un agente. Per salvare SENZA chiudere ("salva", "/salva", il popup Salva proposto dall'agente) c'è la skill salva. È il passo WRITEBACK del flusso Agent OS (INVOKE > CHAT > WRITEBACK > EVOLVE): il server estrae i fatti dal transcript completo, poi l'utente conferma con un popup a tocco.
---

# Writeback — salva e chiudi la sessione (v4.5.0 · plugin 4.47.0)

> **Plugin 4.47.0 — i documenti della sessione nel popup (ADR-047, server ≥ 4.90.0).**
> Un documento consegnato in sessione e registrato con `save_document` nasce
> **da confermare**. `scribe_review` li restituisce in `documents_da_confermare`
> e lo Step 5 li mette nello stesso popup dei fatti. Quelli che la persona
> tiene si confermano con `save_document({session_id, code, confirmed: true})`:
> solo da lì si legano all'iniziativa e viaggiano con handoff e ripresa.

> **Plugin 4.43.0 — Fox chiede dove salvare (ADR-037 2B, server ≥ 4.77.0).**
> La memoria si scrive solo su un workspace confermato: da Fox, quando è sicuro
> sopra la soglia approvata, o dall'utente. Se Fox non è sicuro, `scribe_digest`
> fa una domanda prima di estrarre (Step 1.8). Per questo il digest ora viene
> **prima** della chiusura: sommario e memory logs vanno nel workspace giusto.

> **Plugin 4.41.0 — con l'utente si dice «salva» (BKL-0126).** "Writeback" e
> "/wb" restano i nomi tecnici e i comandi validi, ma nei testi rivolti
> all'utente la parola è **salva**. Salvare a metà sessione, senza chiudere, è
> la skill `salva` (e il modulo MOD-salva negli agenti, che propone il popup da
> solo). Questa skill salva **e chiude**.
>
> **Se in questa sessione si è già salvato con Salva** (`digest_turn`),
> `scribe_digest` risponde `already_digested` e non rilegge i turni nuovi. Prima
> dello Step 1.8 passa a `digest_turn({session_id, agent_id, transcript_delta})`
> i turni successivi all'ultimo salvataggio: il server scarta da solo quelli già
> digeriti, quindi nel dubbio manda tutto. Poi lo Step 4 troverà il buffer vuoto
> e lo Step 6 riporta l'esito di `digest_turn`.

Close the loop on every agent session. Pipeline:

1. **Digest** — `scribe_digest` estrae i fact dal transcript completo (v4.5.0), dopo l'eventuale domanda di Fox sul workspace (4.43.0)
2. **Close** — chiudi session con summary
3. **Memory logs** — cross-post selettivo
4. **Review** — l'utente conferma / scarta / review puntuale
5. **Commit** — apply tutto in transazione, audit log

Terzo step del cycle Agent OS: **INVOKE > CHAT > WRITEBACK > EVOLVE**.

> **v4.6.0 — il `/wb` è ora l'override manuale.** Da v4.6 il writeback è
> automatico e **hook-driven** (ADR-008b rev.2): un hook `Stop` del plugin
> scatta dopo ogni risposta dell'agente e chiama `digest_turn` col delta del
> transcript → il server estrae i fact e applica la commit policy del tenant
> (vedi «Dove finiscono i fatti» sotto). `/wb` resta per chi vuole chiudere e
> rivedere **subito** con controllo pieno — è il path interattivo qui descritto.
>
> **Stato verificato al 05/10/2026 (BKL-0116): l'hook arriva al server solo dalla
> scheda Code** dell'app, che legge `AGENT_OS_API_KEY` dalle impostazioni
> (`~/.claude/settings.json`). In **Cowork** l'hook non produce chiamate (prova
> del 05/10: zero in 20 minuti di sessione viva); in **Chat** e su **claude.ai web**
> gli hook non esistono. Lì una sessione chiusa senza `/wb` (inattività, o una
> nuova invoke dopo due ore di fermo) **non salva niente**: il `/wb` non è un
> override, è l'unico writeback che funziona. Il server lo ricorda: l'invoke
> riporta `cattura_per_turno`, e i tool chiamati dopo 45 minuti di chat non
> catturata tornano con `promemoria_wb`.

> **v4.5.0 — cambio architetturale (ADR-008a).** Fino alla v4.4 la cattura
> dei fact dipendeva dall'agente che chiamava `scribe_capture` in-prompt dopo
> ogni turno. Non funzionava (cattura nel ~1,85% delle sessioni). Ora la
> cattura è **server-side e deterministica**: al `/wb` chiami `scribe_digest`
> passando il transcript completo della conversazione → il server estrae i
> fact con Haiku 4.5 → popola il buffer → poi `scribe_review` lo legge. La
> cattura è garantita, non più sperata.

## Dove finiscono i fatti (commit policy `confidence_gated`, server v4.148.0+, ADR-127)

Vale per `close_and_digest` e `digest_turn`, cioè per il writeback che applica
la policy del tenant senza review interattiva:

| Fatto | Sessione con iniziativa | Sessione senza iniziativa |
|---|---|---|
| HIGH sulla stessa iniziativa della sessione | SOTA, in automatico | — |
| HIGH su un'altra iniziativa, senza iniziativa, su slug inesistente o ambiguo | memoria, non confermato | memoria, non confermato |
| MEDIUM | memoria, non confermato | memoria, non confermato |
| LOW | scartato | scartato |

«Memoria, non confermato» è una riga `memory_logs` dell'agente (tag `digest` e
`non-confermato`), con le iniziative nominate, la citazione e il motivo: compare
nella pagina dell'agente al prossimo invoke, segnata. I fatti di una sessione
personale vanno solo nella memoria privata della persona. La risposta li conta in
`memorized_to_agent`: riportalo all'utente accanto ad `auto_committed`.

**Niente code per l'utente.** Non invitarlo a `/review-queue` e non chiedergli di
rivedere fatti. Se `queued_for_review` è > 0 (workspace `always_confirm`, o
server con la funzione spenta) riporta il numero e basta. Chiedi solo se una
memoria non confermata contraddice una decisione vigente e da lì dipende
un'azione imminente, costosa o difficile da annullare: una domanda, subito, nella
conversazione. Fra una memoria non confermata e la SOTA vale la SOTA.

`always_confirm` manda tutto nel buffer pending; `auto_all` salta il gate di
confidence ma non quello di scope.

## Cosa cattura il writeback

Il writeback è il momento di **sincronizzazione**. Cattura due classi di dati:

### A — Summary + Memory logs (esistente da v3.2.1)

Analizzi la conversazione ed estrai contenuto per 6 categorie:

1. **Learnings & Insight** — Informazioni nuove, connessioni inattese.
2. **Decisioni Prese** — Scelte concrete, direzione, trade-off, motivazione.
3. **Performance Assessment** — Quality, efficiency, tone. Rate: `Excellent`, `Good`, `Adequate`, `Needs Improvement`.
4. **Feedback Ricevuto** — Correzioni, lodi, segnali di frustrazione.
5. **Segnali di Evoluzione** — Cose che suggeriscono che il prompt/knowledge dell'agente vadano aggiornati.
6. **Stato Progetto** — Task completati, nuovi task, blockers, deadline.

Il summary va in `close_session({summary})`. Cross-post selettivo in `write_memory_log` per le righe che vuoi recuperare alla prossima invocazione.

### B — Scribe buffer via Session Digestion (v4.5.0+)

Al `/wb` chiami `scribe_digest` passando il **transcript completo** della
conversazione. Il server estrae i **fact** (8 tipi: stage_change, move_done,
decision, open_loop_new/closed, reference, metric, next_action_change) con
Haiku 4.5, applica confidence gating, e popola il buffer pending della
session. Poi `scribe_review` lo legge e l'utente conferma. Vedi **Step 1.8, 4 e 5**.

## Step-by-step

### Step 1 — Recupera contesto sessione

Dal payload `invoke_agent` salvato all'apertura della session:

- `session_id` (UUID) — required per chiudere la session e fetch buffer Scribe
- `session.agent_id` (es. `AGT-2`)
- `session.initiative_id` (UUID, v3.2.0+) — `resolved_initiative.id`. Null se la session non era legata a iniziativa
- `touched_initiatives[]` — eventuali iniziative cross-touched durante la chat (build dalla conversazione)

Il `session_id` si recupera dal **marcatore `agentos-session`** nel transcript (l'ultimo vince) — formato e recupero in `skills/_shared/session-threading.md`. Se il marcatore manca: `list_open_sessions` (proponi all'utente, aspetta conferma); se non ci sono sessioni aperte: fermati con "nessuna sessione attiva: apri con `/invoke <agente>` e ripeti". NIENTE percorsi degradati: dal server ≥4.12.1 ogni write senza `session_id` viene rifiutata (ADR-014a).

### Step 1.5 — Il link di questa chat (server ≥ 4.46.0, BKL-0088)

Il tasto **Riprendi** della home del portal apre la chat in cui la sessione è
vissuta, se la sessione ha salvato il proprio link. Nessuna chat può trovare
il link delle altre: lo scrive la sessione stessa, qui.

- **Claude Code desktop:** leggilo da solo. `get_session` con `"self"` (tool
  della sessione desktop) restituisce `link`, nella forma
  `claude://claude.ai/epitaxy/<id>`. Non chiedere niente.
- **claude.ai (web, app, iPhone) e Cowork:** nessuno strumento espone il link.
  Chiedi una riga sola, insieme al resto del /wb: *«Se vuoi riprenderla dal
  portal, incollami il link di questa chat (barra degli indirizzi, o Condividi
  → Copia link). Altrimenti vado avanti.»* Un no, o nessuna risposta, va bene:
  il portal ripiega sul comando da copiare.

Solo link a Claude (`https://claude.ai/…` o `claude://claude.ai/…`). Un link
non valido il server lo scarta senza bloccare la chiusura, e lo dice in
`chat_url: "scartato"`.

### Step 1.8 — Digest del transcript, PRIMA di chiudere (v4.5.0; plugin 4.43.0)

Questo è il cuore della v4.5.0. Prima di leggere il buffer, **digerisci** il
transcript della conversazione corrente. Costruisci l'array `transcript`
dai messaggi della chat (i turni dell'utente e dell'agente in questa
sessione) e chiama:

```
scribe_digest({
  session_id: "<uuid>",
  agent_id: "<session.agent_id>",     // es. "AGT-2"
  transcript: [
    { role: "user",  content: "<messaggio utente 1>" },
    { role: "agent", content: "<risposta agente 1>" },
    { role: "user",  content: "<messaggio utente 2>" },
    ...
  ]
})
```

Response: `{ facts_extracted, buffer_id, facts[], skipped? }`.

- Includi **tutti** i turni rilevanti della sessione corrente, in ordine.
  Il server vede il transcript completo → disambigua meglio (es. un loop
  aperto e poi chiuso nella stessa chat si annulla).
- Il server estrae, applica confidence gating (scarta `low`), e popola il
  buffer pending. È **idempotente**: se la session è già digerita
  (`skipped: "already_digested"`), ritorna il buffer esistente.
- Se `skipped: "digest_failed"`: procedi comunque — il `/wb` non si blocca.
  Dal server 4.83.0 (BKL-0167) la risposta porta `causa` e `motivo`: riporta
  il `motivo` all'utente in una riga, così com'è.
  - `causa` `credito_esaurito`, `chiave_rifiutata` o `servizio_sospeso` → l'estrazione è ferma per
    tutti: **non** proporre di rifare `/wb`, fallirebbe uguale. Il motivo
    neutro (`servizio_sospeso`) è voluto: non aggiungere dettagli.
  - Ogni altra causa (timeout, risposta troncata, errore temporaneo) → il
    motivo dice se riprovare basta: se sì, proponi di rifare `/wb`.
  - Senza `motivo` (server più vecchio): di' che la digestione non è
    riuscita e che può rifare `/wb`.

**Se Fox chiede dove salvare (plugin 4.43.0, server ≥ 4.77.0, ADR-037 2B).**
La risposta ha `dialog_required`, `dialog_payload.kind === 'workspace'` e
`skipped: "workspace_da_confermare"`: Fox non è sicuro che la conversazione
sia sul workspace della sessione, oppure ci ha letto con sicurezza un altro
workspace. Non è stato estratto né scritto niente. Popup con
`dialog_payload.question` come domanda (etichetta `Workspace`) e
`dialog_payload.tenants[]` come opzioni, **nell'ordine del server** e senza
«(consigliato)»; poi richiama `scribe_digest` con lo **stesso** transcript,
`workspace_confermato: <slug scelto>` e `domanda_id: <dialog_payload.domanda_id>`.
Senza `domanda_id` (server ≥ 4.80.0, BKL-0155) la risposta non vale come
scelta dell'utente: il server rifà la domanda e non scrive niente. È l'unica
domanda di Fox in questa sessione: non farne altre sul workspace.

Se la risposta porta **`sessione_corretta`**, l'utente ha scelto un altro
workspace: il server ha aperto lì una sessione nuova, ci ha estratto i fatti e
ha chiuso la vecchia. Emetti subito il marcatore nuovo
(`skills/_shared/session-threading.md`, regola 7) e da qui in poi usa il suo
`session_id` per tutto: chiusura (Step 2), memory logs (Step 3), review e
commit. Nella riga d'esito dillo: «Spostata su <workspace>».

Per questo il digest viene PRIMA della chiusura e delle memory logs: sommario e
memorie sono memoria anche loro, e vanno scritti solo dopo che il workspace è
confermato.

Dopo `scribe_digest`, il buffer è popolato → Step 2 (chiusura), Step 3, poi Step 4.

### Step 2 — Close session

```
close_session({
  session_id: "<uuid>",
  chat_url: "<link dallo Step 1.5, se c'è — altrimenti ometti il campo>",
  summary: "## Sommario Sessione\n[summary]\n\n## Learnings & Insight\n- ...\n\n## Decisioni Prese\n- ...\n\n## Performance\n**Rating:** Good\n[explanation]\n\n## Feedback Ricevuto\n- ...\n\n## Segnali di Evoluzione\n- ...\n\n## Stato Progetto\n- ..."
})
```

Response: `{ok, session_id, ended_at, already_closed, chat_url}` — `chat_url` vale `salvato`, `scartato` o `assente`. Se `already_closed: true` (retry post-errore), salta scrittura memory_log se già fatti — ma procedi con Step 3-6 (lo Scribe buffer è separato).

### Step 3 — Cross-post memory logs (con initiative_id v3.2.1+)

Per ogni learning/decision/feedback/evolution di alto valore:

```
write_memory_log({
  session_id: "<session_id>",                    // REQUIRED (ADR-014a) — dal marcatore
  agent_id: "<session.agent_id>",
  type: "learning",
  content: "...",
  tags: [...],
  initiative_id: "<session.initiative_id>",       // PROPAGA SEMPRE
  touched_initiatives: ["<other-uuid>"]           // se applicabile
})
```

Heuristic: "voglio vedere questo prima della prossima sessione su questa iniziativa?". Se sì → memory_log. Altrimenti resta solo nel summary.

> **Nota v3.2.1 fix:** `initiative_id` deve sempre essere propagato dalla session se esiste, altrimenti il record è orfano e il Probe non lo vede.

### Step 4 — Load Scribe buffer

```
scribe_review({ session_id: "<uuid>" })
```

Response shape:

```json
{
  "buffer_id": "uuid|null",
  "facts": [...],
  "groups": [
    {
      "initiative_slug": "agent-os-platform",
      "initiative_name": "Agent OS Platform",
      "resolved": true,
      "deltas": [
        { "fact_index": 0, "type": "move_done", "section": "last_3_moves",
          "preview": "last_3_moves: + \"...\"", "confidence": "high",
          "source_quote": "..." }
      ]
    }
  ],
  "expires_at": "2026-05-11T..."
}
```

Dal server 4.90.0 la risposta può portare anche `documents_da_confermare`
(ADR-047): `[{code, title, type, url, status}]`, i documenti consegnati nella
sessione che la persona non ha ancora tenuto. Arriva anche quando non ci sono
fatti.

Se `buffer_id === null` o `facts.length === 0`: niente fact catturati. Senza
`documents_da_confermare` salta a Step 6; con, fai lo Step 5 per i soli documenti.

### Step 5 — Conferma con un tocco (plugin 4.41.0)

Se il client ha lo strumento di domanda a scelta multipla (AskUserQuestion in
Code e in Cowork), la conferma è un popup, non un testo da scrivere:

- question: "Salvo quello che abbiamo deciso?" · header: "Salva · N"
- **"Salva tutto (N)"**, con descrizione = i fatti in breve, separati da ";"
  → `scribe_commit({buffer_id})`
- **"Fammi scegliere"** → secondo popup `multiSelect`, una casella per fatto
  (label di poche parole, descrizione = il delta). Lo strumento regge 4
  opzioni per domanda: oltre 4 fatti, fai più domande nello stesso popup
  (fino a 4 domande da 4). Poi `scribe_commit({buffer_id, accepted_fact_indices})`.
- **"Non salvare"** → `scribe_reject({buffer_id, reason: "user_rejected_all"})`

Prima del popup, se i fatti toccano più iniziative, mostra il raggruppamento in
poche righe, così la descrizione delle opzioni resta corta:

```
5 fatti su 3 iniziative:
- agent-os-platform: endpoint /state pubblicato; visibility binaria public/private
- bp-djungle-holding-2026: BP inviato ai soci (stage → delivered)
- storytelling-ai: aperto "validare pricing tier consumer"
```

**Senza strumento di domanda** (dove il client non lo offre), stessa scelta a
testo: `Salva tutto (N) / Fammi scegliere / Non salvare`.

**Documenti (plugin 4.47.0, ADR-047).** Se `scribe_review` ha restituito
`documents_da_confermare`, entrano nello stesso popup, accanto ai fatti:
- N conta fatti e documenti insieme; nella descrizione di «Salva tutto» i
  documenti vanno dopo i fatti, come «Documento: <titolo>».
- In «Fammi scegliere» ogni documento ha la sua casella: label «Documento:
  <titolo>», descrizione il codice e il tipo (`DOC-0003 · html`).
- Per ogni documento tenuto: `save_document({session_id, code, confirmed: true})`.
  «Salva tutto» li tiene tutti, «Non salvare» nessuno.
- Solo documenti e nessun fatto: stesso popup, domanda «Tengo i documenti di
  questa sessione?», e `scribe_commit` non si chiama.
Un documento non tenuto resta da confermare: non si archivia e non viaggia.
Se Fox ha spostato la sessione su un altro workspace (`sessione_corretta`), i
documenti restano in quello in cui sono nati: dillo in una riga, non provare a
confermarli dalla sessione nuova.

Se `groups[i].resolved === false` (slug non match nel registry):
- non rifiutarlo silenziosamente
- propone all'utente: "Ho rilevato fact su `<slug>` ma non corrisponde a iniziativa esistente. Crea ora come bozza, salta, o salva con altro slug?"

### Step 5.5 — Skill candidata (plugin 4.34.0, BKL-0076)

Guarda la sessione: l'agente ha eseguito un **workflow multi-passo che
l'utente ha già fatto fare prima, o che dice di voler rifare** (stessa
sequenza di strumenti e passaggi, input diversi)? Se no, salta lo step in
silenzio. Se sì, **una riga, una volta**:

```
Questa procedura (<nome in 3-5 parole>) sembra ripetibile: la metto in backlog come skill candidata? Y / n
```

Con `n` o silenzio non fai niente. Con `Y`:

1. Scrivi la bozza del SKILL.md nello standard del plugin: frontmatter
   `name` (slug) e `description` (trigger), poi i passi, i tool nell'ordine
   in cui li hai usati e cosa NON fare. Niente segreti, API key, email o dati
   del cliente: sostituiscili con segnaposto.
2. Accoda:
   ```
   create_backlog_item({
     session_id: "<uuid>",
     project_slug: "agent-os-v2",
     type: "feature",
     source: "agente",
     source_detail: "<slug-agente> · <SES-code>",
     title: "Skill candidata: <name>",
     body: "PERCHÉ È RIPETIBILE\n<una riga>\n\nEVIDENZA\n- sessione <SES-code>\n- \"<citazione letterale dell'utente>\"\n- passi: <tool/azioni in ordine>\n\nBOZZA SKILL.md\n<bozza integrale>"
   })
   ```
3. Conferma in una riga: `→ BKL-NNNN, skill candidata in inbox`.

Al massimo **una** proposta per sessione. La skill **non** si installa da
qui: diventa attiva solo se il triage la accetta e un umano fa il merge della
PR sul plugin. Se vale anche nel resto del flusso, lo dirà ADR-035.

### Step 6 — Esito, in una riga

La prima riga dice **dove** sono finiti i fatti, con i numeri della risposta:

```
Salvato: 4 in agent-os-platform e bp-djungle-holding-2026, 1 da rivedere. Sessione SES-INV-… chiusa.
```

- Aggiungi "N nella memoria di <agente>" se `memorized_to_agent > 0`, e "M
  scartati" se l'utente ne ha tolti con "Fammi scegliere".
- Con documenti confermati: "Documenti: DOC-0003 «<titolo>»", e "(senza
  iniziativa)" se la risposta di `save_document` ha `initiative_slug: null`.
- Se ci sono errori di commit, elencali sotto (`fact_index` e messaggio).
- Summary, rating e memory_logs non vanno in questa riga: se servono, una
  riga sotto ("3 memorie scritte, linkate ad agent-os-platform").
- Niente "writeback completato": la parola per l'utente è "salvato".

## Important Notes

- Italiano per i contenuti, inglese per i parametri tool (`type: "learning"` non `"apprendimento"`).
- Il summary della session è la single source of truth — accurato, non lusinghiero.
- Cross-posting memory_log selettivo: quality over quantity.
- **v3.2.1: SEMPRE propaga `initiative_id` ai memory_logs se la session l'aveva.** Bug evitato.
- **v4.5.0: la cattura è server-side via `scribe_digest`.** NON aspettarti che il buffer sia già popolato all'arrivo del `/wb` — devi chiamare `scribe_digest` col transcript completo (Step 1.8) PRIMA di `scribe_review`. È questo il fix del bug "Scribe vuoto": non dipendere più dalla cattura in-prompt durante la chat.
- **La pipeline Scribe è il modo principale di aggiornare le SOTA.** Niente più `/sota-update` manuale dopo ogni sessione — lo fa il wb.
- Se l'MCP server ritorna 401, OAuth scaduto: l'utente deve disconnettere/riconnettere il connettore (Customize → Plugin → Connectors → Djungle agent os). Magic-link < 1 min, no env vars in v3+.
- Se `buffer_id` non esiste (es. sessione senza fact catturati, oppure tutti scartati con confidence=low), Step 4-5 si saltano silenziosamente.

## Cosa NON fa il writeback

- ❌ Non popola `what_it_is` automaticamente — è una decisione semantica del CEO/agente in chat dialogica.
- ❌ Non crea iniziative nuove — quello è compito di `/initiative create` o del Resolver+Classifier in `invoke_agent`.
- ❌ Non registra documenti: `save_document` si chiama alla consegna, durante la chat. Qui si confermano quelli già registrati.
- ❌ Non chiude handoff pending — quello succede durante la chat con `acknowledge_handoff(status='consumed', notes)`.
- ❌ Non sostituisce un `/sota-update` esplicito — è un complemento per i delta automatici.
- ❌ Non auto-applica i delta Scribe senza review utente **finché il /wb è in corso**. Confidence=low già scartato server-side. Se però il /wb si interrompe prima di `scribe_commit` o `scribe_reject`, il buffer non resta sospeso: lo finalizza il server (vedi «Edge case — /wb interrotto»).

## Edge case — /wb interrotto (server v4.52.0+, BKL-0080)

Un buffer che nessuno conferma **non scade più in silenzio**. Lo sweep delle sessioni ferme lo finalizza quando né il buffer né la sessione si muovono da più della soglia di idle del tenant (default 30 minuti). `scribe_review` tocca la sessione, quindi un /wb in corso non viene preso a metà. Lo sweep gira col cron giornaliero e a ogni evento del Dispatcher sul tenant.

Il server applica la **stessa commit policy** di `close_and_digest`:
- HIGH in scope → SOTA;
- il resto → memoria dell'agente, segnato «non confermato».

Partono **declassati**, cioè tutto in memoria e niente in SOTA:
- i buffer oltre le 24 ore;
- i tenant con `always_confirm` (questi restano in coda di review);
- le sessioni meet e i client essential.

Oltre i 30 giorni il buffer si chiude `expired` senza essere riversato.

**Eccezione — i fatti trattenuti da Fox (plugin 4.43.0, ADR-037 2B).** Un
buffer trattenuto perché il workspace non era confermato (`scope_da_confermare`)
il reaper non lo finalizza: non conferma al posto dell'utente. Aspetta la
conferma (`scribe_commit` con `workspace_confermato` e `domanda_id`, o un nuovo `/wb`), e alla
scadenza del buffer (24 ore dall'ultimo aggiornamento) decade senza scrivere.

Due conseguenze per questa skill:
- Se l'utente torna al dialog dopo la soglia, `scribe_review` può ritornare `buffer_id: null` e `scribe_commit` `applied: 0` senza errori: il buffer è già stato finalizzato. Non dire «niente da salvare». Di' che i fatti sono già stati smistati dal server e che quelli non scritti in SOTA sono nella memoria dell'agente, non confermati.
- `expires_at` non è più una scadenza per i fatti. Se `scribe_review` ritorna `expires_at < now()` su un buffer ancora `pending`, procedi con lo Step 5 come sempre: non ignorarlo.

## Edge case — Multi-session nella stessa chat

Se l'utente ha invocato 2 agenti nella stessa chat e ora fa `/wb`, ogni session ha il proprio buffer. La skill chiude **solo la session corrente** (l'ultima invocata). Le altre restano open con i loro buffer pending: le processa il prossimo `/wb` per quella session, o le offre il recovery alla prossima invoke (skill `/invoke` step 3.7). Se non succede nessuna delle due, dopo la soglia di idle le finalizza il server (vedi «Edge case — /wb interrotto»).
