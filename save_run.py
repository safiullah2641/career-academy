import os, sys, shutil, subprocess

SRC = os.path.expanduser("~/career_academy")
DST = os.path.expanduser("~/Ali website")

def save_all():
    os.makedirs(DST, exist_ok=True)
    count = 0
    for root, dirs, files in os.walk(SRC):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            if f == "save_run.py":
                continue
            src_path = os.path.join(root, f)
            rel = os.path.relpath(src_path, SRC)
            dst_path = os.path.join(DST, rel)
            os.makedirs(os.path.dirname(dst_path), exist_ok=True)
            shutil.copy2(src_path, dst_path)
            count += 1
    print(f"Done! {count} files 'Ali website' folder mein save ho gayin.")

def restore_and_run():
    if not os.path.exists(DST):
        print("'Ali website' folder nahi mila.")
        return
    count = 0
    for root, dirs, files in os.walk(DST):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            src_path = os.path.join(root, f)
            rel = os.path.relpath(src_path, DST)
            dst_path = os.path.join(SRC, rel)
            os.makedirs(os.path.dirname(dst_path), exist_ok=True)
            shutil.copy2(src_path, dst_path)
            count += 1
    print(f"Done! {count} files wapas aa gayin. Website start ho rahi hai...")
    subprocess.run([sys.executable, os.path.join(SRC, "app.py")])

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1].lower() == "save":
        save_all()
    elif len(sys.argv) > 1 and sys.argv[1].lower() == "run":
        restore_and_run()
    else:
        print("Use: python save_run.py save   (save karne ke liye)")
        print("Use: python save_run.py run    (wapas la kar chalane ke liye)")
