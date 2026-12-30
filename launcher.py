"""RAN Foresight 4D — lanceur « double-clic » (aucun terminal visible).

1re exécution : crée un environnement Python local (.venv) et installe les dépendances (fenêtre de progression).
Ensuite : démarre le serveur en local (127.0.0.1) et ouvre l'application dans le navigateur.

Options (tests / avancé) : --use-current  utilise l'interpréteur courant (pas de .venv)
                           --no-gui       pas de fenêtre      --no-browser  n'ouvre pas le navigateur

Created By Sabir MGALLES
"""
from __future__ import annotations

import os
import queue
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACK = ROOT / "backend"
DATA = ROOT / "data"
IS_WIN = os.name == "nt"
NO_WINDOW = 0x08000000 if IS_WIN else 0
ARGS = set(sys.argv[1:])
TITLE = "RAN Foresight 4D"
DATA.mkdir(exist_ok=True)

# pythonw n'a pas de stdout/stderr : on les redirige vers un journal
if sys.stdout is None or sys.stderr is None:
    _log = open(DATA / "launcher.log", "a", buffering=1, encoding="utf-8")
    sys.stdout = sys.stdout or _log
    sys.stderr = sys.stderr or _log


def venv_python(windowless: bool) -> Path:
    if IS_WIN:
        return ROOT / ".venv" / "Scripts" / ("pythonw.exe" if windowless else "python.exe")
    return ROOT / ".venv" / "bin" / "python"


def port_free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def already_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1.5) as r:
            return b"RAN Foresight" in r.read()
    except Exception:
        return False


def make_gui():
    if "--no-gui" in ARGS:
        return None
    try:
        import tkinter as tk
        from tkinter import scrolledtext
        return tk, scrolledtext
    except Exception:
        return None


def style_window(tk, root, w=520, h=300):
    root.title(TITLE)
    root.configure(bg="#0A1230")
    root.geometry(f"{w}x{h}")
    root.resizable(False, False)
    try:
        if not IS_WIN:
            root.iconphoto(True, tk.PhotoImage(file=str(ROOT / "assets" / "icon.png")))
        else:
            root.iconbitmap(str(ROOT / "assets" / "icon.ico"))
    except Exception:
        pass


# ------------------------------------------------------------------ installation (1re fois)
def install_and_relaunch():
    gui = make_gui()
    q: queue.Queue = queue.Queue()
    result = {"ok": None}

    def work():
        try:
            q.put("Création de l'environnement Python…")
            if not (ROOT / ".venv").exists():
                subprocess.check_call([sys.executable, "-m", "venv", str(ROOT / ".venv")], creationflags=NO_WINDOW)
            py = str(venv_python(False))
            q.put("Installation des dépendances (première fois seulement, quelques minutes)…")
            proc = subprocess.Popen(
                [py, "-m", "pip", "install", "--disable-pip-version-check", "-r", str(BACK / "requirements-run.txt")],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, creationflags=NO_WINDOW,
            )
            for line in proc.stdout:  # type: ignore[union-attr]
                q.put(line.rstrip())
            result["ok"] = proc.wait() == 0
        except Exception as e:  # noqa: BLE001
            q.put(f"Erreur : {e}")
            result["ok"] = False

    t = threading.Thread(target=work, daemon=True)
    t.start()

    if gui:
        tk, scrolledtext = gui
        root = tk.Tk()
        style_window(tk, root, 640, 360)
        tk.Label(root, text="Préparation de RAN Foresight 4D", bg="#0A1230", fg="#EAF3FF", font=("Segoe UI", 14, "bold")).pack(pady=(14, 2))
        tk.Label(root, text="Installation unique — ne fermez pas cette fenêtre.", bg="#0A1230", fg="#8FA4CC").pack()
        box = scrolledtext.ScrolledText(root, height=12, bg="#070D22", fg="#BFD2F2", insertbackground="#fff", relief="flat")
        box.pack(fill="both", expand=True, padx=14, pady=12)

        def poll():
            while not q.empty():
                box.insert("end", q.get() + "\n"); box.see("end")
            if result["ok"] is None:
                root.after(150, poll)
            else:
                root.destroy()
        poll()
        root.mainloop()
    else:
        t.join()
    t.join()
    if not result["ok"]:
        msg = "L'installation des dépendances a échoué. Vérifiez Internet puis relancez. Détails : data/launcher.log"
        print(msg)
        if gui:
            from tkinter import messagebox
            r = gui[0].Tk(); r.withdraw(); messagebox.showerror(TITLE, msg); r.destroy()
        sys.exit(1)
    subprocess.Popen([str(venv_python(True)), str(ROOT / "launcher.py"), *sys.argv[1:]], cwd=str(ROOT), creationflags=NO_WINDOW)
    sys.exit(0)


