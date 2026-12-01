# -*- coding: utf-8 -*-
"""
==============================================================================
 POSTE DE SUPERVISION  -  la preuve que le jeu agit vraiment
 CEJEF / Division Technique  -  portes ouvertes ATRE
==============================================================================
A lancer sur le POSTE D'A COTE (NUC, PC portable ou Kali), PAS sur le serveur.

    py superviseur.py            (Windows)
    python3 superviseur.py       (Linux / Kali)

Python + Tkinter uniquement. Aucune dependance, aucun pip install.

------------------------------------------------------------------------------
 POURQUOI CE POSTE EXISTE
------------------------------------------------------------------------------
 Sur un seul ecran, un visiteur ne peut pas distinguer une VRAIE action d'une
 simple animation. Ce poste teste le serveur DEPUIS L'EXTERIEUR, par le reseau,
 sans rien savoir du jeu. Quand le visiteur allume le pare-feu, c'est une
 machine independante qui constate que l'acces se ferme.

 Deux niveaux d'information, volontairement distingues a l'ecran :

   MESURE ICI    sondes reseau reelles lancees par CE poste (la preuve)
                 ping ICMP, connexions TCP sur les ports du serveur

   RELEVE SERVEUR  etat lu sur le serveur et transmis par le canal de
                 supervision (le contexte : DNS, virus, droits NTFS, qui ne
                 se voient pas de l'exterieur)

 La distinction est affichee : on ne fait jamais passer un rapport pour une
 mesure.

------------------------------------------------------------------------------
 CE QUE RACONTENT LES SONDES
------------------------------------------------------------------------------
   Port 4444  service temoin volontairement expose
              pare-feu eteint -> OUVERT  (le poste recupere une banniere)
              pare-feu allume -> FILTRE  (plus aucune reponse)

   Port 3389  Bureau a distance, AUTORISE par la regle n°2 du jeu
              reste OUVERT meme pare-feu allume
              -> montre qu'un pare-feu ne coupe pas tout : il trie

   Ping ICMP  passe de repond a silencieux quand le pare-feu s'allume

 FERME et FILTRE ne sont pas la meme chose, et c'est toute la lecon :
   FERME  = le paquet est arrive, la machine a repondu "rien n'ecoute ici"
   FILTRE = le paquet a disparu, un pare-feu l'a avale sans repondre
==============================================================================
"""

import os
import re
import sys
import json
import math
import time
import socket
import ctypes
import random
import threading
import subprocess
import tkinter as tk
from tkinter import font as tkfont
from collections import deque

# =============================================================================
#  1. CONFIGURATION  -  A ADAPTER
# =============================================================================
CIBLE_IP = "192.168.100.51"    # IP du Windows Server qui fait tourner le jeu
CIBLE_NOM = "SRV-ATRE"         # nom affiche a l'ecran

PORT_TEMOIN = 4444             # service temoin expose (doit finir FILTRE)
PORT_CANAL  = 6000             # canal de supervision (doit rester OUVERT)
PORT_RDP    = 3389             # Bureau a distance (autorise par la regle n°2)

PERIODE_SONDE = 2.0            # secondes entre deux series de sondes
TIMEOUT_TCP   = 1.2            # au-dela, le port est considere FILTRE
TIMEOUT_PING  = 1.0

PLEIN_ECRAN = False            # True = demarre en plein ecran (F11 bascule)

# --- le schema du reseau (panneau en bas a gauche) ---
# "ports" : ports TCP qui prouvent qu'une machine est la meme quand son
# pare-feu bloque le ping. "moi": True sur la machine qui fait tourner ce
# programme : son cable est lu directement sur sa carte reseau.
# Les deux machines de l'infrastructure que le schema peut montrer en plus.
# Mets leur IP fixe entre les guillemets ; laissees vides, elles ne sont pas
# dessinees (aucune fausse alerte « debranche »).
IP_SAUVEGARDE = "192.168.100.3"   # serveur Proxmox Backup, ex. "192.168.100.3"
IP_NUC        = "192.168.100.85"   # le NUC qui pilote les deux VM en Bureau a distance

MACHINES = [
    {"nom": "Serveur Windows", "ip": CIBLE_IP,          "type": "serveur",
     "ports": [PORT_RDP, 445, PORT_CANAL], "role": "le jeu + le partage"},
    {"nom": "Poste client",    "ip": "192.168.100.52",  "type": "pc",
     "ports": [445, 139, 3389], "role": "l'employé", "moi": True},
    {"nom": "Hôte Proxmox",    "ip": "192.168.100.2",   "type": "proxmox",
     "ports": [8006, 22], "role": "fait tourner les 2 VM"},
]
if IP_SAUVEGARDE:
    MACHINES.append({"nom": "Sauvegarde", "ip": IP_SAUVEGARDE, "type": "serveur",
                     "ports": [8007, 22], "role": "Proxmox Backup"})
if IP_NUC:
    MACHINES.append({"nom": "NUC", "ip": IP_NUC, "type": "pc",
                     "ports": [3389, 445], "role": "pilote en bureau à distance"})
NOM_SWITCH     = "Point d'accès"
# les 6 missions du jeu, dans l'ordre du menu des quetes
MISSIONS_JEU = [("firewall", "Pare-feu"), ("dns", "DNS"), ("cables", "Câblage"),
                ("malware", "Virus"), ("ntfs", "Droits"), ("apps", "Applis")]
PERIODE_SCHEMA = 2.0           # secondes entre deux tests du schema
TIMEOUT_SCHEMA = 0.8
HISTO          = 60            # points des courbes debit / CPU / GPU
MODE_TEST      = "--test" in sys.argv   # schema et compteurs simules

def session_bureau_distance():
    """Vrai quand l'ecran est affiche par Bureau a distance (le NUC qui
    pilote les machines). On anime alors moins souvent : chaque image
    voyage sur le reseau, et le jeu reste fluide."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.user32.GetSystemMetrics(0x1000))  # SM_REMOTESESSION
    except Exception:
        return os.environ.get("SESSIONNAME", "").upper().startswith("RDP")


BUREAU_DISTANCE = session_bureau_distance()

# =============================================================================


# =============================================================================
#  2. LES SONDES  -  de vraies mesures reseau, rien de simule
# =============================================================================
def sonde_tcp(ip, port, timeout=TIMEOUT_TCP, lire_banniere=True):
    """Teste un port TCP et distingue OUVERT / FERME / FILTRE.

    C'est exactement ce que fait nmap :
      - connexion acceptee          -> OUVERT
      - RST recu (refus immediat)   -> FERME  (joignable, rien n'ecoute)
      - aucune reponse (timeout)    -> FILTRE (un pare-feu avale le paquet)
    """
    debut = time.perf_counter()
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((ip, port))
        ms = (time.perf_counter() - debut) * 1000
        banniere = ""
        if lire_banniere:
            try:
                s.settimeout(0.5)
                banniere = s.recv(160).decode("utf-8", "ignore").strip()
            except Exception:
                pass
        return {"etat": "OUVERT", "ms": ms,
                "detail": banniere or "connexion acceptée"}
    except socket.timeout:
        return {"etat": "FILTRE", "ms": timeout * 1000,
                "detail": "aucune réponse — le paquet a été avalé"}
    except ConnectionRefusedError:
        return {"etat": "FERME", "ms": (time.perf_counter() - debut) * 1000,
                "detail": "refus immédiat (RST) — joignable, rien n'écoute"}
    except OSError as e:
        msg = str(e)
        # sous Linux, un DROP renvoie parfois EHOSTUNREACH plutot qu'un timeout
        if "unreachable" in msg.lower() or getattr(e, "errno", 0) in (113, 101):
            return {"etat": "FILTRE", "ms": (time.perf_counter() - debut) * 1000,
                    "detail": "hôte injoignable — bloqué en chemin"}
        return {"etat": "ERREUR", "ms": 0, "detail": msg[:70]}
    finally:
        try:
            s.close()
        except Exception:
            pass


def sonde_ping(ip, timeout=TIMEOUT_PING):
    """Ping ICMP. Windows Firewall bloque l'ICMP entrant quand il s'allume."""
    if os.name == "nt":
        cmd = ["ping", "-n", "1", "-w", str(int(timeout * 1000)), ip]
        creation = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        cmd = ["ping", "-c", "1", "-W", str(max(1, int(timeout))), ip]
        creation = 0
    debut = time.perf_counter()
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout + 2, creationflags=creation)
        ms = (time.perf_counter() - debut) * 1000
        # sortie lue en octets : ping ecrit des accents dans la page de code
        # de la console, ce que Python 3.15 (UTF-8 par defaut) refuse de lire
        sortie = (r.stdout or b"").decode("utf-8", "replace")
        if r.returncode == 0 and "ttl" in sortie.lower():
            return {"etat": "REPOND", "ms": ms, "detail": "écho ICMP reçu"}
        return {"etat": "SILENCE", "ms": ms,
                "detail": "aucun écho — ICMP bloqué ou hôte éteint"}
    except Exception as e:
        return {"etat": "ERREUR", "ms": 0, "detail": str(e)[:70]}


def interroger_canal(ip, port=PORT_CANAL, timeout=1.5):
    """Demande au serveur son etat reel (DNS, virus, droits NTFS...).

    Ces valeurs ne sont PAS mesurables depuis l'exterieur : c'est le serveur
    qui les relit sur lui-meme au moment de la demande, puis les transmet.
    L'ecran les affiche donc comme un RELEVE, jamais comme une mesure.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((ip, port))
        s.sendall(b"STATUS\n")
        morceaux = b""
        s.settimeout(timeout)
        while b"\n" not in morceaux and len(morceaux) < 8192:
            bloc = s.recv(2048)
            if not bloc:
                break
            morceaux += bloc
        ligne = morceaux.split(b"\n", 1)[0].decode("utf-8", "ignore")
        return json.loads(ligne) if ligne else None
    except Exception:
        return None
    finally:
        try:
            s.close()
        except Exception:
            pass


# =============================================================================
#  2 bis. SONDES DU SCHEMA ET COMPTEURS LOCAUX  (debit, CPU, GPU de ce poste)
# =============================================================================
WINDOWS = os.name == "nt"
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _run(args, timeout=4):
    try:
        r = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout, creationflags=SANS_FENETRE)
        return r.returncode, (r.stdout or b"").decode("utf-8", "replace")
    except Exception:
        return 1, ""


