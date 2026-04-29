from pathlib import Path

BASE_DIR = Path.cwd()

def create_directories():
    folders = [
        "modules",
        "services",
        "ui",
        "masters",
        "data",
        "input",
        "input/sales",
        "input/purchases",
        "output",
        "output/xml",
        "logs"
    ]

    for folder in folders:
        path = BASE_DIR / folder
        path.mkdir(parents=True, exist_ok=True)
        print(f"Created: {path}")

def main():
    print("Bootstrapping project folders...")
    create_directories()
    print("Folder structure ready.")

if __name__ == "__main__":
    main()