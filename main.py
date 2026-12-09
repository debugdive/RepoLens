import asyncio
import os

from agent import (
    analyze_with_agent,
    audit_github_repo,
    audit_local_folder,
    investigate_local_error,
)


def get_repository() -> tuple[str, str]:
    """Get GitHub repository from the user in owner/repository format."""
    while True:
        repository = input("\nGitHub repository (owner/repository): ").strip()
        parts = [p for p in repository.strip("/ ").split("/") if p]
        if len(parts) == 2:
            return parts[0], parts[1]
        print("\nInvalid format.\nExample: microsoft/vscode")


def _print_audit(result: dict) -> None:
    scan = result["scan"]
    by_cat = scan["summary"]["by_category"]
    print(f"\nTarget: {result['target']} ({scan['files_scanned']} files scanned)")
    print(
        f"Errors: {by_cat.get('Error', 0)} | "
        f"Missing Values: {by_cat.get('Missing Value', 0)} | "
        f"Ambiguity: {by_cat.get('Ambiguity', 0)} | "
        f"Security: {by_cat.get('Security', 0)}"
    )
    print("\n--- AI Priority Summary ---")
    print(result["ai_summary"])
    if scan["findings"]:
        print("\n--- Top Suggested Checks ---")
        for item in scan["findings"][:10]:
            print(
                f"[{item['severity']} | {item['category']}] "
                f"{item['file']}:{item['line']} - {item['title']}\n"
                f"  Check: {item['suggested_check']}"
            )


def main() -> None:
    print("\n" + "=" * 60)
    print("                         REPOLENS")
    print("   Read-Only Error Advisor, Code & Security Auditor (Ollama)")
    print("=" * 60)
    print("\nChoose mode:")
    print("1. Local Folder — Error Check Helper")
    print("2. Local Folder — Full Code & Security Audit")
    print("3. GitHub Repo  — Full Code & Security Audit (OAuth/Token)")
    print("4. GitHub Repo  — Activity & Maintenance Investigation (MCP)")

    choice = input("\nEnter choice (1-4) [1]: ").strip() or "1"

    try:
        if choice == "1":
            folder = input(f"\nLocal folder path [{os.getcwd()}]: ").strip() or os.getcwd()
            error_text = input("\nPaste error or traceback:\n> ").strip()
            question = input("\nQuestion (optional):\n> ").strip()
            res = investigate_local_error(folder, error_text, question)
            print("\n" + "=" * 60)
            print(res["advice"])
            print("=" * 60)

        elif choice == "2":
            folder = input(f"\nLocal folder path [{os.getcwd()}]: ").strip() or os.getcwd()
            focus = input("\nOptional focus area:\n> ").strip()
            res = audit_local_folder(folder, focus_question=focus)
            _print_audit(res)

        elif choice == "3":
            owner, repo = get_repository()
            token = os.getenv("GITHUB_TOKEN", "") or input("\nGitHub OAuth/PAT token (leave blank for public): ").strip()
            focus = input("\nOptional focus area:\n> ").strip()
            res = audit_github_repo(owner, repo, token=token, focus_question=focus)
            _print_audit(res)

        elif choice == "4":
            owner, repo = get_repository()
            question = input("\nWhat should RepoLens investigate?\n> ").strip()
            if not question:
                question = "Identify potential engineering concerns in this repository."
            token = os.getenv("GITHUB_TOKEN", "")
            result = asyncio.run(analyze_with_agent(owner, repo, question, token=token))
            print("\nSelected MCP tools:", ", ".join(result["selected_tools"]))
            print("\n" + "=" * 60)
            print(result["answer"])
            print("=" * 60)

        else:
            print("Invalid choice.")

    except Exception as error:
        print("\nRepoLens encountered an error:")
        print(error)


if __name__ == "__main__":
    main()