def ping(ip, timeout=TIMEOUT_SCHEMA):
    if WINDOWS:
        cmd = ["ping", "-n", "1", "-w", str(int(timeout * 1000)), ip]
    else:
        cmd = ["ping", "-c", "1", "-W", str(max(1, int(round(timeout)))), ip]
    code, out = _run(cmd, timeout + 2)
    return code == 0 and "ttl" in out.lower()


def port_repond(ip, port, timeout=TIMEOUT_SCHEMA):
    """OUVERT ou FERMÉ = la machine a répondu. Timeout = silence."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((ip, port))
        return True
    except ConnectionRefusedError:
        return True            # refus immédiat : elle est là
    except Exception:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


def joignable(machine):
    """(branchée ?, comment on le sait, latence ms)."""
    debut = time.perf_counter()
    if ping(machine["ip"]):
        return True, "ping", (time.perf_counter() - debut) * 1000
    for port in machine.get("ports", []):
        debut = time.perf_counter()
        if port_repond(machine["ip"], port):
            return True, "port %d" % port, (time.perf_counter() - debut) * 1000
    return False, "aucune réponse", 0.0


def lien_local():
    """L'état du câble de CE poste, lu sur la carte réseau.

    Renvoie (branché, nom de la carte, vitesse)."""
    if WINDOWS:
        code, out = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                          "Get-NetAdapter -Physical | Where-Object { $_.MediaType "
                          "-notmatch 'Wireless|802.11' -or $_.Status -eq 'Up' } | "
                          "Sort-Object ifIndex | ForEach-Object { "
                          "\"$($_.Name)|$($_.Status)|$($_.LinkSpeed)\" }"], 8)
        cartes = [l.split("|") for l in out.splitlines() if "|" in l]
        if not cartes:
            return None, "?", ""
        for nom, statut, vitesse in cartes:
            if statut.strip().lower() == "up":
                return True, nom.strip(), vitesse.strip()
        nom, statut, vitesse = cartes[0]
        return False, nom.strip(), ""
    # Linux : /sys/class/net/<iface>/carrier
    try:
        for iface in sorted(os.listdir("/sys/class/net")):
            if iface == "lo" or iface.startswith(("docker", "veth", "br-")):
                continue
            with open("/sys/class/net/%s/carrier" % iface) as f:
                if f.read().strip() == "1":
                    try:
                        v = int(open("/sys/class/net/%s/speed" % iface).read().strip())
                        vitesse = ("%d Mb/s" % v) if v > 0 else ""
                    except Exception:
                        vitesse = ""
                    return True, iface, vitesse
        return False, "eth", ""
    except Exception:
        return None, "?", ""


# =============================================================================
#  3. COMPTEURS LOCAUX  -  débit, CPU, GPU de la machine où ça tourne
# =============================================================================
class Compteurs:
    def __init__(self):
        self._net = None          # (t, octets reçus, octets envoyés)
        self._cpu = None          # (idle, total) précédent
        self.gpu_source = None    # "nvidia", "windows", "aucun"

    # ---- débit réseau -------------------------------------------------------
    def _octets(self):
        if WINDOWS:
            # netstat -e : rapide, sans PowerShell. La ligne "Octets"/"Bytes"
            # porte deux nombres : reçus, envoyés.
            code, out = _run(["netstat", "-e"], 5)
            for ligne in out.splitlines():
                if ligne.strip().lower().startswith(("octets", "bytes")):
                    nombres = re.findall(r"\d+", ligne)
                    if len(nombres) >= 2:
                        return int(nombres[0]), int(nombres[1])
            return None
        try:
            rx = tx = 0
            with open("/proc/net/dev") as f:
                for ligne in f.readlines()[2:]:
                    nom, data = ligne.split(":", 1)
                    if nom.strip() == "lo":
                        continue
                    champs = data.split()
                    rx += int(champs[0])
                    tx += int(champs[8])
            return rx, tx
        except Exception:
            return None

    def debit(self):
        """(reçu, envoyé) en octets/s, ou None au premier appel."""
        o = self._octets()
        t = time.perf_counter()
        if o is None:
            return None
        prec, self._net = self._net, (t, o[0], o[1])
        if prec is None:
            return None
        dt = max(.2, t - prec[0])
        return (max(0, o[0] - prec[1]) / dt, max(0, o[1] - prec[2]) / dt)

    # ---- CPU ----------------------------------------------------------------
    def cpu(self):
        """Pourcentage d'utilisation depuis le dernier appel (0-100)."""
        if WINDOWS:
            try:
                class FT(ctypes.Structure):
                    _fields_ = [("lo", ctypes.c_uint32), ("hi", ctypes.c_uint32)]
                idle, kern, user = FT(), FT(), FT()
                ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle),
                                                      ctypes.byref(kern),
                                                      ctypes.byref(user))
                v = lambda x: (x.hi << 32) | x.lo
                i, total = v(idle), v(kern) + v(user)
            except Exception:
                return None
        else:
            try:
                with open("/proc/stat") as f:
                    champs = [int(x) for x in f.readline().split()[1:]]
                i, total = champs[3] + champs[4], sum(champs)
            except Exception:
                return None
        prec, self._cpu = self._cpu, (i, total)
        if prec is None or total == prec[1]:
            return None
        return max(0.0, min(100.0, 100.0 * (1 - (i - prec[0]) / (total - prec[1]))))

    # ---- GPU ----------------------------------------------------------------
    def gpu(self):
        """Pourcentage GPU, ou None si pas de GPU mesurable."""
        if self.gpu_source in (None, "nvidia"):
            code, out = _run(["nvidia-smi", "--query-gpu=utilization.gpu",
                              "--format=csv,noheader,nounits"], 4)
            if code == 0 and out.strip():
                self.gpu_source = "nvidia"
                try:
                    return float(out.strip().splitlines()[0])
                except ValueError:
                    pass
            elif self.gpu_source == "nvidia":
                self.gpu_source = None
        if WINDOWS and self.gpu_source in (None, "windows"):
            code, out = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                              "try { (Get-Counter '\\GPU Engine(*engtype_3D)\\Utilization "
                              "Percentage' -ErrorAction Stop).CounterSamples | "
                              "Measure-Object CookedValue -Sum | "
                              "Select-Object -ExpandProperty Sum } catch { 'NA' }"], 8)
            v = out.strip().replace(",", ".")
            if v and v != "NA":
                self.gpu_source = "windows"
                try:
                    return max(0.0, min(100.0, float(v)))
                except ValueError:
                    pass
        self.gpu_source = "aucun"
        return None



