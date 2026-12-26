---
name: agent
description: |
  Manage your owned agents (CRUD owner-only). Trigger when the user says "/agent list", "/agent show <slug>", "/agent create ...", "/agent update <slug> ...", "/agent publish <slug>", "/agent unpublish <slug>", "/agent archive <slug>", "/agent stats <slug>", "/agent versions <slug>", "/agent restore <slug> <N>", "crea agente", "pubblica agente", "modifica system prompt di X", "archivia agente", "ripristina versione". Owner-only: agisci solo su agenti del tenant corrente. v3.5.0+ · versioning v4.1.0+.
---

# /agent — Manage owned agents (v4.1.0)

CRUD owner-only sugli agenti del tenant corrente. RLS server-side impedisce write cross-tenant: anche se passi uno slug di un agente di un altro tenant, l'update ritornerà error.

## Sub-commands

### `/agent list`

Mostra tutti gli agenti del tenant (active + draft, esclusi archived). Usa `list_agents`. Output:

```
Agenti tenant djungle (10):

ACTIVE (3):
  · AGT-1  dean    Growth Strategist        public  v1
  · AGT-2  lora    CPO Challenger           public  v1
  · AGT-3  vince   CMO                      public  v1

DRAFT (7):
  · AGT-4  spacey  Program Director         public  v1
  · AGT-5  iron    COO                      public  v1
  · ...

Comandi: /agent show <slug> · /agent update <slug> ... · /agent publish <slug>
```

### `/agent show <slug>`

Mostra dettaglio agente. Usa `get_agent({agent_name: "<slug>"})`. Output:

```
Agente: Doc (AGT-8)
  Slug:        doc
  Role:        Chief AI Architect
  Status:      draft · Visibility: public
  Owner:       djungle (verified)
  Modules:     8 linked (preflight-check, scribe-capture, doc-identity, ...)
  Knowledge:   25 entries linked
  Capabilities: 5 linked
  Last invoked: 2026-05-10 11:08 (35 invocazioni totali)

System prompt (first 400 chars):
  ## Profilo: Doc — Chief AI Architect
  Doc è la mente tecnica di tutto Agent OS...
  [...truncated]

Vuoi: /agent update doc system_prompt="..." · /agent publish doc · /agent stats doc
```

### `/agent create`

Crea un nuovo agente. Sintassi:

```
/agent create <slug> "<name>" "<role>" "<system_prompt>" [--visibility=public|private] [--status=active|draft]
```

Esempi:

```
/agent create cassia "Cassia" "Cybersecurity Auditor" "Cassia è una specialista..." --visibility=private --status=draft
```

Chiama `create_agent({slug, name, role, system_prompt, visibility, status})`. Default: `visibility=private`, `status=draft`. Il server auto-genera `agent_id` come prossimo `AGT-N` libero per il tenant.

Conferma:
```
Agente Cassia creato.
  agent_id: AGT-11
  slug: cassia
  visibility: private (solo tu lo vedi)
  status: draft
Per pubblicarlo: /agent publish cassia
```

### `/agent update <slug> <field>=<value>`

Aggiorna uno o più campi. Campi modificabili: `name`, `role`, `system_prompt`, `short_description`, `long_description`, `status`.

Esempi:

```
/agent update cassia role="Senior Cybersecurity Auditor"
/agent update cassia status=active
/agent update doc system_prompt="<new prompt>"
```

Per `system_prompt` lungo, suggerisci all'utente di passare un file path o di scrivere il prompt direttamente nella chat (multi-line). Mostra preview pre-confirm:

```
Stai per aggiornare doc:
  - system_prompt: 14029 chars → 15203 chars (+1174)
Confermi? [Y/n]
```

Su Y → chiama `update_agent({slug, system_prompt})`, poi guarda la risposta:
può essere una proposta e non una modifica fatta (vedi sotto).

