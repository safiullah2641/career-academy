import sys, os, json, base64, zlib, random, subprocess

STORE_FILE = os.path.expanduser("~/.academy_vault_store.json")

def load_store():
    if os.path.exists(STORE_FILE):
        with open(STORE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_store(data):
    with open(STORE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f)

def pack_project(project_dir):
    bundle = {}
    for root, dirs, files in os.walk(project_dir):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for fname in files:
            if fname == "vault.py":
                continue
            fpath = os.path.join(root, fname)
            rel = os.path.relpath(fpath, project_dir)
            with open(fpath, "rb") as f:
                bundle[rel] = base64.b64encode(f.read()).decode("ascii")
    raw = json.dumps(bundle).encode("utf-8")
    compressed = zlib.compress(raw)
    b64_payload = base64.b64encode(compressed).decode("ascii")
    code = str(random.randint(1000000000, 9999999999))
    store = load_store()
    store[code] = b64_payload
    save_store(store)
    return code, len(bundle)

def restore_and_run(code, project_dir):
    store = load_store()
    if code not in store:
        print("Code nahi mila! Sahi 10-digit code check karein.")
        return
    compressed = base64.b64decode(store[code].encode("ascii"))
    raw = zlib.decompress(compressed)
    bundle = json.loads(raw.decode("utf-8"))
    for rel, b64_data in bundle.items():
        out_path = os.path.join(project_dir, rel)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "wb") as f:
            f.write(base64.b64decode(b64_data.encode("ascii")))
    print(f"Data restore ho gaya ({len(bundle)} files). Server start ho raha hai...")
    subprocess.run([sys.executable, os.path.join(project_dir, "app.py")])

if __name__ == "__main__":
    proj = os.path.expanduser("~/career_academy")
    os.makedirs(proj, exist_ok=True)
    if len(sys.argv) >= 2 and sys.argv[1].lower() == "save":
        code, count = pack_project(proj)
        print("\n=========================================")
        print(f"Aapka Backup Code: {code}")
        print(f"Saved Files: {count}")
        print("Is code ko kahin likh kar save kar lein.")
        print("=========================================\n")
    elif len(sys.argv) >= 2 and sys.argv[1].isdigit():
        restore_and_run(sys.argv[1], proj)
    else:
        print("Istemaal:")
        print("  Save aur code lene ke liye:  python vault.py save")
        print("  Code se chalane ke liye:     python vault.py <CODE>")