class SimulationSchema:
    """Scenario pour voir les panneaux sans reseau (--test)."""

    def __init__(self):
        self.t0 = time.time()

    def releve(self):
        t = time.time() - self.t0
        cycle = int(t / 8) % 4
        machines = []
        for i, m in enumerate(MACHINES):
            ok = not (cycle == 1 and i == 1) and not (cycle == 3 and i == 2)
            ok = ok and not (cycle == 2 and m.get("moi"))
            machines.append({"ok": ok, "via": "ping" if ok else "aucune réponse",
                             "ms": random.uniform(0.3, 2.5) if ok else 0})
        return {"machines": machines,
                "lien": (cycle not in (1, 2), "Ethernet", "1 Gbps"),
                "debit": (random.uniform(2e4, 3e6) * (1 + math.sin(t / 3)),
                          random.uniform(1e4, 8e5)),
                "cpu": 25 + 20 * math.sin(t / 2) + random.uniform(-4, 4),
                "gpu": 10 + 8 * math.sin(t / 5) + random.uniform(-2, 2)}


class CollecteurSchema(threading.Thread):
    """Deuxieme thread : les tests du schema et les compteurs. Separe du
    collecteur principal pour qu'une machine debranchee (3 s de timeouts)
    ne ralentisse jamais les sondes du serveur."""

    def __init__(self, file):
        super().__init__(daemon=True)
        self.file = file
        self.actif = True
        self.compteurs = Compteurs()
        self.simulation = SimulationSchema() if MODE_TEST else None

    def run(self):
        while self.actif:
            debut = time.perf_counter()
            if self.simulation:
                r = self.simulation.releve()
            else:
                r = {"machines": [], "lien": lien_local(),
                     "debit": self.compteurs.debit(), "cpu": self.compteurs.cpu(),
                     "gpu": self.compteurs.gpu()}
                for m in MACHINES:
                    ok, via, ms = joignable(m)
                    r["machines"].append({"ok": ok, "via": via, "ms": ms})
            self.file.append(r)
            reste = PERIODE_SCHEMA - (time.perf_counter() - debut)
            if reste > 0:
                time.sleep(reste)


# =============================================================================
#  3. THEME  -  salle de supervision, volontairement sombre
#     (contraste avec l'app administrateur, claire et rose : sur un ecran
#      partage, on distingue immediatement les deux cotes)
# =============================================================================
class T:
    FOND     = "#070b14"
    FOND2    = "#0c1322"
    PANNEAU  = "#0f1728"
    PANNEAU2 = "#141f36"
    LIGNE    = "#22304f"
    ARETE    = "#2c3c60"

    TXT  = "#e8eefb"
    TXT2 = "#93a3bd"
    TXT3 = "#5d6b85"

    CYAN   = "#22d3ee"
    VERT   = "#22c55e"
    VERT_F = "#0d2a1b"
    ROUGE  = "#f43f5e"
    ROUGE_F = "#2b1220"
    AMBRE  = "#f59e0b"
    AMBRE_F = "#2a1f09"
    VIOLET = "#a855f7"
    BLANC  = "#ffffff"

    # couleur par etat de sonde
    ETATS = {
        "OUVERT":  ROUGE,      # un port ouvert vers l'exterieur = exposition
        "FERME":   AMBRE,
        "FILTRE":  VERT,       # filtre = le pare-feu fait son travail
        "REPOND":  AMBRE,
        "SILENCE": VERT,
        "ERREUR":  TXT3,
        "?":       TXT3,
        "VALIDÉ":  VERT,       # missions du jeu (câblage, virus)
        "À FAIRE": AMBRE,
        "ATTENTE": TXT3,
    }

    polices = {}

    @classmethod
    def init(cls, k=1.0):
        UI, MONO = "Segoe UI", "Consolas"

        def t(n):
            return max(7, int(round(n * k)))

        cls.polices = {
            "geant":  tkfont.Font(family=UI, size=t(30), weight="bold"),
            "titre":  tkfont.Font(family=UI, size=t(17), weight="bold"),
            "gros":   tkfont.Font(family=UI, size=t(14), weight="bold"),
            "h2":     tkfont.Font(family=UI, size=t(11), weight="bold"),
            "h3":     tkfont.Font(family=UI, size=t(10), weight="bold"),
            "base":   tkfont.Font(family=UI, size=t(10)),
            "petit":  tkfont.Font(family=UI, size=t(9)),
            "mini":   tkfont.Font(family=UI, size=t(8), weight="bold"),
            "mono":   tkfont.Font(family=MONO, size=t(9)),
            "mono_p": tkfont.Font(family=MONO, size=t(8)),
        }

    @classmethod
    def f(cls, nom):
        return cls.polices[nom]


# =============================================================================
#  4. OUTILS GRAPHIQUES
# =============================================================================
def pts_rrect(x1, y1, x2, y2, r):
    r = max(0, min(r, abs(x2 - x1) / 2, abs(y2 - y1) / 2))
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
            x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]


def rrect(cv, x1, y1, x2, y2, r=10, **kw):
    return cv.create_polygon(pts_rrect(x1, y1, x2, y2, r), smooth=True, **kw)


