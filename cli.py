import argparse
from dotenv import load_dotenv
from agent_core import ProjectWorkspaceAgent


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="CLI per Agente con memoria e cartelle original/modified")
    parser.add_argument("--workspace", default="./workspaces/current", help="Cartella workspace")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Inizializza workspace da GitHub o file .zip")
    src_group = p_init.add_mutually_exclusive_group(required=True)
    src_group.add_argument("--github", help="URL repository GitHub")
    src_group.add_argument("--zip", help="Percorso file .zip locale")
    p_init.add_argument("--branch", help="Branch GitHub opzionale")

    p_run = sub.add_parser("run", help="Esegue una modifica sui file rilevanti")
    p_run.add_argument("--task", required=True, help="Cosa vuoi modificare o implementare")
    p_run.add_argument("--error", default="", help="Eventuale messaggio o log di errore")
    p_run.add_argument("--files", nargs="*", help="Lista opzionale di file specifici")

    p_exp = sub.add_parser("export", help="Esporta lo zip modificato e il file patch")
    p_exp.add_argument("--out-zip", default="./output_modificato.zip", help="File .zip di output")
    p_exp.add_argument("--out-patch", default="./changes.patch", help="File .patch di output")

    args = parser.parse_args()
    agent = ProjectWorkspaceAgent(workspace_dir=args.workspace)

    if args.command == "init":
        if args.github:
            agent.init_from_github(args.github, branch=args.branch)
            print("Workspace inizializzato da GitHub:", args.github)
        elif args.zip:
            agent.init_from_zip(args.zip)
            print("Workspace inizializzato da ZIP:", args.zip)
    elif args.command == "run":
        esito = agent.run_task(instruction=args.task, error_log=args.error, target_files=args.files)
        print(esito)
    elif args.command == "export":
        z = agent.export_zip(args.out_zip)
        p = agent.export_patch(args.out_patch)
        print("ZIP esportato:", z)
        print("Patch esportata:", p)


if __name__ == "__main__":
    main()
  
