# Agent ZIP Studio

Sistema a più agenti con memoria persistente (`STATE.md` ed `ERRORS.md`), separazione tra cartella `original/` e `modified/`, selezione automatica dei file rilevanti e fallback tra provider AI (Gemini, Groq, OpenRouter).

## Installazione

```bash
pip install -r requirements.txt
cp .env.example .env
# Inserisci almeno una API key dentro .env