def melange_couleur(c1, c2, t):
    """Interpolation entre deux couleurs hexa (pour les fondus)."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Moteur:
    """Une seule boucle d'animation pour tout l'ecran.

    Le temps est mesure en secondes reelles : les animations durent pareil
    quelle que soit la machine, et un seul minuteur Tk tourne.
    """

    def __init__(self, widget, fps=50):
        self.widget = widget
        self.periode = max(10, int(1000 / fps))
        self.taches = {}
        self.job = None
        self._n = 0

    def animer(self, duree, maj, fin=None, cle=None):
        if cle is None:
            self._n += 1
            cle = "_a%d" % self._n
        self.taches[cle] = {"t0": time.perf_counter(), "d": max(.02, duree),
                            "maj": maj, "fin": fin}
        if self.job is None:
            self.job = self.widget.after(self.periode, self._tick)

    def boucle(self, maj, cle):
        """Animation sans fin (pulsation du verdict)."""
        self.taches[cle] = {"t0": time.perf_counter(), "d": None, "maj": maj,
                            "fin": None}
        if self.job is None:
            self.job = self.widget.after(self.periode, self._tick)

    def arreter(self, cle):
        self.taches.pop(cle, None)

    def tout_arreter(self):
        self.taches.clear()
        if self.job is not None:
            try:
                self.widget.after_cancel(self.job)
            except Exception:
                pass
            self.job = None

    def _tick(self):
        self.job = None
        maintenant = time.perf_counter()
        for cle, t in list(self.taches.items()):
            try:
                if t["d"] is None:
                    t["maj"](maintenant - t["t0"])
                    continue
                avance = min(1.0, (maintenant - t["t0"]) / t["d"])
                t["maj"](avance)
                if avance >= 1.0:
                    self.taches.pop(cle, None)
                    if t["fin"]:
                        t["fin"]()
            except tk.TclError:
                self.taches.pop(cle, None)
        if self.taches:
            self.job = self.widget.after(self.periode, self._tick)


# =============================================================================
#  4 bis. SCHEMA DU RESEAU ET COURBES  (dessines sur le meme canvas)
# =============================================================================
def fmt_debit(o):
    """octets/s -> texte lisible."""
    if o is None:
        return "—"
    b = o * 8
    for unite, div in (("Gb/s", 1e9), ("Mb/s", 1e6), ("kb/s", 1e3)):
        if b >= div:
            return "%.1f %s" % (b / div, unite)
    return "%.0f b/s" % b


# =============================================================================
#  7. LE SCHÉMA DU RÉSEAU  -  dessiné, pas écrit
# =============================================================================
class Schema:
    """Switch au centre, machines en arc au-dessus, câbles entre les deux."""

    def __init__(self, cv, p, x1, y1, x2, y2):
        self.cv, self.p = cv, p
        self.x1, self.y1, self.x2, self.y2 = x1, y1, x2, y2
        self.noeuds = []
        self.etat = {}          # index -> bool
        self.lien_local = None
        self._dessiner()

    # ---- icônes -------------------------------------------------------------
    def _icone(self, kind, x, y, tag):
        """Une machine dessinée en formes simples, dans un carré de 64 px."""
        cv, p = self.cv, self.p
        s = p(32)
        if kind == "serveur":
            # tour serveur : rectangle haut avec 3 tiroirs et des leds
            rrect(cv, x - s * .6, y - s, x + s * .6, y + s, p(6), fill="#1b2540",
                  outline="#3a4a70", width=2, tags=tag)
            for k in range(3):
                yy = y - s * .7 + k * s * .62
                cv.create_rectangle(x - s * .45, yy, x + s * .45, yy + s * .42,
                                    fill="#0f1728", outline="#2c3c60", tags=tag)
                cv.create_oval(x + s * .25, yy + s * .13, x + s * .35, yy + s * .28,
                               fill=T.VERT, outline="", tags=(tag, tag + "led"))
        elif kind == "proxmox":
            # boîtier avec trois "VM" empilées dedans
            rrect(cv, x - s, y - s * .75, x + s, y + s * .75, p(6), fill="#1b2540",
                  outline="#3a4a70", width=2, tags=tag)
            for k in range(3):
                xx = x - s * .72 + k * s * .5
                cv.create_rectangle(xx, y - s * .45, xx + s * .4, y + s * .1,
                                    fill="#0f1728", outline=T.CYAN, tags=tag)
            cv.create_text(x, y + s * .42, text="VM  VM  VM", font=T.f("mini"),
                           fill=T.TXT3, tags=tag)
        else:
            # écran + pied
            rrect(cv, x - s, y - s * .8, x + s, y + s * .4, p(5), fill="#1b2540",
                  outline="#3a4a70", width=2, tags=tag)
            cv.create_rectangle(x - s * .85, y - s * .65, x + s * .85, y + s * .25,
                                fill="#0f1728", outline="", tags=(tag, tag + "ecran"))
            cv.create_rectangle(x - s * .12, y + s * .4, x + s * .12, y + s * .65,
                                fill="#3a4a70", outline="", tags=tag)
            cv.create_rectangle(x - s * .5, y + s * .65, x + s * .5, y + s * .78,
                                fill="#3a4a70", outline="", tags=tag)

    def _dessiner(self):
        cv, p = self.cv, self.p
        x1, y1, x2, y2 = self.x1, self.y1, self.x2, self.y2
        rrect(cv, x1, y1, x2, y2, p(14), fill=T.PANNEAU, outline=T.LIGNE)
        cv.create_text(x1 + p(18), y1 + p(18), anchor="w", text="SCHÉMA DU RÉSEAU",
                       font=T.f("mini"), fill=T.CYAN)
        cv.create_text(x2 - p(18), y1 + p(18), anchor="e", font=T.f("mini"),
                       fill=T.TXT3, text="testé toutes les %g s" % PERIODE_SCHEMA)

        # le switch : barre avec des ports
        n = len(MACHINES)
        sx, sy = (x1 + x2) / 2, y2 - p(70)
        sw, sh = max(p(180), p(60) * n), p(36)
        self.switch = rrect(cv, sx - sw / 2, sy - sh / 2, sx + sw / 2, sy + sh / 2,
                            p(8), fill="#1b2540", outline="#3a4a70", width=2)
        self.ports = []
        for i in range(n):
            px = sx - sw / 2 + sw * (i + 1) / (n + 1)
            cv.create_rectangle(px - p(9), sy - p(8), px + p(9), sy + p(8),
                                fill="#0f1728", outline="#2c3c60")
            self.ports.append((px, sy - sh / 2))
        cv.create_text(sx, sy + sh / 2 + p(14), text=NOM_SWITCH, font=T.f("h3"),
                       fill=T.TXT)

        # les machines, réparties en largeur au-dessus
        my = y1 + p(110)
        self.cables, self.noeuds = [], []
        for i, m in enumerate(MACHINES):
            mx = x1 + (x2 - x1) * (i + 1) / (n + 1)
            tag = "m%d" % i
            px, py = self.ports[i]
            # câble : part sous le texte de la machine, descend droit, puis
            # rejoint son port du switch ; une croix rouge le coupe quand
            # la machine est débranchée
            haut = my + p(96)
            cable = cv.create_line(mx, haut, mx, haut + p(40), px, py - p(12),
                                   px, py, fill=T.TXT3, width=p(4),
                                   capstyle="round", joinstyle="round", smooth=False)
            cx, cy = mx, haut + p(22)      # sur le segment vertical, sous la machine
            # la coupure : une croix dessinée (pas un caractère, pour être sûr
            # qu'elle s'affiche partout) sur un disque sombre
            d = p(11)
            coupure = "coupe%d" % i
            cv.create_oval(cx - d - p(4), cy - d - p(4), cx + d + p(4), cy + d + p(4),
                           fill=T.PANNEAU, outline=T.ROUGE, width=2,
                           state="hidden", tags=coupure)
            cv.create_line(cx - d, cy - d, cx + d, cy + d, fill=T.ROUGE, width=p(4),
                           capstyle="round", state="hidden", tags=coupure)
            cv.create_line(cx - d, cy + d, cx + d, cy - d, fill=T.ROUGE, width=p(4),
                           capstyle="round", state="hidden", tags=coupure)
            etiq = cv.create_text(cx + p(22), cy, anchor="w", text="DÉBRANCHÉ",
                                  font=T.f("mini"), fill=T.ROUGE, state="hidden")
            self.cables.append((cable, coupure, etiq))
            self._icone(m.get("type", "pc"), mx, my, tag)
            nom = cv.create_text(mx, my - p(56), text=m["nom"], font=T.f("h3"),
                                 fill=T.TXT)
            cv.create_text(mx, my - p(40), text=m["ip"], font=T.f("mono"), fill=T.TXT3)
            cv.create_text(mx, my + p(50), text=m.get("role", ""),
                           font=T.f("petit"), fill=T.TXT3)
            statut = cv.create_text(mx, my + p(68), text="…", font=T.f("mini"),
                                    fill=T.TXT3)
            self.noeuds.append({"tag": tag, "nom": nom, "statut": statut,
                                "x": mx, "y": my})

        # bandeau d'alerte, caché par défaut
        self.alerte_fond = rrect(cv, x1 + p(18), y2 - p(24), x2 - p(18), y2 - p(4),
                                 p(6), fill=T.ROUGE, outline="", state="hidden")
        self.alerte_txt = cv.create_text((x1 + x2) / 2, y2 - p(14), text="",
                                         font=T.f("h3"), fill="#ffffff",
                                         state="hidden")

    # ---- mise à jour --------------------------------------------------------
    def maj(self, machines, lien):
        cv, p = self.cv, self.p
        debranches = []
        for i, (m, r) in enumerate(zip(MACHINES, machines)):
            ok = r["ok"]
            if m.get("moi") and lien and lien[0] is not None:
                # pour ce poste, la vérité vient de sa carte réseau
                ok = bool(lien[0])
            cable, coupure, etiq = self.cables[i]
            noeud = self.noeuds[i]
            precedent = self.etat.get(i)
            self.etat[i] = ok
            if ok:
                cv.itemconfigure(cable, fill=T.VERT, dash=())
                cv.itemconfigure(coupure, state="hidden")
                cv.itemconfigure(etiq, state="hidden")
                cv.itemconfigure(noeud["tag"] + "led", fill=T.VERT)
                cv.itemconfigure(noeud["tag"] + "ecran", fill="#163a5c")
                cv.itemconfigure(noeud["nom"], fill=T.TXT)
                txt = ("câble branché" if m.get("moi") else
                       "branché · %s · %.0f ms" % (r["via"], r["ms"]))
                cv.itemconfigure(noeud["statut"], text=txt, fill=T.VERT)
            else:
                cv.itemconfigure(cable, fill=T.ROUGE, dash=(p(8), p(8)))
                cv.itemconfigure(coupure, state="normal")
                cv.itemconfigure(etiq, state="normal")
                cv.itemconfigure(noeud["tag"] + "led", fill="#3a1a22")
                cv.itemconfigure(noeud["tag"] + "ecran", fill="#0a0d16")
                cv.itemconfigure(noeud["nom"], fill=T.TXT3)
                cv.itemconfigure(noeud["statut"], text="DÉBRANCHÉ", fill=T.ROUGE)
                debranches.append(m["nom"])
            if precedent is not None and precedent != ok:
                self._flash(noeud, T.VERT if ok else T.ROUGE)

        if debranches:
            texte = ("⚡  %s débranché%s" % (", ".join(debranches),
                                              "s" if len(debranches) > 1 else ""))
            cv.itemconfigure(self.alerte_txt, text=texte.upper(), state="normal")
            cv.itemconfigure(self.alerte_fond, state="normal")
        else:
            cv.itemconfigure(self.alerte_txt, state="hidden")
            cv.itemconfigure(self.alerte_fond, state="hidden")
        return debranches

    def _flash(self, noeud, couleur):
        """Un halo qui s'élargit autour de la machine qui vient de changer."""
        cv, p = self.cv, self.p
        x, y = noeud["x"], noeud["y"]
        halo = cv.create_oval(x - p(40), y - p(40), x + p(40), y + p(40),
                              outline=couleur, width=3)

        def maj(t):
            r = p(40) + p(60) * t
            cv.coords(halo, x - r, y - r, x + r, y + r)
            cv.itemconfigure(halo, outline=melange_couleur(couleur, T.PANNEAU, t))

        self.animer(.9, maj, fin=lambda: cv.delete(halo))

    def animer(self, duree, maj, fin=None):
        t0 = time.perf_counter()

        def tick():
            t = min(1.0, (time.perf_counter() - t0) / duree)
            try:
                maj(t)
            except tk.TclError:
                return
            if t < 1.0:
                self.cv.after(25, tick)
            elif fin:
                fin()

        tick()


