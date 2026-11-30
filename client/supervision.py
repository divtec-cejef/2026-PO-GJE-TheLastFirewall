# -*- coding: utf-8 -*-
"""
==============================================================================
 THE LAST FIREWALL  -  ECRAN VITRINE « CENTRE DE CONTROLE »
 Groupe ATRE  -  portes ouvertes DIVTEC
==============================================================================
A lancer sur le POSTE D'A COTE (Windows 11 Pro, compte ATRE), face aux
visiteurs qui passent. Tout bouge : il est fait pour attirer l'oeil.

    py supervision.py                  (lit le jeu sur 192.168.100.51)
    py supervision.py 192.168.100.51   (autre adresse du serveur)
    py supervision.py --demo           (sans serveur : une partie simulee)

Ce qui est VRAI a l'ecran :
  * l'etat de la partie (missions, vies, score, chrono) et le journal
    viennent du jeu, par son canal de supervision (port 6000) ;
  * l'attaque est une vraie mesure : ce poste essaie, toutes les secondes,
    d'entrer sur le service expose du serveur (port 4444). Pare-feu eteint,
    il entre (paquet rouge jusqu'au serveur). Pare-feu actif, Windows avale
    la tentative (paquet bloque contre le mur).

Aucun droit administrateur, aucune installation : Python + Tkinter.
Touches : F11 plein ecran / fenetre, Echap sortir du plein ecran,
Ctrl+Q quitter.
==============================================================================
"""
import json
import math
import os
import queue
import random
import socket
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont

# =============================================================================
#  1. REGLAGES
# =============================================================================
SERVEUR = "192.168.100.51"      # le Windows Server qui fait tourner le jeu
PORT_CANAL = 6000               # le jeu y publie son etat (STATUS -> JSON)
PORT_TEMOIN = 4444              # service expose : la cible de l'attaque
DEMO = "--demo" in sys.argv
for _a in sys.argv[1:]:
    if _a.count(".") == 3:
        SERVEUR = _a

W, H = 1600, 900                # tout est dessine pour 1600x900, puis mis a
FPS = 30                        # l'echelle et CENTRE dans la fenetre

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
if BUREAU_DISTANCE:              # affiche sur le NUC : moins d'images,
    FPS = 20                      # moins de pluie, meme spectacle


C = {
    "fond": "#070b1f", "fond2": "#0d1433", "fond3": "#131c45", "ligne": "#22306a",
    "txt": "#eef2ff", "txt2": "#8d9bc7", "txt3": "#4b5888",
    "rose": "#ff2e88", "cyan": "#00c2ff", "jaune": "#ffd60a", "vert": "#2ee59d",
    "violet": "#a78bfa", "orange": "#ff7a1a", "rouge": "#ff3b5c",
}
MISSIONS = [("firewall", "Pare-feu", C["rose"]), ("dns", "DNS", C["cyan"]),
            ("cables", "Câblage", C["jaune"]), ("malware", "Virus", C["vert"]),
            ("ntfs", "Droits", C["violet"]), ("apps", "Applis", C["orange"])]
NOMS_MISSION = {"firewall": "PARE-FEU", "dns": "CARTE RÉSEAU", "cables": "CÂBLAGE",
                "malware": "VIRUS", "ntfs": "DROITS DU DOSSIER", "apps": "APPLICATIONS"}
PROTECTIONS = [("firewall", "Pare-feu"), ("dns", "DNS"), ("malware", "Virus"),
               ("ntfs", "Droits")]
SAVAIS = [
    "Un mot de passe de 12 caractères prend des siècles à deviner. « 1234 » : moins d'une seconde.",
    "Le pare-feu ne coupe pas tout : il laisse passer ce qui est autorisé et bloque le reste.",
    "Le DNS, c'est l'annuaire d'Internet : il change un nom de site en adresse IP.",
    "« photo.jpg.exe » n'est pas une photo : regarde toujours ce qui suit le DERNIER point.",
    "Chacun n'a que les droits dont il a besoin : c'est le principe du moindre privilège.",
    "Une mise à jour corrige souvent une faille de sécurité. Ne la repousse pas !",
    "Un message urgent qui demande ton mot de passe ? C'est presque toujours une arnaque.",
    "Sur un Wi-Fi public, n'importe qui peut écouter ce qui n'est pas chiffré.",
]
WINDOWS = os.name == "nt"
SANS = "Segoe UI" if WINDOWS else "DejaVu Sans"
MONO = "Consolas" if WINDOWS else "DejaVu Sans Mono"


def melange(c1, c2, t):
    t = max(0.0, min(1.0, t))
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


# =============================================================================
#  2. LES MESURES (dans des threads : l'ecran ne gele jamais)
# =============================================================================
def lire_canal(hote, timeout=.8):
    """La ligne JSON que le jeu renvoie a STATUS, ou None."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((hote, PORT_CANAL))
        s.sendall(b"STATUS\n")
        d = b""
        while b"\n" not in d and len(d) < 131072:
            bloc = s.recv(16384)
            if not bloc:
                break
            d += bloc
        ligne = d.split(b"\n", 1)[0].decode("utf-8", "ignore")
        return json.loads(ligne) if ligne else None
    except Exception:
        return None
    finally:
        try:
            s.close()
        except Exception:
            pass


def tenter_intrusion(hote, timeout=1.0):
    """Une vraie tentative de connexion au service expose du serveur.
    'ouvert' = on est entre ; 'bloque' = rien ne repond (pare-feu) ;
    'ferme' = refuse (service eteint) ; 'injoignable' = pas de route."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((hote, PORT_TEMOIN))
        return "ouvert"
    except ConnectionRefusedError:
        return "ferme"
    except socket.timeout:
        return "bloque"
    except OSError:
        return "injoignable"
    finally:
        try:
            s.close()
        except Exception:
            pass