#### Modifica in attesa di conferma (server ≥ 4.133.0, ADR-117 di agent-os-v2)

Le modifiche alle istruzioni di un agente o di un modulo le conferma un owner sul
portale. `update_agent` con un `system_prompt` nuovo, `restore_agent_version`,
`update_prompt_module` e `restore_prompt_module` possono rispondere
`stato: "in_attesa_di_conferma"`. **Niente è ancora cambiato.** Mostra:

```
Proposta creata per doc: le istruzioni non sono ancora cambiate.
Un owner la conferma qui, con il suo login: <conferma_url>
Scade il <scade_at>.
```

- Non dire «fatto», «aggiornato» o «ripristinato», e non mostrare un numero di versione nuovo.
- Non richiamare lo strumento per «forzare» la modifica: ritrova la stessa proposta.
- Non puoi confermare tu, nemmeno col browser dell'utente: decide la persona sul portale.
- Per sapere com'è andata rileggi l'agente con `get_agent`, quando l'utente dice di aver confermato.
- Se la chiamata mescola prompt e altri campi, aspetta tutto insieme.
- Nome, ruolo, descrizioni e stato di un agente, da soli, passano subito: in quel caso la risposta è quella di sempre.

### `/agent publish <slug>` / `/agent unpublish <slug>`

```
/agent publish cassia
```

Chiama `publish_agent({slug})`. Setta `visibility=public` + `published_at=now()`. L'agente diventa visibile a tutti i tenant (marketplace).

```
✓ Agente cassia pubblicato.
  visibility: private → public
  published_at: 2026-05-10 11:30
  Ora visibile a tutti i tenant nel marketplace.
```

`/agent unpublish <slug>` riporta a `private` (non lo cancella, lo nasconde).

### `/agent archive <slug> [--reason="..."]`

Soft-delete. L'agente sparisce dalle liste ma resta in DB per audit.

```
/agent archive cassia --reason="experiment finito"
```

Chiama `archive_agent({slug, reason})`. Setta `archived_at=now()`, `visibility=private`, `status=archived`.

⚠️ **Conferma esplicita** prima di archiviare se l'agente ha invoke_count > 0:

```
Cassia ha 14 invocazioni e 3 sessioni storiche. L'archiviazione la nasconde
ma le sessioni restano leggibili. Confermi archive? [Y/n]
```

### `/agent stats <slug>`

Mostra usage stats:

```
Stats Cassia (AGT-11):
  Totale invocazioni: 14
  Last invoked:        2026-05-10 09:22
  Top consumers:
    · djungle (Alessandro): 10 invocazioni
    · djungle (Giulietta):  4 invocazioni
  Sessioni associate: 9 (5 chiuse, 4 aperte)
```

Implementazione: query a `agent_invocations` group by `consumer_tenant_id` + count sessions. Nota: questa query non ha un tool MCP dedicato in v3.5.0 — fai una sequenza di chiamate (`list_marketplace_agents` per stats di base + query custom se serve dettaglio).

### `/agent versions <slug>` (v4.1.0)

Mostra la history versioni dell'agente. Append-only — ogni modifica al `system_prompt` crea una nuova versione. Owner-only.

Chiama `list_agent_versions({slug})`. Output:

```
Versioni di Annie (AGT-101):

v3  2026-05-11 14:22  Alessandro    "raffinato tono pratico, vincoli output max 200 parole"
v2  2026-05-11 11:08  Alessandro    "aggiunti vincoli su KPI, settore manifatturiero"
v1  2026-05-11 09:38  Alessandro    "v1 — creazione iniziale via portal"

Comandi:
  /agent restore annie 2    — ripristina v2 come nuova versione corrente
  /agent show annie         — vedi versione attuale
```

### `/agent restore <slug> <version>` (v4.1.0)

Ripristina una versione precedente. **Append-only**: NON sovrascrive la versione corrente, crea una v(N+1) con il prompt di vM. Owner-only.

```
/agent restore annie 2
```