# =============================================================================
#  8. LES COMPTEURS  -  tuiles avec courbe
# =============================================================================
class Courbe:
    def __init__(self, cv, p, x1, y1, x2, y2, titre, sous, couleur):
        self.cv, self.p = cv, p
        self.x1, self.y1, self.x2, self.y2 = x1, y1, x2, y2
        self.couleur = couleur
        self.histo = deque(maxlen=HISTO)
        rrect(cv, x1, y1, x2, y2, p(12), fill=T.PANNEAU, outline=T.LIGNE)
        cv.create_text(x1 + p(16), y1 + p(18), anchor="w", text=titre,
                       font=T.f("mini"), fill=T.TXT2)
        self.t_sous = cv.create_text(x2 - p(16), y1 + p(18), anchor="e", text=sous,
                                     font=T.f("mini"), fill=T.TXT3)
        self.t_val = cv.create_text(x1 + p(16), y1 + p(48), anchor="w", text="—",
                                    font=T.f("gros"), fill=couleur)
        self.t_detail = cv.create_text(x2 - p(16), y1 + p(50), anchor="e", text="",
                                       font=T.f("petit"), fill=T.TXT3)
        self.gy1, self.gy2 = y1 + p(72), y2 - p(14)
        self.gx1, self.gx2 = x1 + p(16), x2 - p(16)
        cv.create_line(self.gx1, self.gy2, self.gx2, self.gy2, fill=T.LIGNE)
        self.aire = cv.create_polygon(0, 0, 0, 0, fill=melange_couleur(T.PANNEAU, couleur, .18),
                                      outline="")
        self.ligne = cv.create_line(0, 0, 0, 0, fill=couleur, width=2, smooth=True)

    def set(self, valeur, texte, detail="", maxi=None):
        cv = self.cv
        cv.itemconfigure(self.t_val, text=texte)
        cv.itemconfigure(self.t_detail, text=detail)
        if valeur is None:
            return
        self.histo.append(valeur)
        self.maxi = maxi
        self.redessiner()

    def redessiner(self):
        """Trace la courbe a partir de l'historique (aussi apres F11)."""
        cv, maxi = self.cv, getattr(self, "maxi", None)
        if not self.histo:
            return
        haut = maxi if maxi else max(1e-9, max(self.histo) * 1.15)
        n = len(self.histo)
        pts = []
        for i, v in enumerate(self.histo):
            x = self.gx1 + (self.gx2 - self.gx1) * i / max(1, HISTO - 1)
            y = self.gy2 - (self.gy2 - self.gy1) * min(1.0, v / haut)
            pts += [x, y]
        if n >= 2:
            cv.coords(self.ligne, *pts)
            cv.coords(self.aire, pts[0], self.gy2, *pts, pts[-2], self.gy2)



# =============================================================================
#  5. LE COLLECTEUR  -  les sondes tournent dans un thread separe
# =============================================================================
class Collecteur(threading.Thread):
    """Lance les sondes en boucle sans jamais bloquer l'interface.

    Une connexion TCP qui part en timeout fige le thread 1,2 s : si elle
    tournait dans la boucle Tk, l'ecran se figerait a chaque cycle.
    Les resultats sont deposes dans une file que l'interface vide.
    """

    def __init__(self, file_resultats):
        super().__init__(daemon=True)
        self.file = file_resultats
        self.actif = True

    def run(self):
        while self.actif:
            debut = time.perf_counter()
            releve = {
                "horodatage": time.time(),
                "ping":   sonde_ping(CIBLE_IP),
                "temoin": sonde_tcp(CIBLE_IP, PORT_TEMOIN),
            }
            releve["serveur"] = interroger_canal(CIBLE_IP)
            self.file.append(releve)
            # on respecte la periode meme si les sondes ont ete lentes
            reste = PERIODE_SONDE - (time.perf_counter() - debut)
            if reste > 0:
                time.sleep(reste)