# ------------------------------------------------------------------ application
def run_app():
    port = int(os.getenv("NS_PORT", "8765"))
    for p in range(port, port + 20):
        if already_running(p):
            if "--no-browser" not in ARGS:
                webbrowser.open(f"http://127.0.0.1:{p}")
            return
        if port_free(p):
            port = p
            break

    secret = DATA / "secret.key"
    if not secret.exists():
        secret.write_text(secrets.token_hex(32))
    os.environ.setdefault("NS_JWT_SECRET", secret.read_text().strip())
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{(DATA / 'ran_foresight.db').as_posix()}")
    os.environ.setdefault("NS_CORS_ORIGINS", f"http://127.0.0.1:{port},http://localhost:{port}")
    sys.path.insert(0, str(BACK))
    os.chdir(BACK)

    import uvicorn

    config = uvicorn.Config("app.main:app", host="127.0.0.1", port=port, log_level="warning", log_config=None)
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True).start()
    url = f"http://127.0.0.1:{port}"
    t0 = time.time()
    while not server.started and time.time() - t0 < 120:
        time.sleep(0.3)
    if not server.started:
        print("Le serveur n'a pas démarré.")
        sys.exit(1)
    if "--no-browser" not in ARGS:
        webbrowser.open(url)

    gui = make_gui()
    if not gui:
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            server.should_exit = True
        return
    tk, _ = gui
    root = tk.Tk()
    style_window(tk, root, 440, 230)
    tk.Label(root, text="RAN Foresight 4D", bg="#0A1230", fg="#EAF3FF", font=("Segoe UI", 18, "bold")).pack(pady=(20, 0))
    tk.Label(root, text="Predictive Network Intelligence", bg="#0A1230", fg="#8FA4CC").pack()
    tk.Label(root, text="● En cours d'exécution", bg="#0A1230", fg="#20E3B2", font=("Segoe UI", 11, "bold")).pack(pady=(12, 0))
    tk.Label(root, text=url, bg="#0A1230", fg="#7FD6FF").pack()
    row = tk.Frame(root, bg="#0A1230"); row.pack(pady=14)
    tk.Button(row, text="Ouvrir l'application", command=lambda: webbrowser.open(url), bg="#2F9BFF", fg="white", relief="flat", padx=14, pady=6).pack(side="left", padx=6)
    tk.Button(row, text="Arrêter et quitter", command=root.destroy, bg="#1A2A5A", fg="white", relief="flat", padx=14, pady=6).pack(side="left", padx=6)
    tk.Label(root, text="Created By Sabir MGALLES", bg="#0A1230", fg="#8FA4CC", font=("Segoe UI", 9)).pack(side="bottom", pady=8)
    root.mainloop()
    server.should_exit = True
    time.sleep(0.8)


def deps_ok() -> bool:
    try:
        import fastapi, uvicorn, sqlalchemy, torch, jwt, bcrypt, scipy  # noqa: F401
        return True
    except Exception:
        return False


if __name__ == "__main__":
    in_venv = Path(sys.prefix).resolve() == (ROOT / ".venv").resolve()
    if "--use-current" in ARGS or in_venv:
        if not deps_ok():
            print("Dépendances manquantes dans l'environnement courant.")
            sys.exit(1)
        run_app()
    elif (ROOT / ".venv").exists() and venv_python(False).exists():
        subprocess.Popen([str(venv_python(True)), str(ROOT / "launcher.py"), *sys.argv[1:]], cwd=str(ROOT), creationflags=NO_WINDOW)
    else:
        install_and_relaunch()
