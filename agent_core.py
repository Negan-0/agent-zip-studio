import json
import os
import shutil
import subprocess
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple
from openai import OpenAI


@dataclass
class ProviderConfig:
    name: str
    base_url: str
    api_key: str
    model: str


def build_providers_from_env() -> List[ProviderConfig]:
    providers: List[ProviderConfig] = []

    if os.getenv("GEMINI_API_KEY"):
        providers.append(
            ProviderConfig(
                name="gemini",
                base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
                api_key=os.environ["GEMINI_API_KEY"].strip(),
                model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
            )
        )

    if os.getenv("GROQ_API_KEY"):
        providers.append(
            ProviderConfig(
                name="groq",
                base_url="https://api.groq.com/openai/v1",
                api_key=os.environ["GROQ_API_KEY"].strip(),
                model=os.getenv("GROQ_MODEL", "qwen/qwen3-32b").strip(),
            )
        )

    if os.getenv("OPENROUTER_API_KEY"):
        providers.append(
            ProviderConfig(
                name="openrouter",
                base_url="https://openrouter.ai/api/v1",
                api_key=os.environ["OPENROUTER_API_KEY"].strip(),
                model=os.getenv("OPENROUTER_MODEL", "openrouter/free").strip(),
            )
        )

    if not providers:
        raise RuntimeError(
            "Nessuna API key trovata. Configura almeno GEMINI_API_KEY, GROQ_API_KEY o OPENROUTER_API_KEY."
        )
    return providers