# =============================================================================
#  6. L'INTERFACE
# =============================================================================
class Superviseur(tk.Tk):

    def __init__(self):
        super().__init__()
        self.withdraw()
        self.title("SUPERVISION RÉSEAU — CEJEF Division Technique")
        self.configure(bg=T.FOND)

        # --- echelle selon l'ecran ---
        ew, eh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.k = max(.62, min(1.0, (ew - 40) / 1600.0, (eh - 100) / 900.0))
        self.k_fenetre = self.k            # echelle en mode fenetre
        T.init(self.k)
        self.W, self.H = self.p(1600), self.p(900)

        # expand=True : le dessin reste CENTRE dans la fenetre, en haut comme
        # en bas, quelle que soit sa taille (plein ecran compris)
        self.cv = tk.Canvas(self, width=self.W, height=self.H, bg=T.FOND,
                            highlightthickness=0)
        self.cv.pack(expand=True)
        self.moteur = Moteur(self.cv, fps=25 if BUREAU_DISTANCE else 50)

        # --- etat ---
        self.file_resultats = deque(maxlen=20)
        self.dernier = {}
        self.etats = {"ping": "?", "temoin": "?", "cables": "?", "virus": "?"}
        self.serveur = None
        self.journal = deque(maxlen=14)
        self.lignes_console = deque(maxlen=8)
        self.evenements_vus = 0
        self.securise = None
        self.lien_ok = False
        self.cycles = 0
        self.dernier_schema = None

        self._decor()
        self.bind("<F11>", self._plein_ecran)
        self.bind("<Escape>", lambda e: self._basculer(False))
        self.protocol("WM_DELETE_WINDOW", self._quitter)

        self.collecteur = Collecteur(self.file_resultats)
        self.collecteur.start()
        self.file_schema = deque(maxlen=20)
        self.debranches_prec = set()
        self.collecteur_schema = CollecteurSchema(self.file_schema)
        self.collecteur_schema.start()
        self.after(400, self.vider_file_schema)
        self.log("Poste de supervision démarré — cible %s (%s)"
                 % (CIBLE_IP, CIBLE_NOM), T.CYAN)
        self.after(300, self.vider_file)
        self.moteur.boucle(self._pulse_verdict, "pulse")
        self.after(50, self._afficher)
        if PLEIN_ECRAN:
            self.after(120, lambda: self._basculer(True))

    def p(self, v):
        return int(round(v * self.k))

    def _afficher(self):
        self.update_idletasks()
        # taille demandee (W x H) : une fenetre encore cachee mesure 1 px
        x = max(0, (self.winfo_screenwidth() - self.W) // 2)
        y = max(0, (self.winfo_screenheight() - self.H) // 2 - 20)
        self.geometry("+%d+%d" % (x, y))
        self.deiconify()

    def _plein_ecran(self, _=None):
        self._basculer(not self.attributes("-fullscreen"))

    def _basculer(self, plein):
        """F11 / Echap. En plein ecran, l'interface est redessinee a la
        taille de l'ecran et centree : plus de vide en bas."""
        if bool(self.attributes("-fullscreen")) == plein:
            return
        self.attributes("-fullscreen", plein)
        self.after(150, lambda: self._ajuster(plein))

    def _ajuster(self, plein):
        if plein:
            w, h = self.winfo_screenwidth(), self.winfo_screenheight()
            k = max(.62, min(w / 1600.0, h / 900.0))
        else:
            k = self.k_fenetre
        if abs(k - self.k) > .005:
            self._reconstruire(k)
        if not plein:
            self.update_idletasks()
            x = (self.winfo_screenwidth() - self.W) // 2
            y = max(0, (self.winfo_screenheight() - self.H) // 2 - 20)
            self.geometry("%dx%d+%d+%d" % (self.W, self.H, x, y))

    def _reconstruire(self, k):
        """Redessine tout l'ecran a une autre echelle, puis y remet les
        dernieres mesures (sans rien rejouer dans la console)."""
        histos = {n: list(getattr(self, n).histo) for n in ("c_debit", "c_cpu", "c_gpu")}
        self.moteur.tout_arreter()
        self.k = k
        T.init(k)
        self.W, self.H = self.p(1600), self.p(900)
        self.cv.delete("all")
        self.cv.configure(width=self.W, height=self.H)
        self._decor()
        for n, h in histos.items():
            getattr(self, n).histo.extend(h)
        if self.dernier_schema:
            self._afficher_schema(self.dernier_schema)
        else:
            for n in histos:
                getattr(self, n).redessiner()
        if self.dernier:
            self._afficher_releve(self.dernier, tuiles=True)
        self.cv.itemconfigure(self.t_console, text="\n".join(self.lignes_console))
        self.moteur.boucle(self._pulse_verdict, "pulse")

    def _quitter(self):
        self.collecteur.actif = False
        self.collecteur_schema.actif = False
        self.moteur.tout_arreter()
        self.destroy()

    # =====================================================================
    #  DECOR
    # =====================================================================
    def _decor(self):
        cv, p, W, H = self.cv, self.p, self.W, self.H

        # fond en degrade (quelques bandes : joli, peu d'objets)
        for i in range(30):
            t = i / 29
            cv.create_rectangle(0, i * H / 30, W, (i + 1) * H / 30 + 1, outline="",
                                fill=melange_couleur(T.FOND, T.FOND2, t))

        # ---------------- bandeau ----------------
        cv.create_text(p(26), p(28), anchor="w", text="SUPERVISION RÉSEAU",
                       font=T.f("titre"), fill=T.TXT)
        cv.create_text(p(26), p(52), anchor="w", font=T.f("petit"), fill=T.TXT3,
                       text="poste d'observation indépendant — ne fait tourner "
                            "aucune partie du jeu")
        if MODE_TEST:
            cv.create_text(W / 2, p(40), text="MODE TEST — schéma et compteurs simulés",
                           font=T.f("mini"), fill=T.AMBRE)
        self.t_cible = cv.create_text(W - p(26), p(28), anchor="e",
                                      font=T.f("mono"), fill=T.CYAN,
                                      text="%s  %s" % (CIBLE_NOM, CIBLE_IP))
        self.t_lien = cv.create_text(W - p(26), p(52), anchor="e",
                                     font=T.f("mini"), fill=T.TXT3, text="")
        cv.create_line(p(26), p(70), W - p(26), p(70), fill=T.LIGNE)

        # ---------------- verdict ----------------
        vy1, vy2 = p(84), p(146)
        self.verdict_fond = rrect(cv, p(26), vy1, W - p(26), vy2, p(14),
                                  fill=T.PANNEAU, outline=T.LIGNE, width=2)
        self.verdict_txt = cv.create_text(W / 2, p(106), text="ANALYSE EN COURS…",
                                          font=T.f("geant"), fill=T.TXT3)
        self.verdict_sous = cv.create_text(W / 2, p(133), font=T.f("petit"),
                                           fill=T.TXT3,
                                           text="premières sondes en cours")

        # deux colonnes : gauche 58 %, droite le reste
        gx1, gx2 = p(26), p(26) + (W - p(52)) * .58
        dx1, dx2 = gx2 + p(14), W - p(26)

        # ---------------- tuiles de sondes (gauche, haut) ----------------
        cv.create_text(gx1, p(168), anchor="w", font=T.f("mini"), fill=T.CYAN,
                       text="MESURÉ DEPUIS CE POSTE (ping, port %d) · MISSIONS DU JEU"
                            % PORT_TEMOIN)
        larg = (gx2 - gx1 - p(3) * 12) / 4
        self.tuiles = {}
        infos = [
            ("ping",   "PING ICMP",        "la machine répond-elle ?"),
            ("temoin", "PORT %d" % PORT_TEMOIN, "service témoin exposé"),
            ("cables", "INFRA CÂBLÉE",     "mission câblage"),
            ("virus",  "PC NETTOYÉ",       "mission virus"),
        ]
        for i, (cle, titre, sous) in enumerate(infos):
            x1 = gx1 + i * (larg + p(12))
            self.tuiles[cle] = self._tuile(x1, p(180), x1 + larg, p(306),
                                           titre, sous)

        # ---------------- schema du reseau (gauche, milieu) ----------------
        self.schema = Schema(cv, p, gx1, p(322), gx2, p(712))

        # ---------------- console brute (gauche, bas) ----------------
        cy1 = p(734)
        cv.create_text(gx1, p(726), anchor="w", font=T.f("mini"), fill=T.VERT,
                       text="CONSOLE — résultat brut de chaque sonde")
        rrect(cv, gx1, cy1, gx2, H - p(22), p(12), fill="#060a12", outline=T.LIGNE)
        self.t_console = cv.create_text(gx1 + p(16), cy1 + p(12), anchor="nw",
                                        text="", font=T.f("mono_p"), fill=T.TXT2,
                                        width=gx2 - gx1 - p(32))

        # ---------------- releve serveur (droite, haut) ----------------
        ry1, ry2 = p(180), p(306)
        cv.create_text(dx1, p(168), anchor="w", font=T.f("mini"), fill=T.VIOLET,
                       text="RELEVÉ SUR LE SERVEUR — transmis par le canal")
        rrect(cv, dx1, ry1, dx2, ry2, p(12), fill=T.PANNEAU, outline=T.LIGNE)
        self.releve = {}
        libelles = [("firewall", "Pare-feu Windows"), ("dns", "Serveur DNS"),
                    ("malware", "Fichier « virus »"), ("ntfs", "Droits NTFS")]
        for i, (cle, libelle) in enumerate(libelles):
            y = ry1 + p(22) + i * p(27)
            cv.create_text(dx1 + p(18), y, anchor="w", text=libelle,
                           font=T.f("petit"), fill=T.TXT2)
            pastille = cv.create_oval(dx1 + p(170), y - p(5), dx1 + p(180),
                                      y + p(5), fill=T.TXT3, outline="")
            valeur = cv.create_text(dx1 + p(190), y, anchor="w", text="—",
                                    font=T.f("mono_p"), fill=T.TXT3)
            self.releve[cle] = (pastille, valeur)

        # la partie en cours : les 6 missions du jeu, cochees en direct
        px1 = dx1 + p(372)
        cv.create_line(px1 - p(14), ry1 + p(12), px1 - p(14), ry2 - p(12),
                       fill=T.LIGNE)
        self.t_partie = cv.create_text(px1, ry1 + p(18), anchor="w",
                                       text="PARTIE : en attente", font=T.f("mini"),
                                       fill=T.TXT3, width=dx2 - p(16) - px1)
        self.puces = {}
        cw = (dx2 - p(16) - px1 - p(8)) / 2
        for i, (cle, nom) in enumerate(MISSIONS_JEU):
            x = px1 + (i % 2) * (cw + p(8))
            y = ry1 + p(34) + (i // 2) * p(28)
            fond = rrect(cv, x, y, x + cw, y + p(22), p(6), fill=T.FOND,
                         outline=T.LIGNE)
            txt = cv.create_text(x + p(10), y + p(11), anchor="w", text="·  " + nom,
                                 font=T.f("petit"), fill=T.TXT3)
            self.puces[cle] = (fond, txt, nom)

        # ---------------- journal du jeu (droite) ----------------
        jy1, jy2 = p(336), p(446)
        cv.create_text(dx1, p(324), anchor="w", font=T.f("mini"), fill=T.AMBRE,
                       text="JOURNAL DE LA PARTIE")
        rrect(cv, dx1, jy1, dx2, jy2, p(12), fill=T.PANNEAU, outline=T.LIGNE)
        self.t_journal = cv.create_text(dx1 + p(16), jy1 + p(12), anchor="nw",
                                        text="en attente…", font=T.f("petit"),
                                        fill=T.TXT3, width=dx2 - dx1 - p(32))

        # ---------------- compteurs de ce poste (droite, bas) ----------------
        cv.create_text(dx1, p(466), anchor="w", font=T.f("mini"), fill=T.CYAN,
                       text="CE POSTE — débit, processeur, carte graphique")
        y0, haut, ecart = p(478), (H - p(22) - p(478) - p(20)) / 3, p(10)
        self.c_debit = Courbe(cv, p, dx1, y0, dx2, y0 + haut,
                              "DÉBIT RÉSEAU", "reçu ↓  /  envoyé ↑", T.CYAN)
        self.c_cpu = Courbe(cv, p, dx1, y0 + haut + ecart, dx2, y0 + 2 * haut + ecart,
                            "PROCESSEUR", "% utilisé", T.AMBRE)
        self.c_gpu = Courbe(cv, p, dx1, y0 + 2 * (haut + ecart), dx2,
                            y0 + 3 * haut + 2 * ecart, "CARTE GRAPHIQUE",
                            "% utilisé", T.VIOLET)

        cv.create_text(W / 2, H - p(8), font=T.f("mini"), fill=T.TXT3,
                       text="F11 plein écran   •   FERMÉ = joignable mais rien "
                            "n'écoute   •   FILTRÉ = un pare-feu avale le paquet"
                            "   •   câble rouge coupé = machine débranchée")

    def _tuile(self, x1, y1, x2, y2, titre, sous):
        """Une tuile de sonde. Renvoie le dictionnaire de ses elements."""
        cv, p = self.cv, self.p
        fond = rrect(cv, x1, y1, x2, y2, p(12), fill=T.PANNEAU, outline=T.LIGNE)
        cv.create_line(x1 + p(12), y1 + 1, x2 - p(12), y1 + 1, fill=T.ARETE)
        cv.create_text((x1 + x2) / 2, y1 + p(20), text=titre, font=T.f("h3"),
                       fill=T.TXT)
        cv.create_text((x1 + x2) / 2, y1 + p(38), text=sous, font=T.f("mini"),
                       fill=T.TXT3)
        etat = cv.create_text((x1 + x2) / 2, y1 + p(70), text="…",
                              font=T.f("gros"), fill=T.TXT3)
        detail = cv.create_text((x1 + x2) / 2, y1 + p(98), text="",
                                font=T.f("mini"), fill=T.TXT3, width=x2 - x1 - p(20))
        ms = cv.create_text((x1 + x2) / 2, y1 + p(118), text="", font=T.f("mono_p"),
                            fill=T.TXT3)
        return {"fond": fond, "etat": etat, "detail": detail, "ms": ms,
                "boite": (x1, y1, x2, y2)}

    # =====================================================================
    #  RECEPTION DES MESURES
    # =====================================================================
    def vider_file(self):
        """Vide la file remplie par le thread des sondes."""
        while self.file_resultats:
            self.traiter(self.file_resultats.popleft())
        self.after(200, self.vider_file)

    def vider_file_schema(self):
        while self.file_schema:
            self.traiter_schema(self.file_schema.popleft())
        self.after(300, self.vider_file_schema)

    def traiter_schema(self, r):
        self.dernier_schema = r
        debranches = set(self.schema.maj(r["machines"], r.get("lien")))
        for nom in debranches - self.debranches_prec:
            self.log("⚡ %s : câble débranché / plus de réponse" % nom, T.ROUGE)
        for nom in self.debranches_prec - debranches:
            self.log("✓ %s : de retour sur le réseau" % nom, T.VERT)
        self.debranches_prec = debranches
        self._courbes(r)

    def _afficher_schema(self, r):
        """Remet le dernier etat du schema et des courbes (apres F11)."""
        self.schema.maj(r["machines"], r.get("lien"))
        for n in ("c_debit", "c_cpu", "c_gpu"):
            getattr(self, n).redessiner()
        self._courbes(r, tracer=False)

    def _courbes(self, r, tracer=True):
        if not tracer:
            # seulement les textes : l'historique est deja trace
            d, cpu, gpu = r.get("debit"), r.get("cpu"), r.get("gpu")
            self.c_debit.cv.itemconfigure(self.c_debit.t_val,
                                          text="↓ %s" % fmt_debit(d[0]) if d else "—")
            self.c_debit.cv.itemconfigure(self.c_debit.t_detail,
                                          text="↑ %s" % fmt_debit(d[1]) if d else "mesure en cours")
            self.cv.itemconfigure(self.c_cpu.t_val, text="%.0f %%" % cpu if cpu is not None else "—")
            if gpu is None:
                src = self.collecteur_schema.compteurs.gpu_source
                self.cv.itemconfigure(self.c_gpu.t_val, text="—")
                self.cv.itemconfigure(self.c_gpu.t_detail, text="pas de GPU mesurable"
                                      if src == "aucun" else "mesure en cours")
            else:
                self.cv.itemconfigure(self.c_gpu.t_val, text="%.0f %%" % gpu)
            return
        d = r.get("debit")
        if d:
            self.c_debit.set(d[0] + d[1], "↓ %s" % fmt_debit(d[0]),
                             "↑ %s" % fmt_debit(d[1]))
        else:
            self.c_debit.set(None, "—", "mesure en cours")
        cpu = r.get("cpu")
        self.c_cpu.set(cpu, "%.0f %%" % cpu if cpu is not None else "—",
                       "" if cpu is not None else "mesure en cours", maxi=100)
        gpu = r.get("gpu")
        if gpu is None:
            src = self.collecteur_schema.compteurs.gpu_source
            self.c_gpu.set(None, "—", "pas de GPU mesurable" if src == "aucun"
                           else "mesure en cours")
        else:
            self.c_gpu.set(gpu, "%.0f %%" % gpu, "", maxi=100)

    def traiter(self, releve):
        self.cycles += 1
        self.dernier = releve
        heure = time.strftime("%H:%M:%S", time.localtime(releve["horodatage"]))

        for cle in ("ping", "temoin"):
            r = releve[cle]
            change = (self.etats[cle] != r["etat"] and self.etats[cle] != "?")
            premier = (self.etats[cle] == "?")
            self.etats[cle] = r["etat"]
            self.maj_tuile(cle, r, flash=change)
            if change or premier:
                self.console(heure, cle, r, marque=change)

        self._afficher_releve(releve, heure)

    def _afficher_releve(self, releve, heure=None, tuiles=False):
        """Canal, releve serveur, missions, journal et verdict.
        tuiles=True : remet aussi les tuiles ping / port (apres F11)."""
        heure = heure or time.strftime("%H:%M:%S")
        if tuiles:
            for cle in ("ping", "temoin"):
                if cle in releve:
                    self.maj_tuile(cle, releve[cle])
        # canal de supervision
        serveur = releve.get("serveur")
        self.lien_ok = serveur is not None
        self.cv.itemconfigure(
            self.t_lien,
            text=("canal de supervision actif" if self.lien_ok
                  else "canal injoignable — relevé serveur indisponible"),
            fill=T.VERT if self.lien_ok else T.AMBRE)
        self.maj_missions(serveur, heure)
        if serveur:
            self.maj_releve(serveur)
            self.maj_journal(serveur.get("evenements", []),
                             serveur.get("partie") or {})
        else:
            for cle, (pastille, valeur) in self.releve.items():
                self.cv.itemconfigure(pastille, fill=T.TXT3)
                self.cv.itemconfigure(valeur, text="—", fill=T.TXT3)
            self.maj_partie(None)

        self.maj_verdict()

    def maj_missions(self, serveur, heure):
        """Tuiles « Infra câblée » et « PC nettoyé » : l'etat des missions
        câblage et virus de la partie en cours, lu par le canal du jeu."""
        partie = (serveur or {}).get("partie") or {}
        missions = partie.get("missions") or {}
        textes = {
            "cables": ("infra câblée : validé", "les 4 câbles sont à brancher"),
            "virus":  ("virus supprimé du PC", "le virus est encore sur le PC"),
        }
        for cle, mission in (("cables", "cables"), ("virus", "malware")):
            if serveur is None:
                r = {"etat": "?", "detail": "canal injoignable"}
            elif not partie:
                r = {"etat": "ATTENTE", "detail": "pas encore de partie"}
            elif missions.get(mission):
                r = {"etat": "VALIDÉ", "detail": textes[cle][0]}
            elif partie.get("en_cours"):
                r = {"etat": "À FAIRE", "detail": textes[cle][1]}
            else:
                r = {"etat": "ATTENTE", "detail": "en attente du visiteur"}
            change = self.etats[cle] not in ("?", r["etat"])
            self.etats[cle] = r["etat"]
            self.maj_tuile(cle, r, flash=change)
            if change:
                nom = "câblage" if cle == "cables" else "virus"
                self.log(">> mission %-8s %s  %s" % (nom, r["etat"], r["detail"]),
                         T.ETATS.get(r["etat"], T.TXT3), heure)

    def maj_tuile(self, cle, r, flash=False):
        cv = self.cv
        tuile = self.tuiles[cle]
        couleur = T.ETATS.get(r["etat"], T.TXT3)
        cv.itemconfigure(tuile["etat"], text=r["etat"], fill=couleur)
        cv.itemconfigure(tuile["detail"], text=r["detail"], fill=T.TXT2)
        cv.itemconfigure(tuile["ms"],
                         text="" if r["etat"] in ("ERREUR", "?") or "ms" not in r
                         else "%.0f ms" % r["ms"])
        cv.itemconfigure(tuile["fond"], outline=couleur)
        if flash:
            self.flash_tuile(cle, couleur)

    def flash_tuile(self, cle, couleur):
        """Fondu du fond de la tuile : on voit le basculement se produire."""
        tuile = self.tuiles[cle]
        fonce = melange_couleur(T.PANNEAU, couleur, .34)

        def maj(t):
            self.cv.itemconfigure(tuile["fond"],
                                  fill=melange_couleur(fonce, T.PANNEAU, t),
                                  width=1 + 2 * (1 - t))

        self.moteur.animer(1.1, maj,
                           fin=lambda: self.cv.itemconfigure(tuile["fond"],
                                                             fill=T.PANNEAU,
                                                             width=1),
                           cle="flash-" + cle)

    def maj_releve(self, serveur):
        """Etat lu sur le serveur (ce qui ne se voit pas depuis le reseau)."""
        lignes = {
            "firewall": ("actif" if serveur.get("firewall") else "ÉTEINT",
                         bool(serveur.get("firewall"))),
            "dns":      (serveur.get("dns_actuel") or "non renseigné",
                         bool(serveur.get("dns"))),
            "malware":  ("supprimé" if serveur.get("malware")
                         else "toujours présent", bool(serveur.get("malware"))),
            "ntfs":     ("configurés" if serveur.get("ntfs")
                         else "non configurés", bool(serveur.get("ntfs"))),
        }
        for cle, (texte, ok) in lignes.items():
            pastille, valeur = self.releve[cle]
            self.cv.itemconfigure(pastille, fill=T.VERT if ok else T.ROUGE)
            self.cv.itemconfigure(valeur, text=texte,
                                  fill=T.TXT if ok else T.TXT2)

    def ligne_partie(self, partie):
        """Une ligne sur l'etat du jeu lui-meme : mode, manche, missions
        reussies, vies. En mode stress (manches 2+ simulees), c'est la seule
        trace de ce que le visiteur accomplit, le serveur ne bougeant plus."""
        if not partie:
            return ""
        missions = partie.get("missions") or {}
        etat = "  ".join(("✓ " if missions.get(k) else "✗ ") + n.lower()
                         for k, n in MISSIONS_JEU)
        mode = {"classique": "CLASSIQUE", "stress": "STRESS", "libre": "LIBRE"}.get(
            partie.get("mode"), "?")
        tete = "%s · manche %s" % (mode, partie.get("manche", 1)) \
            if partie.get("mode") == "stress" else mode
        if partie.get("simulation"):
            tete += " (simulation : serveur déjà sécurisé)"
        return "%s  ·  vies %s  ·  %s pts\n%s" % (
            tete, partie.get("vies", "?"), partie.get("score", "?"), etat)

    def maj_partie(self, partie):
        """Les 6 puces des missions + une ligne : mode, vies, score, chrono."""
        cv = self.cv
        missions = (partie or {}).get("missions") or {}
        en_cours = bool(partie and partie.get("en_cours"))
        for cle, (fond, txt, nom) in self.puces.items():
            fait = bool(missions.get(cle))
            if fait:
                cv.itemconfigure(fond, fill="#123a24", outline=T.VERT)
                cv.itemconfigure(txt, text="✓  " + nom, fill=T.VERT)
            else:
                cv.itemconfigure(fond, fill=T.FOND,
                                 outline=T.AMBRE if en_cours else T.LIGNE)
                cv.itemconfigure(txt, text="·  " + nom,
                                 fill=T.TXT2 if en_cours else T.TXT3)
        if not partie:
            cv.itemconfigure(self.t_partie, text="PARTIE : en attente", fill=T.TXT3)
            return
        mode = {"classique": "CLASSIQUE", "stress": "STRESS",
                "libre": "LIBRE"}.get(partie.get("mode"), "?")
        if partie.get("mode") == "stress":
            mode += " · manche %s" % partie.get("manche", 1)
        t = partie.get("temps")
        chrono = ("%d:%02d" % divmod(max(0, int(t)), 60)) if isinstance(t, (int, float)) else "—"
        faites = sum(1 for k, _ in MISSIONS_JEU if missions.get(k))
        if en_cours:
            texte = "%s · %s vie(s) · %s pts · %s" % (
                mode, partie.get("vies", "?"), partie.get("score", "?"), chrono)
            couleur = T.AMBRE if faites < len(MISSIONS_JEU) else T.VERT
        else:
            texte = "PARTIE TERMINÉE · %s pts · %d/6" % (partie.get("score", "?"), faites)
            couleur = T.TXT2
        cv.itemconfigure(self.t_partie, text=texte, fill=couleur)

    def maj_journal(self, evenements, partie=None):
        """Le jeu pousse ses evenements ; on n'affiche que les nouveaux."""
        self.maj_partie(partie)
        self.partie_txt = self.ligne_partie(partie)
        if len(evenements) > self.evenements_vus:
            for ev in evenements[self.evenements_vus:]:
                heure = time.strftime("%H:%M:%S",
                                      time.localtime(ev.get("t", time.time())))
                self.journal.appendleft("%s  %s" % (heure, ev.get("texte", "")))
            self.evenements_vus = len(evenements)
        elif len(evenements) < self.evenements_vus:
            # nouvelle partie : le serveur a remis son journal a zero
            self.evenements_vus = len(evenements)
            self.journal.clear()
            self.journal.appendleft("%s  — nouvelle partie —"
                                    % time.strftime("%H:%M:%S"))
        lignes = list(self.journal)[:4]
        texte = "\n".join(lignes) or "en attente d'une partie…"
        if getattr(self, "partie_txt", ""):
            texte = self.partie_txt + "\n" + texte
        self.cv.itemconfigure(self.t_journal, text=texte,
                              fill=T.TXT2 if self.journal else T.TXT3)

    def console(self, heure, cle, r, marque=False):
        """Ligne brute, comme une sortie de commande. C'est la preuve technique."""
        noms = {"ping": "ping  %s" % CIBLE_IP,
                "temoin": "tcp   %s:%d" % (CIBLE_IP, PORT_TEMOIN)}
        fleche = ">> " if marque else "   "
        self.log("%s%s  %-8s %s" % (fleche, noms[cle], r["etat"], r["detail"]),
                 T.ETATS.get(r["etat"], T.TXT3), heure)

    def log(self, texte, couleur=None, heure=None):
        """Ajoute une ligne en haut de la console brute."""
        heure = heure or time.strftime("%H:%M:%S")
        self.lignes_console.appendleft("%s  %s" % (heure, texte))
        self.cv.itemconfigure(self.t_console,
                              text="\n".join(self.lignes_console))

    # =====================================================================
    #  VERDICT GLOBAL
    # =====================================================================
    def maj_verdict(self):
        """Le verdict ne s'appuie QUE sur des mesures faites depuis ce poste."""
        temoin = self.etats.get("temoin")
        if temoin == "?" or self.cycles < 1:
            return
        securise = temoin in ("FILTRE",)
        expose = temoin == "OUVERT"

        if securise:
            titre, sous, couleur = ("RÉSEAU SÉCURISÉ",
                                    "le service exposé ne répond plus — "
                                    "mesuré depuis ce poste", T.VERT)
        elif expose:
            titre, sous, couleur = ("RÉSEAU VULNÉRABLE",
                                    "le service témoin accepte les connexions "
                                    "de n'importe qui", T.ROUGE)
        else:
            titre, sous, couleur = ("ÉTAT INDÉTERMINÉ",
                                    "le serveur ne répond pas comme attendu — "
                                    "vérifier qu'il est allumé", T.AMBRE)

        if securise != self.securise:
            self.securise = securise
            self.log("=== %s ===" % titre, couleur)
        self.verdict_couleur = couleur
        self.cv.itemconfigure(self.verdict_txt, text=titre, fill=couleur)
        self.cv.itemconfigure(self.verdict_sous, text=sous, fill=T.TXT2)
        self.cv.itemconfigure(self.verdict_fond, outline=couleur)

    def _pulse_verdict(self, temps):
        """Respiration lente du bandeau : attire l'oeil sans clignoter."""
        couleur = getattr(self, "verdict_couleur", None)
        if not couleur:
            return
        t = (math.sin(temps * 1.8) + 1) / 2
        self.cv.itemconfigure(self.verdict_fond,
                              fill=melange_couleur(T.PANNEAU,
                                                   melange_couleur(T.PANNEAU,
                                                                   couleur, .30),
                                                   t))


# =============================================================================
if __name__ == "__main__":
    print("=" * 62)
    print(" POSTE DE SUPERVISION — CEJEF Division Technique")
    print(" Cible          :", CIBLE_IP, "(" + CIBLE_NOM + ")")
    print(" Port témoin    :", PORT_TEMOIN, " (doit devenir FILTRÉ)")
    print(" Port RDP       :", PORT_RDP, " (doit rester OUVERT)")
    print(" Canal          :", PORT_CANAL)
    print(" Période        :", PERIODE_SONDE, "s")
    print("=" * 62)
    Superviseur().mainloop()
    try:
        sys.stdout.flush()
    except Exception:
        pass
    os._exit(0)          # sortie immediate : pas de « Fatal Python error »