class Demo:
    """Une partie simulee qui tourne en boucle (option --demo)."""
    NOMS = ["Zoé", "Noah", "Lina", "Maël", "Inès"]

    def __init__(self):
        self.t0 = time.time()

    def etat(self):
        c = (time.time() - self.t0) % 120
        jeu = 10 <= c < 100
        e = c - 10 if jeu else 90
        seuils = {"firewall": 9, "dns": 21, "cables": 33, "malware": 47,
                  "ntfs": 60, "apps": 74}
        faites = {k: (e > v) for k, v in seuils.items()} if jeu or c >= 100 else \
            {k: False for k in seuils}
        vies = 3 - (e > 27) - (e > 52)
        evts = []
        for k, v in seuils.items():
            if e > v:
                evts.append({"t": self.t0 + v, "texte": "Mission %s réussie" % NOMS_MISSION[k].lower()})
        if e > 27:
            evts.append({"t": self.t0 + 27, "texte": "Fenêtre « Gagne un iPhone » : mauvaise réponse"})
        evts.sort(key=lambda x: x["t"])
        score = 100 * sum(faites.values()) + (40 if e > 40 else 0)
        return {
            "firewall": faites["firewall"] and jeu, "dns": faites["dns"] and jeu,
            "malware": faites["malware"] and jeu, "ntfs": faites["ntfs"] and jeu,
            "evenements": evts,
            "partie": {"mode": "classique", "manche": 1, "vies": vies, "score": score,
                       "temps": max(0, int(360 - e * 4)), "en_cours": jeu,
                       "missions": faites} if c >= 10 else {},
            "top": [{"nom": n, "score": s, "mode": "classique"} for n, s in
                    zip(self.NOMS, [640, 580, 510, 430, 300])],
        }


class Mesures(threading.Thread):
    """Lit le canal du jeu toutes les secondes ; tente une intrusion toutes
    les 1,2 s quand le jeu repond. Les resultats vont dans une file."""

    def __init__(self, file):
        super().__init__(daemon=True)
        self.file = file
        self.hote = SERVEUR
        self.dernier = None
        self.demo = Demo() if DEMO else None

    def run(self):
        threading.Thread(target=self._attaques, daemon=True).start()
        hotes = [SERVEUR] + (["127.0.0.1"] if SERVEUR != "127.0.0.1" else [])
        while True:
            debut = time.time()
            if self.demo:
                res = self.demo.etat()
            else:
                res = None
                for h in list(hotes):
                    res = lire_canal(h)
                    if res is not None:
                        if hotes[0] != h:          # on garde l'adresse qui repond
                            hotes.remove(h)
                            hotes.insert(0, h)
                        self.hote = h
                        break
            self.dernier = res
            self.file.put(("canal", res))
            time.sleep(max(.2, 1.0 - (time.time() - debut)))

    def _attaques(self):
        while True:
            debut = time.time()
            etat = self.dernier
            if etat is not None:
                if self.demo:
                    r = "bloque" if etat.get("firewall") else "ouvert"
                elif self.hote.startswith("127."):
                    # sur le serveur lui-meme, le pare-feu ne filtre pas le
                    # local : on suit alors l'etat releve par le jeu
                    r = "bloque" if etat.get("firewall") else "ouvert"
                else:
                    r = tenter_intrusion(self.hote)
                self.file.put(("attaque", r))
            time.sleep(max(.2, 1.2 - (time.time() - debut)))