def call_llm_with_fallback(
    providers: List[ProviderConfig],
    system_prompt: str,
    user_prompt: str,
    timeout: float = 60.0,
) -> Tuple[str, str]:
    errors: List[str] = []

    for provider in providers:
        try:
            client = OpenAI(
                base_url=provider.base_url,
                api_key=provider.api_key,
                timeout=timeout,
            )
            response = client.chat.completions.create(
                model=provider.model,
                temperature=0.1,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            text = (response.choices[0].message.content or "").strip()
            if text:
                return text, provider.name
            errors.append(f"{provider.name}: risposta vuota")
        except Exception as exc:
            errors.append(f"{provider.name} ({provider.model}): {exc}")

    raise RuntimeError("Tutti i provider hanno fallito:\n" + "\n".join(errors))


def _parse_json_response(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        parts = cleaned.split("\n", 1)
        cleaned = parts[1] if len(parts) > 1 else ""
        if "```" in cleaned:
            cleaned = cleaned.rsplit("```", 1)[0]
    cleaned = cleaned.strip()
    return json.loads(cleaned)


class ProjectWorkspaceAgent:
    IGNORED_DIRS = {
        ".git",
        "__pycache__",
        "node_modules",
        ".gradle",
        "build",
        ".agent",
        ".venv",
        "venv",
    }

    def __init__(self, workspace_dir: str | Path = "./workspaces/current"):
        self.root = Path(workspace_dir)
        self.original_dir = self.root / "original"
        self.modified_dir = self.root / "modified"
        self.agent_dir = self.root / ".agent"
        self.state_file = self.agent_dir / "STATE.md"
        self.errors_file = self.agent_dir / "ERRORS.md"
        self.providers = build_providers_from_env()

    def _prepare_fresh_dirs(self) -> None:
        if self.root.exists():
            shutil.rmtree(self.root)
        self.original_dir.mkdir(parents=True, exist_ok=True)
        self.modified_dir.mkdir(parents=True, exist_ok=True)
        self.agent_dir.mkdir(parents=True, exist_ok=True)

    def _write_initial_memory(self, source_label: str) -> None:
        files = self.list_files()
        file_bullets = "\n".join(f"- `{f}`" for f in files) if files else "- (nessun file di testo rilevato)"
        self.state_file.write_text(
            "# Stato del Progetto\n\n"
            f"- Origine: {source_label}\n"
            f"- File rilevati: {len(files)}\n"
            "- Regola: `original/` non viene mai modificata; tutte le modifiche vengono scritte in `modified/`.\n\n"
            "## Elenco file iniziale\n"
            f"{file_bullets}\n\n"
            "## Cronologia modifiche\n",
            encoding="utf-8",
        )
        self.errors_file.write_text(
            "# Registro Errori e Soluzioni\n\n",
            encoding="utf-8",
        )

    def init_from_zip(self, zip_path: str | Path) -> None:
        zip_file = Path(zip_path)
        if not zip_file.exists():
            raise FileNotFoundError(f"File zip non trovato: {zip_file}")

        self._prepare_fresh_dirs()
        with zipfile.ZipFile(zip_file, "r") as zf:
            zf.extractall(self.original_dir)

        shutil.copytree(self.original_dir, self.modified_dir, dirs_exist_ok=True)
        self._write_initial_memory(f"ZIP `{zip_file.name}`")

    def init_from_github(self, repo_url: str, branch: str | None = None) -> None:
        self._prepare_fresh_dirs()
        cmd = ["git", "clone", "--depth", "1"]
        if branch:
            cmd.extend(["--branch", branch])
        cmd.extend([repo_url, str(self.original_dir)])

        subprocess.run(cmd, check=True)
        shutil.copytree(self.original_dir, self.modified_dir, dirs_exist_ok=True)
        branch_info = f" (branch `{branch}`)" if branch else ""
        self._write_initial_memory(f"GitHub `{repo_url}`{branch_info}")

    def list_files(self, max_bytes: int = 300_000) -> List[str]:
        if not self.modified_dir.exists():
            return []
        collected: List[str] = []
        for dirpath, dirnames, filenames in os.walk(self.modified_dir):
            dirnames[:] = [d for d in dirnames if d not in self.IGNORED_DIRS]
            for name in sorted(filenames):
                full_path = Path(dirpath) / name
                if full_path.is_file() and full_path.stat().st_size <= max_bytes:
                    rel = full_path.relative_to(self.modified_dir).as_posix()
                    collected.append(rel)
        return collected

    def read_files(self, rel_paths: List[str]) -> Dict[str, str]:
        result: Dict[str, str] = {}
        base = self.modified_dir.resolve()
        for rel in rel_paths:
            target = (self.modified_dir / rel).resolve()
            if base not in target.parents:
                continue
            if target.exists() and target.is_file():
                try:
                    result[rel] = target.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    continue
        return result

    def select_relevant_files(self, instruction: str, error_log: str = "", max_files: int = 6) -> List[str]:
        all_files = self.list_files()
        if len(all_files) <= max_files:
            return all_files

        state_text = self.state_file.read_text(encoding="utf-8") if self.state_file.exists() else ""
        system_prompt = (
            "Sei un agente analista di repository. Seleziona solo i file più rilevanti per svolgere "
            "il compito o diagnosticare l'errore.\n"
            "Rispondi ESCLUSIVAMENTE con un JSON valido:\n"
            '{"files": ["percorso/relativo1", "percorso/relativo2"]}'
        )
        user_prompt = (
            f"COMPITO:\n{instruction}\n\n"
            f"ERRORE:\n{error_log or 'Nessuno'}\n\n"
            f"STATO ATTUALE:\n{state_text[:3000]}\n\n"
            f"FILE DISPONIBILI (massimo {max_files}):\n{json.dumps(all_files, ensure_ascii=False)}"
        )

        try:
            raw, _ = call_llm_with_fallback(self.providers, system_prompt, user_prompt)
            parsed = _parse_json_response(raw)
            chosen = [f for f in parsed.get("files", []) if f in all_files]
            return chosen[:max_files] if chosen else all_files[:max_files]
        except Exception:
            return all_files[:max_files]

    def run_task(
        self,
        instruction: str,
        error_log: str = "",
        target_files: List[str] | None = None,
    ) -> str:
        if not self.modified_dir.exists():
            raise RuntimeError("Workspace non inizializzato. Esegui prima 'init' da zip o da GitHub.")

        all_files = self.list_files()
        selected_files = target_files if target_files else self.select_relevant_files(instruction, error_log)
        contents = self.read_files(selected_files)

        state_text = self.state_file.read_text(encoding="utf-8") if self.state_file.exists() else ""
        errors_text = self.errors_file.read_text(encoding="utf-8") if self.errors_file.exists() else ""

        system_prompt = (
            "Sei un agente sviluppatore. Ricevi lo stato del progetto, gli errori noti e il contenuto "
            "dei file rilevanti. Applica le modifiche richieste restituendo il contenuto completo "
            "dei soli file modificati e aggiornando la memoria del progetto.\n"
            "Rispondi ESCLUSIVAMENTE con un JSON valido con questa struttura:\n"
            "{\n"
            '  "summary": "sintesi breve delle modifiche",\n'
            '  "updated_files": {"percorso/relativo.ext": "contenuto completo aggiornato"},\n'
            '  "state_entry": "cosa è stato fatto e qual è il prossimo passo",\n'
            '  "error_entry": "nuovo errore riscontrato o risolto (oppure stringa vuota)"\n'
            "}"
        )

        user_prompt = (
            f"RICHIESTA:\n{instruction}\n\n"
            f"LOG ERRORE:\n{error_log or 'Nessuno'}\n\n"
            f"TUTTI I FILE DEL PROGETTO:\n{json.dumps(all_files, ensure_ascii=False)}\n\n"
            f"MEMORIA STATO:\n{state_text}\n\n"
            f"MEMORIA ERRORI:\n{errors_text}\n\n"
            f"FILE SELEZIONATI:\n{json.dumps(contents, ensure_ascii=False)}"
        )

        raw_response, used_provider = call_llm_with_fallback(self.providers, system_prompt, user_prompt)
        data = _parse_json_response(raw_response)

        updated_files: Dict[str, str] = data.get("updated_files", {})
        base = self.modified_dir.resolve()
        written_count = 0

        for rel_path, new_code in updated_files.items():
            dest = (self.modified_dir / rel_path).resolve()
            if base in dest.parents:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(new_code, encoding="utf-8")
                written_count += 1

        state_entry = (data.get("state_entry") or data.get("summary") or "Modifica applicata").strip()
        with self.state_file.open("a", encoding="utf-8") as sf:
            sf.write(f"- **[{used_provider}]** {state_entry}\n")

        error_entry = (data.get("error_entry") or "").strip()
        if error_entry:
            with self.errors_file.open("a", encoding="utf-8") as ef:
                ef.write(f"- **[{used_provider}]** {error_entry}\n")

        summary = (data.get("summary") or "Operazione completata").strip()
        return f"Provider usato: {used_provider} | File aggiornati: {written_count} | {summary}"

    def export_zip(self, out_zip: str | Path) -> Path:
        out_path = Path(out_zip)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for dirpath, dirnames, filenames in os.walk(self.modified_dir):
                dirnames[:] = [d for d in dirnames if d not in self.IGNORED_DIRS]
                for name in filenames:
                    full = Path(dirpath) / name
                    rel = full.relative_to(self.modified_dir).as_posix()
                    zf.write(full, arcname=rel)
        return out_path

    def export_patch(self, out_patch: str | Path) -> Path:
        patch_path = Path(out_patch)
        patch_path.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            ["git", "diff", "--no-index", str(self.original_dir), str(self.modified_dir)],
            capture_output=True,
            text=True,
        )
        diff_text = proc.stdout.replace(f"{self.original_dir}/", "a/").replace(
            f"{self.modified_dir}/", "b/"
        )
        patch_path.write_text(diff_text, encoding="utf-8")
        return patch_path