Chiama `restore_agent_version({slug, version_number: 2})`. Conferma esplicita:

```
Stai per ripristinare annie a v2 (creata 2026-05-11 11:08).
Verrà creata v4 con il prompt di v2 (la v3 corrente resta nella history).
Confermi? [Y/n]
```

Su Y → se la risposta è `in_attesa_di_conferma`, mostra il link come in
`/agent update` e fermati lì. Altrimenti il tool risponde con `new_version: 4`.
Aggiorna l'utente:

```
✓ annie ripristinata.
  v4 (corrente) ← prompt di v2
  Storia: v1 · v2 · v3 · v4 (4 versioni totali)
```

### `/agent feedback <slug>` (v4.22.0, ADR-025 Fase 0)

Mostra i giudizi che l'utente ha dato sulla qualità dell'output dell'agente,
catturati automaticamente dal digest — **non** i fatti di dominio, che vanno
nella SOTA.

```
list_agent_feedback({ agent_slug: "<slug>", since?: "2026-08-01", polarity?: "correction" })
```

Rendi così:

```
Feedback su Doc — 12 giudizi (9 correzioni, 3 conferme)
Per aspetto: domain 5 · format 4 · tone 2 · guardrail 1

19/08  correzione · domain
       "sbagliato, il pricing è quello v4"
18/08  conferma · format
       "perfetto così, la tabella è leggibile"
```

**Read-only, ed è voluto.** In Fase 0 si guardano i dati e basta: il tuner che
propone versioni di prompt parte solo dopo tre settimane di raccolta e un ok
esplicito di Alessandro sui numeri. Se l'utente chiede di applicare una
correzione al prompt, si usa `/agent update` a mano — non c'è (ancora) un
percorso automatico, e prometterlo sarebbe falso.

La cattura è server-side: nessuna istruzione va aggiunta ai prompt degli
agenti, e non serve che l'utente dica "registra questo feedback". Se non
compare nulla, o non ci sono stati giudizi espliciti, o le sessioni non sono
state digerite.

## Important rules

- **Owner-only writes:** non puoi modificare agenti di altri tenant (RLS lo blocca). Per modificare il tuo, devi essere `owner_tenant_id = current tenant`.
- **System prompt è grosso:** quando aggiorni, mostra sempre la diff in chars + preview di 200 char dei primi 200 char dopo l'update (o del testo proposto, se aspetta la conferma).
- **Versioning v4.1.0:** ogni modifica applicata al `system_prompt` crea automaticamente una nuova riga in `agent_versions` (append-only). Le altre modifiche (name, role, descriptions) NON creano una version. Storage attivo + restore UI da v4.1, UI di history visuale rimane TBD v4.2.
- **Marketplace visibility:** `public` = visibile a tutti i tenant via `list_marketplace_agents`. `private` = solo il tenant. Cambio di visibility è reversibile in qualsiasi momento.
- **Archive vs Delete:** in v3.5.0 c'è solo soft-delete (archive). Hard-delete via SQL admin se serve davvero (audit log conserva).

## Cosa NON fa

- ❌ Non modifica agenti di altri tenant (RLS blocca)
- ❌ Non gestisce link a moduli/capabilities/knowledge — UI dedicata TBD v4.2
- ❌ Non clone-from-marketplace — se vuoi adottare un agente public di un altro tenant, lo invochi direttamente con `invoke_agent` (la sua identità resta del publisher)
- ❌ Knowledge upload (PDF/URL) — TBD v4.2

## Edge cases

- **Slug duplicato:** error 23505 → suggerire variante (`cassia-2`)
- **Agente in stato draft + visibility=public:** legalmente accettato (moltiplica `agents_catalog` view che filtra `status=active`, quindi nel marketplace non si vede). Status=active per renderlo visibile pubblicamente.
- **system_prompt < 20 chars:** Zod validation fallisce → suggerire prompt più ricco