# =============================================================================
#  3. L'ECRAN
# =============================================================================
class Vitrine(tk.Tk):

    def __init__(self):
        super().__init__()
        self.title("THE LAST FIREWALL — Centre de contrôle · ATRE")
        self.configure(bg=C["fond"])
        self.cv = tk.Canvas(self, bg=C["fond"], highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self.k, self.ox, self.oy = 1.0, 0, 0
        self.polices = {}
        self.job_rebuild = None

        # etat lu sur le jeu
        self.connecte = False
        self.etat = {}
        self.partie = {}
        self.top = []
        self.vus = set()
        self.evts_ticker = []
        self.bloques = 0
        self.intrusions = 0
        self.score_aff = 0.0
        self.prot_aff = 0.0
        self.mur_actif = False
        self.mur_t = 0.0                 # 0 = mur absent, 1 = mur complet
        self.flash_serveur = 0.0
        self.flash_bord = 0.0
        self.pop_missions = {}
        self.pop_prot = {}
        self.barres = [0.0] * 5
        self.bannieres = []
        self.banniere = None
        self.paquets = []
        self.etincelles = []
        self.flottants = []
        self.confettis = []
        self.blips = []

        self.file = queue.Queue()
        Mesures(self.file).start()

        # fenetre centree ; plein ecran par defaut (F11 pour basculer)
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w = int(min(sw * .85, sh * .85 * 16 / 9))
        h = int(w * 9 / 16)
        self.geom_fenetre = "%dx%d+%d+%d" % (w, h, (sw - w) // 2, max(0, (sh - h) // 2 - 20))
        self.geometry(self.geom_fenetre)
        self.after(50, lambda: self.attributes("-fullscreen", "--fenetre" not in sys.argv))

        self.bind("<F11>", lambda e: self._plein_ecran())
        self.bind("<Escape>", lambda e: self._plein_ecran(False))
        self.bind("<Control-q>", lambda e: self._quitter())
        self.protocol("WM_DELETE_WINDOW", self._quitter)
        self.cv.bind("<Configure>", self._redimension)
        self.t_prec = time.perf_counter()
        self.t0 = self.t_prec
        self.after(200, self.boucle)

    # ------------------------------------------------------------ fenetre
    def _plein_ecran(self, plein=None):
        if plein is None:
            plein = not self.attributes("-fullscreen")
        self.attributes("-fullscreen", plein)
        if not plein:
            self.after(30, lambda: self.geometry(self.geom_fenetre))

    def _quitter(self):
        try:
            self.destroy()
        except Exception:
            pass

    def _redimension(self, e):
        if self.job_rebuild:
            self.after_cancel(self.job_rebuild)
        self.job_rebuild = self.after(60, self.construire)

    # ----------------------------------------------------------- echelle
    def X(self, x):
        return self.ox + x * self.k

    def Y(self, y):
        return self.oy + y * self.k

    def P(self, v):
        return v * self.k

    def f(self, taille, gras=True, mono=False):
        cle = (taille, gras, mono)
        if cle not in self.polices:
            self.polices[cle] = tkfont.Font(
                family=MONO if mono else SANS, size=-max(6, int(taille * self.k)),
                weight="bold" if gras else "normal")
        return self.polices[cle]

    def rrect(self, x1, y1, x2, y2, r, **kw):
        x1, y1, x2, y2, r = self.X(x1), self.Y(y1), self.X(x2), self.Y(y2), self.P(r)
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
               x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.cv.create_polygon(pts, smooth=True, **kw)

    def texte(self, x, y, t, taille, coul, gras=True, mono=False, **kw):
        return self.cv.create_text(self.X(x), self.Y(y), text=t, fill=coul,
                                   font=self.f(taille, gras, mono), **kw)

    # =================================================================
    #  CONSTRUCTION DE LA SCENE (a chaque changement de taille)
    # =================================================================
    def construire(self):
        self.job_rebuild = None
        cw, ch = max(200, self.cv.winfo_width()), max(200, self.cv.winfo_height())
        self.k = min(cw / W, ch / H)
        self.ox, self.oy = (cw - W * self.k) / 2, (ch - H * self.k) / 2
        self.cw, self.ch = cw, ch
        self.polices = {}
        cv = self.cv
        cv.delete("all")
        self.paquets, self.etincelles, self.flottants, self.confettis, self.blips = [], [], [], [], []

        self._pluie()
        self._entete()
        self._scene_attaque()
        self._bouclier()
        self._panneau_partie()
        self._panneau_top()
        self._ticker()
        # le cadre rouge (vie perdue) et la banniere, au-dessus de tout
        self.cadre = cv.create_rectangle(self.X(6), self.Y(6), self.X(W - 6), self.Y(H - 6),
                                         outline="", width=self.P(10))
        self.ban_items = None
        self.maj_partie(force=True)
        self.maj_top(force=True)

    # ---------------------------------------------------------- la pluie
    def _pluie(self):
        n = max(10, int(self.cw / self.P(80 if BUREAU_DISTANCE else 46)))
        self.gouttes = []
        f = self.f(17, False, True)
        for i in range(n):
            x = (i + .5) * self.cw / n
            longueur = random.randint(8, 18)
            y = random.uniform(-self.ch, self.ch)
            it = self.cv.create_text(x, y, anchor="s", font=f,
                                     fill=random.choice(["#13204f", "#172a63", "#112044"]),
                                     text="\n".join(random.choice("01") for _ in range(longueur)))
            self.gouttes.append([it, x, y, random.uniform(40, 120) * self.k, longueur])

    # ----------------------------------------------------------- en-tete
    def _entete(self):
        self.titre = [self.texte(800 + dx, 52 + dy, "THE LAST FIREWALL", 54, c)
                      for dx, dy, c in ((4, 3, C["rose"]), (-3, -2, C["cyan"]), (0, 0, C["txt"]))]
        self.texte(42, 40, "CEJEF", 22, C["cyan"], anchor="w")
        self.texte(42, 66, "DIVISION TECHNIQUE", 14, C["rose"], mono=True, anchor="w")
        self.horloge = self.texte(1558, 44, "", 30, C["txt"], mono=True, anchor="e")
        self.etat_lien = self.texte(1558, 72, "", 13, C["txt2"], gras=False, mono=True, anchor="e")
        # une ligne de balayage sous le titre
        self.balai = self.cv.create_line(self.X(40), self.Y(96), self.X(240), self.Y(96),
                                         fill=C["rose"], width=self.P(3))
        self.cv.create_line(self.X(40), self.Y(96), self.X(1560), self.Y(96),
                            fill=C["ligne"], width=self.P(1))
        self.cv.tag_raise(self.balai)

    # ---------------------------------------------- l'attaque en direct
    def _scene_attaque(self):
        cv = self.cv
        self.rrect(40, 116, 1010, 560, 22, fill=C["fond2"], outline=C["ligne"], width=self.P(2))
        self.texte(72, 148, "ATTAQUE EN DIRECT", 24, C["txt"], anchor="w")
        lx = 72 + self.f(24).measure("ATTAQUE EN DIRECT") / self.k + 18
        self.live = cv.create_oval(self.X(lx), self.Y(141), self.X(lx + 14), self.Y(155),
                                   fill=C["rouge"], outline="")
        self.texte(lx + 22, 148, "LIVE", 15, C["rouge"], mono=True, anchor="w")
        self.texte(978, 148, "ce poste essaie VRAIMENT d'entrer sur le serveur",
                   13, C["txt2"], gras=False, anchor="e")

        # le pirate
        px, py = 175, 330
        self.pirate_onde = cv.create_oval(0, 0, 0, 0, outline=C["rouge"], width=self.P(2))
        cv.create_oval(self.X(px - 62), self.Y(py - 62), self.X(px + 62), self.Y(py + 62),
                       fill="#2a0c25", outline=C["rouge"], width=self.P(3))
        self.pirate_txt = self.texte(px, py - 4, "</>", 40, C["rouge"], mono=True)
        self.texte(px, py + 92, "PIRATE", 20, C["rouge"])
        self.texte(px, py + 118, "(c'est ce poste)", 13, C["txt2"], gras=False)

        # le mur du pare-feu : 2 colonnes x 8 rangees de briques
        self.briques = []
        for r in range(8):
            for col in range(2):
                x1 = 522 + col * 34 - (8 if r % 2 else 0)
                y2 = 450 - r * 30
                it = cv.create_rectangle(self.X(x1), self.Y(y2 - 27), self.X(x1 + 31), self.Y(y2),
                                         fill="", outline=C["txt3"], width=self.P(1), dash=(3, 3))
                self.briques.append((it, r))
        self.texte(555, 488, "PARE-FEU", 20, C["txt"])
        self.mur_etat = self.texte(555, 516, "", 15, C["txt2"], mono=True)

        # le serveur : une baie avec ses voyants
        sx, sy = 870, 330
        self.baie = self.rrect(sx - 58, sy - 92, sx + 58, sy + 92, 10, fill="#111a3d",
                               outline=C["cyan"], width=self.P(3))
        self.voyants = []
        for i in range(4):
            y = sy - 64 + i * 42
            cv.create_rectangle(self.X(sx - 42), self.Y(y), self.X(sx + 42), self.Y(y + 28),
                                fill="#0a1130", outline=C["ligne"])
            for j in range(3):
                v = cv.create_oval(self.X(sx + 6 + j * 12), self.Y(y + 10), self.X(sx + 14 + j * 12),
                                   self.Y(y + 18), fill=C["vert"], outline="")
                self.voyants.append(v)
        self.texte(sx, sy + 122, "SERVEUR", 20, C["txt"])
        self.texte(sx, sy + 146, SERVEUR if not DEMO else "démo", 13, C["txt2"], gras=False, mono=True)

        # les compteurs
        self.cpt_bloques = self.texte(72, 534, "", 18, C["vert"], anchor="w")
        self.cpt_intrus = self.texte(400, 534, "", 18, C["rouge"], anchor="w")
        self.attente = self.texte(525, 236, "", 18, C["jaune"])

    # ------------------------------------------------ bouclier + radar
    def _bouclier(self):
        cv = self.cv
        self.rrect(1040, 116, 1560, 560, 22, fill=C["fond2"], outline=C["ligne"], width=self.P(2))
        cx, cy = 1300, 326
        self.radar_c = (cx, cy)
        self.anneaux = [cv.create_oval(0, 0, 0, 0, outline=C["ligne"], width=self.P(2))
                        for _ in range(3)]
        self.secteur = cv.create_arc(self.X(cx - 150), self.Y(cy - 150), self.X(cx + 150),
                                     self.Y(cy + 150), start=0, extent=46, style="pieslice",
                                     fill="#0c2f45", outline="")
        self.aiguille = cv.create_line(0, 0, 0, 0, fill=C["cyan"], width=self.P(3))
        # le titre APRES le radar : il reste lisible par-dessus les ondes
        self.rrect(1056, 126, 1430, 170, 14, fill=C["fond2"], outline="")
        self.texte(1072, 148, "PROTECTION DU SERVEUR", 22, C["txt"], anchor="w")
        self.bouclier = cv.create_polygon(0, 0, 0, 0, smooth=True, fill=C["rouge"],
                                          outline=C["txt"], width=self.P(4))
        self.bouclier_txt = self.texte(cx, cy - 4, "0/4", 44, C["txt"])
        self.bouclier_sous = self.texte(cx, cy + 34, "protections", 14, C["txt"], gras=False)
        # les 4 protections, en pastilles
        self.puces_prot = {}
        for i, (cle, nom) in enumerate(PROTECTIONS):
            x = 1062 + i * 122
            fond = self.rrect(x, 498, x + 112, 536, 19, fill=C["fond3"], outline=C["rouge"],
                              width=self.P(2))
            t = self.texte(x + 56, 517, nom, 15, C["txt2"])
            self.puces_prot[cle] = (fond, t, x)

    # ----------------------------------------------- la partie en cours
    def _panneau_partie(self):
        cv = self.cv
        self.rrect(40, 580, 1010, 800, 22, fill=C["fond2"], outline=C["ligne"], width=self.P(2))
        self.part_titre = self.texte(72, 610, "PARTIE EN COURS", 20, C["txt"], anchor="w")
        self.part_mode = self.texte(72, 640, "", 15, C["cyan"], mono=True, anchor="w")
        self.chrono = self.texte(72, 698, "", 60, C["txt"], mono=True, anchor="w")
        self.score_txt = self.texte(72, 768, "", 26, C["jaune"], anchor="w")
        self.coeurs = [cv.create_polygon(0, 0, 0, 0, smooth=True, fill=C["rouge"], outline="")
                       for _ in range(3)]
        # l'appel aux visiteurs (quand personne ne joue)
        self.appel = self.texte(225, 690, "VIENS\nJOUER !", 50, C["rose"], justify="center")
        self.appel_fleche = cv.create_polygon(0, 0, 0, 0, fill=C["rose"], outline="")
        # les 6 missions
        self.tuiles = {}
        for i, (cle, nom, coul) in enumerate(MISSIONS):
            x = 440 + (i % 3) * 186
            y = 600 + (i // 3) * 100
            fond = self.rrect(x, y, x + 172, y + 86, 16, fill=C["fond3"], outline=C["ligne"],
                              width=self.P(3))
            num = self.texte(x + 18, y + 22, "%02d" % (i + 1), 14, C["txt3"], mono=True, anchor="w")
            t = self.texte(x + 18, y + 56, nom, 22, C["txt2"], anchor="w")
            coche = cv.create_line(0, 0, 0, 0, fill=C["fond"], width=self.P(5),
                                   capstyle="round", joinstyle="round")
            self.tuiles[cle] = {"fond": fond, "num": num, "t": t, "coche": coche,
                                "x": x, "y": y, "coul": coul}

    # ------------------------------------------------- meilleurs scores
    def _panneau_top(self):
        cv = self.cv
        self.rrect(1040, 580, 1560, 800, 22, fill=C["fond2"], outline=C["ligne"], width=self.P(2))
        self.texte(1072, 610, "MEILLEURS SCORES", 20, C["txt"], anchor="w")
        self.lignes_top = []
        for i in range(5):
            y = 646 + i * 31
            self.texte(1074, y, str(i + 1), 17, [C["jaune"], C["txt"], C["orange"],
                                                       C["txt2"], C["txt2"]][i], mono=True)
            nom = self.texte(1096, y, "", 17, C["txt"], anchor="w")
            barre = cv.create_rectangle(0, 0, 0, 0, fill=[C["rose"], C["cyan"], C["violet"],
                                                          C["vert"], C["orange"]][i], outline="")
            pts = self.texte(1540, y, "", 17, C["txt"], mono=True, anchor="e")
            self.lignes_top.append((nom, barre, pts, y))
        self.reflet = cv.create_rectangle(0, 0, 0, 0, fill="#ffffff", outline="")
        self.top_vide = self.texte(1300, 712, "", 24, C["jaune"])

    # ------------------------------------------------------- le ticker
    def _ticker(self):
        cv = self.cv
        cv.create_rectangle(0, self.Y(822), self.cw, self.Y(878), fill=C["fond2"], outline="")
        cv.create_line(0, self.Y(822), self.cw, self.Y(822), fill=C["rose"], width=self.P(2))
        self.ticker = cv.create_text(self.cw, self.Y(850), anchor="w", text="",
                                     font=self.f(20, False), fill=C["txt"])
        self.ticker_x = self.cw
        # l'etiquette « en direct », par-dessus le texte qui defile
        cv.create_rectangle(0, self.Y(824), self.X(210), self.Y(878), fill=C["rose"], outline="")
        self.texte(105, 850, "EN DIRECT", 20, C["txt"])
        self._nouveau_ticker()

    def _nouveau_ticker(self):
        morceaux = []
        for t, texte in self.evts_ticker[-6:]:
            morceaux.append("●  %s  %s" % (time.strftime("%H:%M", time.localtime(t)), texte))
        morceaux.append("Le savais-tu ?  " + random.choice(SAVAIS))
        if not (self.partie or {}).get("en_cours"):
            morceaux.append("6 missions · 6 minutes · 3 vies : viens sauver le serveur !")
        self.cv.itemconfigure(self.ticker, text="          ".join(morceaux))
        self.ticker_x = self.cw

    # =================================================================
    #  DONNEES
    # =================================================================
    def _vider_file(self):
        try:
            while True:
                genre, val = self.file.get_nowait()
                if genre == "canal":
                    self._canal(val)
                elif genre == "attaque":
                    self._attaque(val)
        except queue.Empty:
            pass

    def _canal(self, d):
        self.connecte = d is not None
        if not d:
            return
        ancienne = self.partie or {}
        partie = d.get("partie") or {}
        # nouveaux evenements -> ticker
        for e in d.get("evenements") or []:
            cle = (e.get("t"), e.get("texte"))
            if cle not in self.vus:
                self.vus.add(cle)
                self.evts_ticker.append((e.get("t") or time.time(), e.get("texte", "")))
        del self.evts_ticker[:-12]
        # transitions -> animations
        if partie.get("en_cours") and not ancienne.get("en_cours"):
            self.annoncer("NOUVELLE PARTIE !", C["cyan"])
            self.vus = {(e.get("t"), e.get("texte")) for e in d.get("evenements") or []}
        if ancienne.get("en_cours") and partie.get("en_cours"):
            for cle, nom, coul in MISSIONS:
                if (partie.get("missions") or {}).get(cle) and \
                        not (ancienne.get("missions") or {}).get(cle):
                    self.annoncer("✓  %s RÉUSSI !" % NOMS_MISSION[cle], coul, confettis=True)
                    self.pop_missions[cle] = 1.0
            if isinstance(partie.get("vies"), int) and isinstance(ancienne.get("vies"), int) \
                    and partie["vies"] < ancienne["vies"]:
                self.flash_bord = 1.0
        if ancienne.get("en_cours") and not partie.get("en_cours"):
            self.annoncer("PARTIE TERMINÉE · %s pts" % partie.get("score", 0), C["jaune"],
                          confettis=True)
        for cle, _ in PROTECTIONS:
            if d.get(cle) and not self.etat.get(cle):
                self.pop_prot[cle] = 1.0
        self.etat = d
        self.partie = partie
        if time.time() - getattr(self, "t_mesure", 0) > 4:
            self.mur_actif = bool(d.get("firewall"))
        top = d.get("top") or []
        if top != self.top:
            self.top = top
            self.maj_top()
        self.maj_partie()

    def _attaque(self, r):
        if r not in ("ouvert", "bloque") or not self.connecte:
            return
        # le mur suit la MESURE : ce poste entre (pas de mur) ou est bloque
        self.mur_actif = r == "bloque"
        self.t_mesure = time.time()
        voie = random.choice([290, 330, 370])
        for i in range(3):        # une tentative = une petite rafale de paquets
            self.paquets.append({"x": 240 - i * 26, "y": voie, "res": r, "it": None,
                                 "ph": random.uniform(0, 6.3), "chef": i == 0})

    # =================================================================
    #  MISES A JOUR « LENTES » (quand une donnee change)
    # =================================================================
    def maj_partie(self, force=False):
        cv = self.cv
        p = self.partie or {}
        en_cours = bool(p.get("en_cours"))
        missions = p.get("missions") or {}
        etat_jeu = "normal" if en_cours else "hidden"
        for it in (self.chrono, self.score_txt, self.part_mode):
            cv.itemconfigure(it, state=etat_jeu)
        for c in self.coeurs:
            cv.itemconfigure(c, state=etat_jeu)
        cv.itemconfigure(self.appel, state="hidden" if en_cours else "normal")
        cv.itemconfigure(self.appel_fleche, state="hidden" if en_cours else "normal")
        if not self.connecte and not DEMO:
            titre = "LE JEU N'EST PAS ENCORE LANCÉ"
        elif en_cours:
            titre = "PARTIE EN COURS"
        elif p:
            titre = "DERNIÈRE PARTIE : %s pts" % p.get("score", 0)
        else:
            titre = "EN ATTENTE D'UN JOUEUR"
        cv.itemconfigure(self.part_titre, text=titre)
        if en_cours:
            mode = {"classique": "MODE CLASSIQUE", "stress": "MODE STRESS",
                    "libre": "MODE LIBRE"}.get(p.get("mode"), "")
            if p.get("mode") == "stress":
                mode += " · MANCHE %s" % p.get("manche", 1)
            cv.itemconfigure(self.part_mode, text=mode)
            t = p.get("temps")
            if isinstance(t, (int, float)):
                cv.itemconfigure(self.chrono, text="%d:%02d" % divmod(max(0, int(t)), 60))
        for cle, tu in self.tuiles.items():
            fait = bool(missions.get(cle)) and (en_cours or bool(p))
            if fait:
                cv.itemconfigure(tu["fond"], fill=tu["coul"], outline=tu["coul"])
                cv.itemconfigure(tu["t"], fill=C["fond"])
                cv.itemconfigure(tu["num"], fill=melange(tu["coul"], C["fond"], .5))
                x, y = tu["x"], tu["y"]
                cv.coords(tu["coche"], self.X(x + 134), self.Y(y + 44), self.X(x + 144),
                          self.Y(y + 54), self.X(x + 160), self.Y(y + 32))
                cv.itemconfigure(tu["coche"], state="normal")
            else:
                cv.itemconfigure(tu["fond"], fill=C["fond3"],
                                 outline=melange(tu["coul"], C["fond3"], .35 if en_cours else .7))
                cv.itemconfigure(tu["t"], fill=C["txt"] if en_cours else C["txt2"])
                cv.itemconfigure(tu["num"], fill=C["txt3"])
                cv.itemconfigure(tu["coche"], state="hidden")
        nb = sum(1 for cle, _ in PROTECTIONS if self.etat.get(cle))
        self.prot_nb = nb
        for cle, (fond, t, x) in self.puces_prot.items():
            if self.etat.get(cle):
                cv.itemconfigure(fond, fill=C["vert"], outline=C["vert"])
                cv.itemconfigure(t, fill=C["fond"])
            else:
                cv.itemconfigure(fond, fill=C["fond3"], outline=C["rouge"])
                cv.itemconfigure(t, fill=C["txt2"])
        cv.itemconfigure(self.bouclier_txt, text="%d/4" % nb)
        if self.connecte or DEMO:
            lien = ("serveur %s : en ligne" % SERVEUR) if not DEMO else "mode démo"
        else:
            lien = "serveur %s : pas de réponse" % SERVEUR
        cv.itemconfigure(self.etat_lien, text=lien,
                         fill=C["vert"] if (self.connecte or DEMO) else C["orange"])

    def maj_top(self, force=False):
        cv = self.cv
        top = self.top[:5]
        mx = max([max(1, int(e.get("score", 0))) for e in top] or [1])
        self.top_cibles = []
        for i, (nom, barre, pts, y) in enumerate(self.lignes_top):
            if i < len(top):
                cv.itemconfigure(nom, text=str(top[i].get("nom", "?"))[:12])
                cv.itemconfigure(pts, text="%d" % int(top[i].get("score", 0)))
                self.top_cibles.append(max(.04, int(top[i].get("score", 0)) / mx))
            else:
                cv.itemconfigure(nom, text="")
                cv.itemconfigure(pts, text="")
                self.top_cibles.append(0.0)
            if force:
                self.barres[i] = 0.0
        cv.itemconfigure(self.top_vide, text="" if top else "Sois le premier !")

    def annoncer(self, texte, coul, confettis=False):
        self.bannieres.append((texte, coul, confettis))

    # =================================================================
    #  LA BOUCLE D'ANIMATION
    # =================================================================
    def boucle(self):
        t = time.perf_counter()
        dt = min(.1, t - self.t_prec)
        self.t_prec = t
        try:
            self._vider_file()
            if hasattr(self, "titre"):
                self.animer(t - self.t0, dt)
        except tk.TclError:
            pass
        reste = int(1000 / FPS - (time.perf_counter() - t) * 1000)
        self.after(max(4, reste), self.boucle)

    def animer(self, t, dt):
        cv, k = self.cv, self.k
        # --- la pluie de chiffres
        for g in self.gouttes:
            g[2] += g[3] * dt
            if g[2] - g[4] * 20 * k > self.ch:
                g[2] = random.uniform(-80, 0) * k
                if random.random() < .5:
                    cv.itemconfigure(g[0], text="\n".join(random.choice("01")
                                                          for _ in range(g[4])))
            cv.coords(g[0], g[1], g[2])

        # --- le titre qui « glitche » toutes les 4 s
        phase = t % 4
        if phase < .25:
            for it, (bx, by) in zip(self.titre[:2], ((4, 3), (-3, -2))):
                cv.coords(it, self.X(800 + bx + random.uniform(-9, 9)),
                          self.Y(52 + by + random.uniform(-4, 4)))
        elif phase < .3:
            for it, (bx, by) in zip(self.titre[:2], ((4, 3), (-3, -2))):
                cv.coords(it, self.X(800 + bx), self.Y(52 + by))
        bx = 40 + (t * 520) % 1520
        cv.coords(self.balai, self.X(max(40, bx - 200)), self.Y(96), self.X(bx), self.Y(96))
        if int(t * FPS) % FPS == 0 or not cv.itemcget(self.horloge, "text"):
            cv.itemconfigure(self.horloge, text=time.strftime("%H:%M:%S"))

        self._animer_attaque(t, dt)
        self._animer_radar(t, dt)
        self._animer_partie(t, dt)
        self._animer_top(t, dt)

        # --- ticker
        self.ticker_x -= 110 * k * dt
        cv.coords(self.ticker, self.ticker_x, self.Y(850))
        bb = cv.bbox(self.ticker)
        if bb and bb[2] < 0:
            self._nouveau_ticker()

        # --- cadre rouge (vie perdue)
        if self.flash_bord > 0:
            self.flash_bord = max(0.0, self.flash_bord - dt * 1.4)
            on = int(self.flash_bord * 8) % 2 == 0 and self.flash_bord > 0
            cv.itemconfigure(self.cadre, outline=C["rouge"] if on else "")
            cv.tag_raise(self.cadre)

        self._animer_banniere(t, dt)
        self._animer_confettis(dt)

    # ----------------------------------------------------- attaque
    def _animer_attaque(self, t, dt):
        cv, k = self.cv, self.k
        cv.itemconfigure(self.live, state="normal" if int(t * 2) % 2 == 0 else "hidden")
        # onde autour du pirate
        r = 62 + (t * 40) % 50
        cv.coords(self.pirate_onde, self.X(175 - r), self.Y(330 - r), self.X(175 + r), self.Y(330 + r))
        cv.itemconfigure(self.pirate_onde, outline=melange(C["rouge"], C["fond2"], (r - 62) / 50))
        # le mur se monte / se defait
        cible = 1.0 if self.mur_actif else 0.0
        if self.mur_t != cible:
            self.mur_t += (1 if cible > self.mur_t else -1) * dt * 1.6
            self.mur_t = max(0.0, min(1.0, self.mur_t))
        pulse = .5 + .5 * math.sin(t * 3)
        for it, rang in self.briques:
            pleine = self.mur_t * 8 > rang + .5
            if pleine:
                cv.itemconfigure(it, fill=melange("#0f9e6e", "#16d391", pulse * (rang % 2 * .4 + .6)),
                                 outline="#7dffcf", dash=())
            else:
                cv.itemconfigure(it, fill="", outline=C["txt3"], dash=(3, 3))
        actif = self.mur_t > .99
        if not self.connecte and not DEMO:
            mur_txt, mur_col = "jeu fermé", C["txt2"]
        else:
            mur_txt, mur_col = ("ACTIF", C["vert"]) if actif else ("ÉTEINT", C["rouge"])
        cv.itemconfigure(self.mur_etat, text=mur_txt, fill=mur_col)
        # message d'attente
        if not self.connecte and not DEMO:
            msg = "Le jeu n'est pas lancé…" if int(t) % 2 == 0 else "Le pirate attend…"
        else:
            msg = ""
        cv.itemconfigure(self.attente, text=msg)

        # les paquets
        vivants = []
        for pq in self.paquets:
            pq["x"] += 560 * dt
            x = pq["x"]
            y = pq["y"] + math.sin(pq["ph"] + x / 40) * 6
            if pq["res"] == "bloque" and x >= 515 and self.mur_t > .5:
                self._etincelles(515, y, C["vert"])
                if pq["chef"]:
                    self.bloques += 1
                if pq["it"]:
                    cv.delete(pq["it"])
                continue
            if x >= 810:
                self.flash_serveur = 1.0
                if pq["chef"]:
                    self.intrusions += 1
                    self._flottant(870, 220, "INTRUSION !", C["rouge"])
                if pq["it"]:
                    cv.delete(pq["it"])
                self._etincelles(810, y, C["rouge"])
                continue
            if pq["it"] is None:
                coul = C["rouge"] if pq["res"] == "ouvert" else C["jaune"]
                pq["it"] = cv.create_rectangle(0, 0, 0, 0, fill=coul, outline="#ffffff",
                                               width=max(1, k))
            if x > 240:
                cv.coords(pq["it"], self.X(x - 8), self.Y(y - 8), self.X(x + 8), self.Y(y + 8))
            vivants.append(pq)
        self.paquets = vivants
        cv.itemconfigure(self.cpt_bloques, text="%d attaques bloquées" % self.bloques)
        cv.itemconfigure(self.cpt_intrus, text="%d intrusions" % self.intrusions)
        # le serveur clignote rouge quand on entre
        if self.flash_serveur > 0:
            self.flash_serveur = max(0.0, self.flash_serveur - dt * 2.5)
        cv.itemconfigure(self.baie, outline=melange(C["cyan"], C["rouge"], self.flash_serveur * 1.5))
        if int(t * 8) != getattr(self, "_t_voy", -1):
            self._t_voy = int(t * 8)
            for v in self.voyants:
                if random.random() < .35:
                    coul = C["rouge"] if self.flash_serveur > .2 else random.choice(
                        [C["vert"], C["vert"], C["cyan"], "#1a3a2a"])
                    cv.itemconfigure(v, fill=coul)
        # etincelles et textes flottants
        vivantes = []
        for e in self.etincelles:
            e["v"] -= dt
            if e["v"] <= 0:
                cv.delete(e["it"])
                continue
            e["x"] += e["vx"] * dt
            e["y"] += e["vy"] * dt
            cv.coords(e["it"], self.X(e["x"]), self.Y(e["y"]), self.X(e["x"] - e["vx"] * .03),
                      self.Y(e["y"] - e["vy"] * .03))
            vivantes.append(e)
        self.etincelles = vivantes
        restants = []
        for fl in self.flottants:
            fl["v"] -= dt
            if fl["v"] <= 0:
                cv.delete(fl["it"])
                continue
            fl["y"] -= 50 * dt
            cv.coords(fl["it"], self.X(fl["x"]), self.Y(fl["y"]))
            cv.itemconfigure(fl["it"], fill=melange(C["fond2"], fl["c"], min(1, fl["v"] * 2)))
            restants.append(fl)
        self.flottants = restants

    def _etincelles(self, x, y, coul):
        if len(self.etincelles) > 90:
            return
        for _ in range(7):
            a = random.uniform(math.pi * .5, math.pi * 1.5) if x < 600 else random.uniform(0, 6.3)
            v = random.uniform(120, 300)
            it = self.cv.create_line(0, 0, 0, 0, fill=coul, width=max(1, 2 * self.k))
            self.etincelles.append({"it": it, "x": x, "y": y, "vx": math.cos(a) * v,
                                    "vy": math.sin(a) * v, "v": random.uniform(.25, .5)})
        if coul == C["vert"] and random.random() < .34:
            self._flottant(470, y - 30, "BLOQUÉ", C["vert"])

    def _flottant(self, x, y, texte, coul):
        if len(self.flottants) > 6:
            return
        it = self.texte(x, y, texte, 18, coul)
        self.flottants.append({"it": it, "x": x, "y": y, "v": .9, "c": coul})

    # ------------------------------------------------------- radar
    def _animer_radar(self, t, dt):
        cv = self.cv
        cx, cy = self.radar_c
        for i, a in enumerate(self.anneaux):
            r = 60 + ((t * 30 + i * 40) % 120)
            cv.coords(a, self.X(cx - r), self.Y(cy - r), self.X(cx + r), self.Y(cy + r))
            cv.itemconfigure(a, outline=melange(C["cyan"], C["fond2"], (r - 60) / 120))
        ang = (t * 110) % 360
        cv.itemconfigure(self.secteur, start=-ang, extent=40)
        rad = math.radians(ang)
        cv.coords(self.aiguille, self.X(cx), self.Y(cy), self.X(cx + math.cos(rad) * 150),
                  self.Y(cy + math.sin(rad) * 150))
        # des menaces qui apparaissent quand l'aiguille passe
        nb = getattr(self, "prot_nb", 0)
        if random.random() < dt * 3:
            d = random.uniform(95, 145)
            x, y = cx + math.cos(rad) * d, cy + math.sin(rad) * d
            coul = C["rouge"] if random.random() > nb / 4.0 else C["vert"]
            it = cv.create_oval(self.X(x - 6), self.Y(y - 6), self.X(x + 6), self.Y(y + 6),
                                fill=coul, outline="")
            self.blips.append({"it": it, "v": 1.2, "c": coul})
        restants = []
        for b in self.blips:
            b["v"] -= dt
            if b["v"] <= 0:
                cv.delete(b["it"])
                continue
            cv.itemconfigure(b["it"], fill=melange(C["fond2"], b["c"], b["v"] / 1.2))
            restants.append(b)
        self.blips = restants
        cv.tag_raise(self.bouclier)
        cv.tag_raise(self.bouclier_txt)
        cv.tag_raise(self.bouclier_sous)
        # le bouclier respire ; sa couleur suit le nombre de protections
        self.prot_aff += (nb - self.prot_aff) * min(1, dt * 3)
        s = 1 + .04 * math.sin(t * 2.4)
        coul = [C["rouge"], C["orange"], C["jaune"], C["cyan"], C["vert"]]
        i = min(3, int(self.prot_aff))
        c = melange(coul[i], coul[min(4, i + 1)], self.prot_aff - i)
        lx, ly = 84 * s, 100 * s
        pts = []
        # points doubles = coins nets (Tk lisse tout le reste)
        for px, py in ((0, -.92), (.5, -1), (.86, -.8), (.86, -.8), (.86, -.05),
                       (.62, .5), (0, 1), (0, 1), (-.62, .5), (-.86, -.05),
                       (-.86, -.8), (-.86, -.8), (-.5, -1)):
            pts += [self.X(cx + px * lx), self.Y(cy + py * ly)]
        cv.coords(self.bouclier, *pts)
        cv.itemconfigure(self.bouclier, fill=c)
        # pastilles qui « sautent » quand une protection s'allume
        for cle, (fond, txt, x) in self.puces_prot.items():
            v = self.pop_prot.get(cle, 0)
            if v > 0:
                v = max(0.0, v - dt * 2)
                self.pop_prot[cle] = v
                dy = -math.sin(v * math.pi) * 14
                cv.coords(txt, self.X(x + 56), self.Y(517 + dy))

    # ------------------------------------------------------- partie
    def _animer_partie(self, t, dt):
        cv = self.cv
        p = self.partie or {}
        en_cours = bool(p.get("en_cours"))
        if en_cours:
            # score qui compte
            cible = float(p.get("score") or 0)
            ecart = cible - self.score_aff
            self.score_aff = cible if abs(ecart) < 1 else self.score_aff + ecart * min(1, dt * 5)
            cv.itemconfigure(self.score_txt, text="%d pts" % round(self.score_aff))
            tps = p.get("temps")
            if isinstance(tps, (int, float)) and p.get("mode") != "libre" and tps <= 60:
                cv.itemconfigure(self.chrono, fill=C["rouge"] if int(t * 2) % 2 else C["txt"])
            else:
                cv.itemconfigure(self.chrono, fill=C["txt"])
            # coeurs qui battent ; les vies perdues sont grises
            vies = p.get("vies") if isinstance(p.get("vies"), int) else 3
            for i, c in enumerate(self.coeurs):
                vivant = i < vies
                s = 15 * (1 + (.18 * max(0, math.sin(t * 6 + i * .5)) ** 8 if vivant else 0))
                x0, y0 = 300 + i * 46, 768
                pts = []
                for j in range(24):
                    a = j / 24 * 2 * math.pi
                    hx = 16 * math.sin(a) ** 3
                    hy = 13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)
                    pts += [self.X(x0 + hx * s / 16), self.Y(y0 - hy * s / 16)]
                cv.coords(c, *pts)
                cv.itemconfigure(c, fill=C["rouge"] if vivant else C["txt3"])
            # le chrono avance seconde par seconde, meme entre deux lectures
            if int(t) != getattr(self, "_t_sec", -1):
                self._t_sec = int(t)
                self.maj_partie()
        else:
            self.score_aff = 0
            # « VIENS JOUER ! » qui rebondit et change de couleur
            dy = -abs(math.sin(t * 3)) * 16
            cv.coords(self.appel, self.X(225), self.Y(700 + dy))
            cv.itemconfigure(self.appel, fill=melange(C["rose"], C["jaune"], .5 + .5 * math.sin(t * 2)))
            fx = 395 + math.sin(t * 6) * 8
            cv.coords(self.appel_fleche, self.X(fx - 22), self.Y(675), self.X(fx), self.Y(700),
                      self.X(fx - 22), self.Y(725))
            cv.itemconfigure(self.appel_fleche, fill=cv.itemcget(self.appel, "fill"))
        # les tuiles : pop a la reussite, balayage quand personne ne joue
        balaye = int(t * 2.5) % 9
        for i, (cle, nom, coul) in enumerate(MISSIONS):
            tu = self.tuiles[cle]
            v = self.pop_missions.get(cle, 0)
            if v > 0:
                v = max(0.0, v - dt * 1.5)
                self.pop_missions[cle] = v
                cv.itemconfigure(tu["fond"], width=self.P(3 + 6 * v),
                                 outline=melange(tu["coul"], "#ffffff", v))
            elif not en_cours and not (p.get("missions") or {}).get(cle):
                cv.itemconfigure(tu["fond"], outline=coul if i == balaye else
                                 melange(coul, C["fond3"], .7))
            elif en_cours and not (p.get("missions") or {}).get(cle):
                cv.itemconfigure(tu["fond"], outline=melange(coul, C["fond3"],
                                                             .2 + .3 * (.5 + .5 * math.sin(t * 4 + i))))

    # --------------------------------------------------------- top 5
    def _animer_top(self, t, dt):
        cv = self.cv
        cibles = getattr(self, "top_cibles", [0] * 5)
        for i, (nom, barre, pts, y) in enumerate(self.lignes_top):
            self.barres[i] += (cibles[i] - self.barres[i]) * min(1, dt * 2.5)
            x1 = 1230
            x2 = x1 + 230 * self.barres[i]
            cv.coords(barre, self.X(x1), self.Y(y - 9), self.X(x2), self.Y(y + 9))
        if cibles and cibles[0] > 0:
            x1 = 1230
            x = x1 + ((t * 160) % 320) - 30
            fin = 1230 + 230 * self.barres[0]
            if x < fin:
                cv.coords(self.reflet, self.X(max(x1, x)), self.Y(637), self.X(min(fin, x + 18)),
                          self.Y(655))
            else:
                cv.coords(self.reflet, 0, 0, 0, 0)
        else:
            cv.coords(self.reflet, 0, 0, 0, 0)
            cv.itemconfigure(self.top_vide, fill=C["jaune"] if int(t * 2) % 2 else C["orange"])

    # ------------------------------------------------------ banniere
    def _animer_banniere(self, t, dt):
        cv = self.cv
        if self.banniere is None and self.bannieres:
            texte, coul, conf = self.bannieres.pop(0)
            fond = self.rrect(330, -230, 1270, -80, 34, fill=coul, outline="#ffffff",
                              width=self.P(4))
            txt = self.texte(800, -155, texte, 50, C["fond"])
            self.banniere = {"fond": fond, "txt": txt, "t": 0.0, "y": -155}
            if conf:
                self._lancer_confettis()
        b = self.banniere
        if b is None:
            return
        b["t"] += dt
        if b["t"] < .45:
            y = -155 + 605 * ease(b["t"] / .45)
        elif b["t"] < 2.4:
            y = 450 + math.sin((b["t"] - .45) * 6) * 5
        elif b["t"] < 2.85:
            y = 450 - 605 * ease((b["t"] - 2.4) / .45)
        else:
            cv.delete(b["fond"])
            cv.delete(b["txt"])
            self.banniere = None
            return
        cv.move(b["fond"], 0, self.P(y - b["y"]))
        cv.move(b["txt"], 0, self.P(y - b["y"]))
        b["y"] = y
        cv.tag_raise(b["fond"])
        cv.tag_raise(b["txt"])

    def _lancer_confettis(self):
        cols = [C["rose"], C["cyan"], C["jaune"], C["vert"], C["violet"], C["orange"]]
        for _ in range(70):
            it = self.cv.create_rectangle(0, 0, 0, 0, fill=random.choice(cols), outline="")
            a = random.uniform(-math.pi * .95, -math.pi * .05)
            v = random.uniform(300, 760)
            self.confettis.append({"it": it, "x": 800, "y": 450, "vx": math.cos(a) * v,
                                   "vy": math.sin(a) * v, "v": random.uniform(1.6, 2.6),
                                   "s": random.uniform(6, 13)})

    def _animer_confettis(self, dt):
        cv = self.cv
        restants = []
        for c in self.confettis:
            c["v"] -= dt
            if c["v"] <= 0:
                cv.delete(c["it"])
                continue
            c["vy"] += 900 * dt
            c["vx"] *= (1 - dt * .8)
            c["x"] += c["vx"] * dt
            c["y"] += c["vy"] * dt
            s = c["s"] * (.4 + .6 * abs(math.sin(c["v"] * 9)))
            cv.coords(c["it"], self.X(c["x"]), self.Y(c["y"]), self.X(c["x"] + c["s"]),
                      self.Y(c["y"] + s))
            restants.append(c)
        self.confettis = restants


# =============================================================================
if __name__ == "__main__":
    print("=" * 64)
    print(" CENTRE DE CONTRÔLE — The Last Firewall · ATRE")
    print(" Serveur lu : %s (port %d)%s" % (SERVEUR, PORT_CANAL, "  [DÉMO]" if DEMO else ""))
    print(" F11 : plein écran / fenêtre   ·   Ctrl+Q : quitter")
    print("=" * 64)
    app = Vitrine()
    try:
        app.mainloop()
    except KeyboardInterrupt:
        pass
    # sortie directe : evite le « Fatal Python error » de Tk a la fermeture
    os._exit(0)
