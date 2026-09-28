# Les environnements virtuels Python (venv)

> Mémo pratique — CEJEF / Division Technique

---

## 1. À quoi ça sert

Quand tu fais `pip install flask`, le paquet s'installe **pour tout ton Python**. Deux problèmes arrivent vite :

- Le projet A a besoin de Flask 2, le projet B de Flask 3 → conflit.
- Tu ne sais plus quels paquets ton projet utilise vraiment, donc il ne démarre pas sur la machine du voisin.

Un **environnement virtuel** est un dossier contenant une copie isolée de Python et de ses paquets. Un projet = un venv. Tu peux le supprimer et le recréer en trente secondes sans rien casser ailleurs.

À savoir : `tkinter` fait partie de la bibliothèque standard, il est donc **toujours** disponible, venv ou pas. Un venv n'est utile que si tu installes des paquets externes (Flask, requests, mysql-connector…).

---

## 2. Créer et activer

Place-toi dans le dossier du projet, puis :

### Windows (PowerShell ou terminal VS Code)

```powershell
py -m venv .venv
.venv\Scripts\activate
```

### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Une fois activé, ton invite de commande commence par `(.venv)`. C'est le seul signe fiable que tu es bien dedans.

Pour vérifier :

```powershell
where python        # Windows  -> doit pointer vers .venv\Scripts\python.exe
which python        # Linux    -> doit pointer vers .venv/bin/python
```

Pour sortir :

```bash
deactivate
```

---

## 3. Le blocage classique sous Windows

À l'activation, PowerShell peut répondre :

```
impossible de charger le fichier .venv\Scripts\Activate.ps1,
car l'exécution de scripts est désactivée sur ce système
```

C'est une protection de Windows, pas une erreur de ta part. Deux solutions :

**Autoriser les scripts pour ton compte** (à faire une seule fois) :

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

**Ou contourner** en utilisant le terminal `cmd` au lieu de PowerShell :

```cmd
.venv\Scripts\activate.bat
```

---

## 4. Installer des paquets

Une fois le venv activé :

```bash
pip install flask flask-cors
```

Puis fige la liste pour que le projet soit reproductible :

```bash
pip freeze > requirements.txt
```

Sur une autre machine, il suffit alors de :

```bash
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

C'est la raison d'être du `requirements.txt` : il dit exactement quoi réinstaller.

---

## 5. Avec VS Code

1. Crée le venv (partie 2).
2. `Ctrl+Shift+P` → **Python: Select Interpreter**.
3. Choisis celui marqué `.venv` (VS Code le détecte automatiquement s'il est à la racine du projet).

À partir de là, chaque nouveau terminal VS Code s'active tout seul, et **F5** exécute ton script avec le bon Python. Si tu vois `(.venv)` dans le terminal, c'est réglé.

---

## 6. Git : ne jamais versionner le venv

Le dossier `.venv` pèse des dizaines de mégaoctets et ne fonctionne que sur la machine qui l'a créé. Il n'a rien à faire sur GitHub.

Crée un fichier `.gitignore` à la racine du dépôt :

```gitignore
# Environnement virtuel
.venv/
venv/
env/

# Fichiers compilés Python
__pycache__/
*.pyc

# VS Code
.vscode/
```

C'est **ce qu'il faut faire avant un `git add .`**, sinon tu pousses tout le venv sans t'en rendre compte.

Si c'est déjà arrivé :

```bash
git rm -r --cached .venv
git commit -m "Retrait du venv du dépôt"
```

Le `--cached` retire le dossier de git **sans** le supprimer de ton disque.

Ce qu'on versionne : le code, le `requirements.txt`, le `.gitignore`.
Ce qu'on ne versionne pas : le `.venv`, les `__pycache__`, les mots de passe.

---

## 7. Mémo

| Action | Windows | Linux / macOS |
|---|---|---|
| Créer | `py -m venv .venv` | `python3 -m venv .venv` |
| Activer | `.venv\Scripts\activate` | `source .venv/bin/activate` |
| Désactiver | `deactivate` | `deactivate` |
| Installer | `pip install <paquet>` | `pip install <paquet>` |
| Figer | `pip freeze > requirements.txt` | `pip freeze > requirements.txt` |
| Restaurer | `pip install -r requirements.txt` | `pip install -r requirements.txt` |
| Supprimer | supprimer le dossier `.venv` | `rm -rf .venv` |

Supprimer un venv ne casse rien : il se recrée avec deux commandes.
