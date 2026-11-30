# -*- coding: utf-8 -*-
"""
==============================================================================
 THE LAST FIREWALL  -  application complete
 CEJEF / Division Technique  -  portes ouvertes ATRE
 Auteurs : Berisha Albion, Rodrigo Gonçalves, Emerick Le Gall
==============================================================================
Python + Tkinter uniquement. Aucune dependance, aucun pip install.

    py the_last_firewall.py        (EN ADMINISTRATEUR sur le serveur)

Ce fichier remplace a lui seul : index.html + app.py + jeu_tkinter.py
+ mini_jeu_firewall.py + firewall_ops.py.

------------------------------------------------------------------------------
 LES 5 MISSIONS
------------------------------------------------------------------------------
  1. Pare-feu       plateau glisser-deposer   -> REEL : New-NetFirewallRule
  2. Carte reseau   corriger le DNS           -> REEL : Set-DnsClientServerAddress
  3. Composants     brancher les cables       -> local (puzzle)
  4. Nettoyer un PC supprimer le virus        -> REEL : os.remove
  5. Droits NTFS    donner les bons droits    -> REEL : icacls

 Le tout sous un chronometre de 5 minutes, avec des vies, un score et des
 pop-ups pieges (hameconnage) qui apparaissent pendant la partie.

------------------------------------------------------------------------------
 ORGANISATION DU FICHIER
------------------------------------------------------------------------------
   1. CONFIGURATION ........ a adapter a la machine (interface, DNS, chemins)
   2. MOTEUR SYSTEME ....... les vraies commandes Windows
   3. MISE EN PAGE ......... echelle automatique selon l'ecran
   4. THEME ................ charte graphique CEJEF
   5. DONNEES DU JEU ....... regles, cables, droits, pieges
   6. ANIMATION ............ boucle unique + particules
   7. WIDGETS .............. boutons, pastilles, barres
   8. PLATEAU PARE-FEU ..... la mission 1 (glisser-deposer)
   9. APPLICATION .......... les 5 ecrans, le chrono, les vies, le score

 Contenu   -> partie 5      Design -> parties 3 et 4
 Machine   -> partie 1      Missions 2 a 5 -> partie 9
==============================================================================
"""

import os
import re
import math
import time
import random
import ipaddress
import subprocess
import threading
import tkinter as tk
from tkinter import font as tkfont
from dataclasses import dataclass, field

# =============================================================================
#  1. CONFIGURATION  -  A ADAPTER (valeurs identiques a setup.ps1)
# =============================================================================
INTERFACE   = "Ethernet"           # nom de la carte reseau (Get-NetAdapter)
DNS_ATTENDU = "192.168.100.60"     # IP du bon serveur DNS

MALWARE_PATH = r"C:\PosteInfecte\virus.exe"
DOSSIER_NTFS = os.path.join(os.path.expanduser("~"), "Documents", "Partage_ATRE")
FICHIER_NTFS = os.path.join(DOSSIER_NTFS, "dossier_confidentiel.txt")

NTFS_ID_INVITES = "S-1-5-32-546"   # groupe integre "Invites"
NTFS_ID_EMPLOYE = "employe_atre"
NTFS_ID_ADMIN   = "admin_atre"
NTFS_CIBLE_NOM  = NTFS_ID_ADMIN

PREFIXE_REGLE = "TLF-"

# --- reglages du jeu ---
VIES_MAX       = 3
DUREE          = 300               # duree d'une partie en secondes
POINTS_MISSION = 100
POINTS_PIEGE   = 50
INDICE_DNS     = True              # affiche le bon DNS en exemple
NIVEAU_FIREWALL = 1                # 1 a 5 : difficulte du plateau pare-feu
SENS_PRECIS_DABORD = True          # ordre des regles (voir partie 5)

# --- mode test ---
# True  : AUCUNE commande executee (pour tester l'interface sur son PC)
# False : les vraies commandes Windows tournent (mode portes ouvertes)
MODE_TEST = False
# =============================================================================


# =============================================================================
#  2. MOTEUR SYSTEME : les vraies commandes
# =============================================================================
def run_powershell(cmd):
    if MODE_TEST:
        return True, "", ""
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
            capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode == 0, r.stdout.strip(), r.stderr.strip()
    except Exception as e:
        return False, "", str(e)


def run_cmd(args):
    """Execute un programme (icacls) sans shell : pas de souci de guillemets."""
    if MODE_TEST:
        return True, "", ""
    try:
        r = subprocess.run(
            args, capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode == 0, r.stdout.strip(), r.stderr.strip()
    except Exception as e:
        return False, "", str(e)


REGLES_SYSTEME = [
    ("Bloquer le pirate",     "Inbound",  "Block", "-RemoteAddress 192.168.100.66"),
    ("Autoriser le prof",     "Inbound",  "Allow", "-Protocol TCP -LocalPort 3389"),
    ("Autoriser les cours",   "Outbound", "Allow", "-Protocol TCP -RemotePort 80,443"),
    ("Bloquer les jeux",      "Outbound", "Block", "-Protocol TCP -RemotePort 27015"),
    ("Bloquer tout le reste", "Inbound",  "Block", "-Protocol TCP -LocalPort 4444"),
]


def supprimer_regles_jeu():
    run_powershell('Get-NetFirewallRule -DisplayName "%s*" -ErrorAction '
                   'SilentlyContinue | Remove-NetFirewallRule -ErrorAction '
                   'SilentlyContinue' % PREFIXE_REGLE)


def preparer_dossier():
    try:
        os.makedirs(DOSSIER_NTFS, exist_ok=True)
        if not os.path.exists(FICHIER_NTFS):
            with open(FICHIER_NTFS, "w", encoding="utf-8") as f:
                f.write("Fichier confidentiel - demo portes ouvertes ATRE.")
    except Exception:
        pass


def preparer_virus():
    try:
        os.makedirs(os.path.dirname(MALWARE_PATH), exist_ok=True)
        if not os.path.exists(MALWARE_PATH):
            open(MALWARE_PATH, "w").close()
    except Exception:
        pass


def ip_valide(a):
    try:
        ipaddress.IPv4Address(a)
        return True
    except ValueError:
        return False


def malware_supprime():
    try:
        return not os.path.exists(MALWARE_PATH)
    except Exception:
        return False


def ntfs_ok():
    nom = NTFS_CIBLE_NOM.lower()
    ps = ('$nom = "' + nom + '"; $ok = $false; '
          'try { foreach ($a in (Get-Acl "' + DOSSIER_NTFS + '").Access) { '
          '  $ref = "$($a.IdentityReference.Value)".ToLower(); '
          '  if (($ref -eq $nom -or $ref.EndsWith("\\" + $nom)) -and '
          '      ("$($a.FileSystemRights)" -match "Modify|FullControl|Write")) '
          '    { $ok = $true } } } catch {} '
          'if ($ok) { "OUI" } else { "NON" }')
    got, out, _ = run_powershell(ps)
    return got and "OUI" in out


def lire_status():
    """Etat reel de la machine, relu periodiquement pendant la partie."""
    if MODE_TEST:
        return None
    ok_fw, out_fw, _ = run_powershell(
        "Get-NetFirewallProfile -Profile Domain,Public,Private "
        "| Select-Object -ExpandProperty Enabled")
    ok_dns, out_dns, _ = run_powershell(
        'Get-DnsClientServerAddress -InterfaceAlias "%s" -AddressFamily IPv4 '
        '| Select-Object -ExpandProperty ServerAddresses' % INTERFACE)
    return {"firewall": ("True" in out_fw) if ok_fw else False,
            "dns": (DNS_ATTENDU in out_dns) if ok_dns else False,
            "malware": malware_supprime(), "ntfs": ntfs_ok()}


def action_firewall_rules():
    """Cree les 5 regles puis allume le pare-feu."""
    supprimer_regles_jeu()
    erreurs = []
    for i, (nom, direction, action, filtre) in enumerate(REGLES_SYSTEME, start=1):
        ok, out, err = run_powershell(
            'New-NetFirewallRule -DisplayName "%s%d - %s" -Direction %s '
            '-Action %s %s -Profile Any -ErrorAction Stop'
            % (PREFIXE_REGLE, i, nom, direction, action, filtre))
        if not ok:
            erreurs.append("%s : %s" % (nom, err or out))
    ok_fw, _, err_fw = run_powershell(
        "Set-NetFirewallProfile -Profile Domain,Public,Private -Enabled True")
    if not ok_fw:
        erreurs.append(err_fw or "activation du pare-feu")
    if erreurs:
        return {"error": " | ".join(erreurs)}
    return {"enabled": True, "regles": len(REGLES_SYSTEME)}


def action_dns(dns):
    dns = (dns or "").strip()
    if not ip_valide(dns):
        return {"error": "Adresse DNS invalide."}
    ok, _, err = run_powershell(
        'Set-DnsClientServerAddress -InterfaceAlias "%s" -ServerAddresses "%s"'
        % (INTERFACE, dns))
    if not ok:
        return {"error": err or "Échec (droits administrateur ?)"}
    return {"dns": dns, "correct": dns == DNS_ATTENDU}


def action_delete_malware():
    try:
        if MODE_TEST:
            return {"deleted": True}
        if os.path.exists(MALWARE_PATH):
            os.remove(MALWARE_PATH)
        return {"deleted": True}
    except Exception as e:
        return {"error": str(e)}


def _principal(idv):
    return ("*" + idv) if idv.startswith("S-1-") else idv


def _id_valide(idv):
    return bool(re.match(r"^S-1-[0-9\-]+$", idv)
                or re.match(r"^[A-Za-z0-9_\-]{1,64}$", idv))


def _args_icacls(idv, niveau):
    p = _principal(idv)
    return {"none": ["icacls", DOSSIER_NTFS, "/remove", p],
            "read": ["icacls", DOSSIER_NTFS, "/grant", p + ":(OI)(CI)(RX)"],
            "rw":   ["icacls", DOSSIER_NTFS, "/grant", p + ":(OI)(CI)(M)"]}.get(niveau)


def action_apply_ntfs(regles):
    preparer_dossier()
    erreurs = []
    for idv, niveau in regles:
        if not _id_valide(idv):
            erreurs.append("Identifiant invalide : " + idv)
            continue
        args = _args_icacls(idv, niveau)
        if args is None:
            erreurs.append("Niveau invalide : " + niveau)
            continue
        ok, out, err = run_cmd(args)
        if not ok:
            erreurs.append(err or out or "échec icacls")
    return {"error": " ; ".join(erreurs)} if erreurs else {"ok": True}


def action_reset():
    """Remet la machine dans l'etat NON securise du debut de partie."""
    run_powershell("Set-NetFirewallProfile -Profile Domain,Public,Private "
                   "-Enabled False")
    supprimer_regles_jeu()
    run_powershell('Set-DnsClientServerAddress -InterfaceAlias "%s" '
                   '-ResetServerAddresses' % INTERFACE)
    preparer_dossier()
    for idv in (NTFS_ID_INVITES, NTFS_ID_EMPLOYE, NTFS_ID_ADMIN):
        run_cmd(["icacls", DOSSIER_NTFS, "/remove", _principal(idv)])
    preparer_virus()
    return {"ok": True}


def est_admin():
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# =============================================================================
#  3. MISE EN PAGE ADAPTATIVE
# =============================================================================
class L:
    """Toutes les coordonnees, mises a l'echelle de l'ecran.

    Le jeu est dessine pour 1240x700. Sur un ecran plus petit (portable
    1280x720), tout est reduit pour que la fenetre ne soit jamais coupee.
    """
    K = 1.0

    @staticmethod
    def p(v):
        return int(round(v * L.K))

    @classmethod
    def calculer(cls, largeur_ecran, hauteur_ecran):
        cls.K = max(0.68, min(1.0, (largeur_ecran - 40) / 1260.0,
                              (hauteur_ecran - 120) / 720.0))
        p = cls.p
        cls.W, cls.H = p(1240), p(700)          # fenetre utile
        cls.ENTETE = p(64)                      # bandeau du haut
        cls.ZW, cls.ZH = cls.W, cls.H - cls.ENTETE      # zone des ecrans
        cls.PANNEAU_W = p(330)                  # tiroir des quetes

        # ---- plateau du pare-feu (mission 1) ----
        cls.BW, cls.BH = cls.W - p(36), cls.ZH - p(24)
        cls.CARD_W, cls.CARD_H, cls.GAP = p(322), p(58), p(6)
        cls.PAS = cls.CARD_H + cls.GAP
        cls.RAYON = max(6, p(10))
        cls.TETE = p(44)                        # titres de colonnes
        cls.ZY = cls.TETE + p(10)
        cls.AX1, cls.AX2 = p(6), p(340)
        cls.BX1, cls.BX2 = p(354), p(770)
        cls.RAIL, cls.TLX = p(372), p(392)
        cls.CX1, cls.CX2 = p(786), cls.BW - p(6)
        cls.CORB = (cls.CX1, p(330), cls.CX2, p(420))
        cls.BARRE = (cls.CX1, p(444), cls.CX2, p(456))
        cls.PETITS = (p(464), p(488))
        cls.BOUTON = (cls.CX1, p(496), cls.CX2, p(540))


# =============================================================================
#  4. THEME : la charte de l'ecole
# =============================================================================
class Theme:
    ROSE      = "#e2007a"          # couleur CEJEF
    ROSE_D    = "#c4006c"
    ROSE_PALE = "#fdeaf4"
    ROSE_BORD = "#f0d6e4"
    ROSE_FOND = "#fff7fb"
    ROSE_CLR  = "#e2a9c8"

    FOND    = "#eef0f5"            # gris derriere l'application
    BLANC   = "#ffffff"
    CARTE   = "#ffffff"
    CARTE_H = "#fdfbfc"
    BORD    = "#e4e4ec"
    BORD2   = "#d5d5dd"
    RAIL    = "#f1e3ec"
    SOMBRE  = "#1c222b"            # bandeau des quetes
    SOMBRE2 = "#2b3440"            # barre de la connexion distante

    TXT  = "#222222"
    TXT2 = "#5a5a68"
    TXT3 = "#9a9aa8"

    BLEU      = "#2f6bff"
    BLEU_D    = "#1e57e6"
    VERT      = "#2e9e4f"
    VERT_D    = "#26863f"
    VERT_FOND = "#eaf6ed"
    VERT_TXT  = "#227a3c"
    ROUGE     = "#e14545"
    ROUGE_D   = "#c0392b"
    ROUGE_FND = "#fdeded"
    AMBRE     = "#e08b00"
    AMBRE_FND = "#fff6e5"
    JAUNE     = "#ffd23f"
    JAUNE_TXT = "#5a4500"
    GRIS      = "#b9bcc7"
    GRIS_CLR  = "#f1f1f5"
    VIOLET    = "#7a4fd8"

    ACTION = {"ALLOW": VERT, "DENY": ROUGE}
    PROTO  = {"TCP": BLEU, "UDP": VIOLET, "ICMP": AMBRE, "ANY": TXT3}

    polices = {}
    EMOJI = False

    @classmethod
    def init_polices(cls):
        UI, MONO = "Segoe UI", "Consolas"
        EMO = "Segoe UI Emoji" if cls.EMOJI else UI

        def t(base):
            return max(7, int(round(base * L.K)))

        cls.polices = {
            "geant":   tkfont.Font(family=UI, size=t(28), weight="bold"),
            "titre":   tkfont.Font(family=UI, size=t(17)),
            "score":   tkfont.Font(family=UI, size=t(20), weight="bold"),
            "h2":      tkfont.Font(family=UI, size=t(12), weight="bold"),
            "h3":      tkfont.Font(family=UI, size=t(10), weight="bold"),
            "base":    tkfont.Font(family=UI, size=t(10)),
            "petit":   tkfont.Font(family=UI, size=t(9)),
            "mini":    tkfont.Font(family=UI, size=t(8), weight="bold"),
            "mono":    tkfont.Font(family=MONO, size=t(9)),
            "mono_p":  tkfont.Font(family=MONO, size=t(8)),
            "hud":     tkfont.Font(family=EMO, size=t(10), weight="bold"),
            "ico":     tkfont.Font(family=EMO, size=t(20)),
            "ico2":    tkfont.Font(family=EMO, size=t(26)),
            "logo":    tkfont.Font(family=UI, size=t(13), weight="bold"),
            "logo2":   tkfont.Font(family=UI, size=t(8), weight="bold"),
        }

    @classmethod
    def f(cls, nom):
        return cls.polices[nom]


def ico(emoji, repli=""):
    """Emoji si le Tcl/Tk de la machine sait l'afficher, sinon un repli texte."""
    return emoji if Theme.EMOJI else repli


# =============================================================================
#  5. DONNEES DU JEU
# =============================================================================
MISSIONS = ["firewall", "dns", "cables", "malware", "ntfs"]
NOM_MISSION = {"firewall": "Pare-feu", "dns": "Carte réseau", "cables": "Câblage",
               "malware": "Nettoyage du PC", "ntfs": "Droits du dossier"}
LIBELLE_TACHE = {
    "firewall": "1. Ordonner les règles du pare-feu",
    "dns":      "2. Corriger le serveur DNS",
    "cables":   "3. Brancher correctement les câbles",
    "malware":  "4. Nettoyer l'ordinateur infecté",
    "ntfs":     "5. Régler les droits du dossier partagé",
}


# ------------------------------------------------------------------ pare-feu
@dataclass
class Regle:
    """Une regle de pare-feu du plateau.

    rang   : position attendue (1 = tout en haut). None => regle DANGEREUSE.
    lecon  : explication affichee dans le bilan de la mission.
    danger : pourquoi la regle ne doit pas exister.
    """
    id: str
    service: str
    action: str
    proto: str
    src: str
    dst: str
    port: str
    priorite: int
    rang: int = None
    lecon: str = ""
    danger: str = ""
    couverture: float = field(default=0.0, init=False)

    def __post_init__(self):
        self.couverture = round(self._ip(self.src) * .40 + self._ip(self.dst) * .35
                                + self._port(self.port) * .25, 3)

    @staticmethod
    def _ip(v):
        v = v.lower()
        if v in ("any", "*", "0.0.0.0/0"):
            return 1.0
        for masque, poids in (("/8", .85), ("/16", .6), ("/24", .3)):
            if masque in v:
                return poids
        return .06 if ("/32" in v or "/" not in v) else .5

    @staticmethod
    def _port(v):
        v = str(v).lower()
        if v in ("any", "*", "tous"):
            return 1.0
        return .55 if "-" in v else (.3 if "," in v else .1)

    @property
    def finesse(self):
        """Champ le plus restrictif : c'est lui qui decide de l'ordre."""
        return min(self._ip(self.src), self._ip(self.dst), self._port(self.port))

    @property
    def dangereuse(self):
        return self.rang is None

    def resume(self):
        return "%s %s  %s → %s  :%s" % (self.action, self.proto, self.src,
                                        self.dst, self.port)

    def analyse(self):
        """Constats FACTUELS : on ne dit jamais « dangereuse », on decrit."""
        ps, pd, pp = self._ip(self.src), self._ip(self.dst), self._port(self.port)
        lignes = [
            ("Source", "une seule machine" if ps <= .1 else
             ("un sous-réseau entier" if ps < .8 else
              "n'importe qui, y compris Internet")),
            ("Destination", "un seul serveur" if pd <= .1 else
             ("un sous-réseau entier" if pd < .8 else "toutes les machines")),
            ("Ports", "un seul service" if pp <= .15 else
             ("quelques services" if pp < .8 else "les 65535 ports")),
            ("Trafic", "environ %d %% du trafic" % round(self.couverture * 100)),
        ]
        if self.couverture > .8:
            lignes.append(("Conséquence",
                           "aucune règle en dessous ne sera jamais évaluée"
                           if self.action == "ALLOW" else
                           "tout ce qui n'a pas été traité plus haut sera bloqué"))
        return lignes


# Les 5 jeux de regles. NIVEAU_FIREWALL (partie 1) choisit lequel est joue.
NIVEAUX_FIREWALL = {
    1: [
        Regle("a1", "Blocage du poste compromis", "DENY", "TCP",
              "203.0.113.66/32", "192.168.10.5/32", "3389", 10, 1,
              "Une machine précise vers un serveur précis : la règle la plus "
              "fine, donc la première."),
        Regle("a2", "Administration du serveur", "ALLOW", "TCP",
              "192.168.10.20/32", "192.168.10.5/32", "22", 20, 2,
              "Un administrateur identifié vers un seul service."),
        Regle("a3", "Navigation des employés", "ALLOW", "TCP",
              "192.168.10.0/24", "any", "80,443", 30, 3,
              "Tout un sous-réseau vers le Web : plus large, donc en dessous."),
        Regle("a4", "Blocage par défaut", "DENY", "ANY", "any", "any", "any", 99, 4,
              "Le filet de sécurité attrape le reste : toujours en dernier."),
        Regle("ax", "Accès total temporaire", "ALLOW", "ANY", "any", "any", "any",
              1, None, danger="Elle autorise tout le trafic : le pare-feu laisse "
                              "tout passer et les autres règles ne servent plus."),
    ],
    2: [
        Regle("b1", "Isolation du poste infecté", "DENY", "ANY",
              "192.168.20.77/32", "any", "any", 5, 1,
              "Isoler une machine compromise prime sur toute autorisation."),
        Regle("b2", "Sauvegarde vers le NAS", "ALLOW", "TCP",
              "192.168.20.8/32", "192.168.20.40/32", "445", 15, 2,
              "Source unique vers destination unique : rien de plus précis."),
        Regle("b3", "Accès à la base de données", "ALLOW", "TCP",
              "192.168.20.0/24", "192.168.20.30/32", "3306", 25, 3,
              "Un sous-réseau vers UN serveur."),
        Regle("b4", "Résolution de noms", "ALLOW", "UDP",
              "192.168.20.0/24", "any", "53", 35, 4,
              "La destination s'ouvre à tout Internet : la règle descend."),
        Regle("b5", "Blocage du partage de fichiers", "DENY", "TCP",
              "any", "any", "6881-6889", 45, 5,
              "Toutes les sources, mais une plage de ports limitée."),
        Regle("b6", "Blocage par défaut", "DENY", "ANY", "any", "any", "any", 99, 6,
              "Le blocage final ferme la politique."),
        Regle("bx", "Maintenance à distance", "ALLOW", "TCP",
              "any", "192.168.20.0/24", "any", 8, None,
              danger="Tous les ports du sous-réseau ouverts à n'importe qui : "
                     "un attaquant n'a plus qu'à choisir son service."),
    ],
    3: [
        Regle("c1", "Caméra de sécurité", "ALLOW", "TCP",
              "192.168.30.12/32", "192.168.30.200/32", "554", 10, 1,
              "/32 vers /32 : le maximum de précision."),
        Regle("c2", "Supervision réseau", "ALLOW", "UDP",
              "192.168.30.15/32", "192.168.30.0/24", "161", 20, 2,
              "Source unique, destination élargie à un /24."),
        Regle("c3", "Impression", "ALLOW", "TCP",
              "192.168.30.0/24", "192.168.30.50/32", "9100", 30, 3,
              "Ici c'est la source qui s'élargit."),
        Regle("c4", "Messagerie interne", "ALLOW", "TCP",
              "192.168.30.0/24", "192.168.0.0/16", "993", 40, 4,
              "/24 vers /16 : les deux côtés sont larges."),
        Regle("c5", "Blocage du ping externe", "DENY", "ICMP",
              "any", "192.168.0.0/16", "any", 50, 5,
              "Source quelconque vers tout le réseau."),
        Regle("c6", "Blocage par défaut", "DENY", "ANY", "any", "any", "any", 99, 6,
              "Toujours en dernier."),
        Regle("cx", "Accès invité", "ALLOW", "ANY", "192.168.0.0/16", "any", "any",
              12, None, danger="Tous les ports, toutes les destinations, pour tout "
                               "le réseau : elle court-circuite les six autres."),
    ],
    4: [
        Regle("d1", "Blocage d'un attaquant connu", "DENY", "ANY",
              "198.51.100.23/32", "any", "any", 5, 1,
              "Bloquer une IP identifiée : la plus prioritaire."),
        Regle("d2", "VPN du télétravail", "ALLOW", "UDP",
              "198.51.100.40/32", "192.168.40.1/32", "1194", 15, 2,
              "Une source connue vers la passerelle, sur un seul port."),
        Regle("d3", "Serveur web public", "ALLOW", "TCP",
              "any", "192.168.40.80/32", "443", 25, 3,
              "Source ouverte, mais destination et port uniques."),
        Regle("d4", "Mises à jour système", "ALLOW", "TCP",
              "192.168.40.0/24", "any", "443", 35, 4,
              "Un sous-réseau vers tout Internet, sur un port unique."),
        Regle("d5", "Blocage des sorties inconnues", "DENY", "TCP",
              "192.168.40.0/24", "any", "any", 45, 5,
              "Même source mais TOUS les ports : sous la règle précédente, "
              "sinon elle l'annule."),
        Regle("d6", "Blocage par défaut", "DENY", "ANY", "any", "any", "any", 99, 6,
              "Le filet final."),
        Regle("dx", "Support informatique", "ALLOW", "TCP",
              "any", "192.168.40.0/24", "3389", 18, None,
              danger="Le Bureau à distance ouvert à Internet : la porte d'entrée "
                     "n°1 des rançongiciels. Ça doit passer par le VPN."),
        Regle("dy", "Diagnostic réseau", "ALLOW", "ANY",
              "192.168.40.0/24", "192.168.40.0/24", "any", 22, None,
              danger="Tout est autorisé entre toutes les machines internes : un "
                     "seul poste infecté contamine tout le réseau."),
    ],
    5: [
        Regle("e1", "Quarantaine d'un poste", "DENY", "ANY",
              "10.0.5.66/32", "any", "any", 5, 1,
              "La quarantaine prime sur toute autorisation."),
        Regle("e2", "Réplication de base", "ALLOW", "TCP",
              "10.0.5.30/32", "10.0.5.31/32", "5432", 12, 2,
              "Machine à machine sur un port unique."),
        Regle("e3", "Console d'administration", "ALLOW", "TCP",
              "10.0.5.10/32", "10.0.5.0/24", "22", 20, 3,
              "Source unique, destination élargie."),
        Regle("e4", "Postes vers les applications", "ALLOW", "TCP",
              "10.0.0.0/16", "10.0.5.0/24", "443", 30, 4,
              "Un /16 vers un /24 : la source devient très large."),
        Regle("e5", "Blocage du trafic inter-sites", "DENY", "ANY",
              "10.0.0.0/16", "10.0.0.0/16", "any", 40, 5,
              "Après les autorisations précises, sinon elle les annule."),
        Regle("e6", "Blocage par défaut", "DENY", "ANY", "any", "any", "any", 99, 6,
              "La dernière ligne de défense."),
        Regle("ex", "Sauvegarde externalisée", "ALLOW", "TCP",
              "any", "10.0.5.0/24", "any", 15, None,
              danger="Une sauvegarde n'a besoin ni de tous les ports ni de toutes "
                     "les sources : elle expose tous les serveurs."),
        Regle("ey", "Télémétrie", "ALLOW", "UDP", "10.0.0.0/16", "any", "any",
              25, None, danger="Tous les ports UDP vers l'extérieur : le canal "
                               "rêvé pour exfiltrer des données."),
    ],
}


def verifier_coherence():
    """Garde-fou pour qui edite les regles (avertissement en console)."""
    for num, regles in NIVEAUX_FIREWALL.items():
        utiles = sorted([r for r in regles if not r.dangereuse], key=lambda r: r.rang)
        if [r.rang for r in utiles] != list(range(1, len(utiles) + 1)):
            print("[!] Niveau %d : rangs incorrects." % num)
        for a, b in zip(utiles, utiles[1:]):
            if a.finesse > b.finesse + .12:
                print("[!] Niveau %d : « %s » est moins précise que « %s » alors "
                      "qu'elle est placée avant." % (num, a.service, b.service))


# ------------------------------------------------------------------- cablage
NODES = [
    {"id": "poste",    "nom": "Poste",    "x": 150, "y": 90,  "ico": ("💻", "PC")},
    {"id": "switch",   "nom": "Switch",   "x": 390, "y": 90,  "ico": ("🔀", "SW")},
    {"id": "parefeu",  "nom": "Pare-feu", "x": 390, "y": 240, "ico": ("🧱", "FW")},
    {"id": "serveur",  "nom": "Serveur",  "x": 150, "y": 240, "ico": ("🖥️", "SRV")},
    {"id": "internet", "nom": "Internet", "x": 630, "y": 240, "ico": ("☁️", "NET")},
]
CABLES_OK = {("poste", "switch"), ("parefeu", "switch"),
             ("parefeu", "serveur"), ("internet", "parefeu")}

# --------------------------------------------------------------------- NTFS
GROUPES = [{"id": NTFS_ID_INVITES, "nom": "Invités (inconnus)", "ico": ("🧒", "?")},
           {"id": NTFS_ID_EMPLOYE, "nom": "Employé", "ico": ("👤", "E")},
           {"id": NTFS_ID_ADMIN, "nom": "Administrateur", "ico": ("🛠️", "A")}]
NIVEAUX_DROITS = [("none", "Aucun"), ("read", "Lecture"), ("rw", "Lecture + Écriture")]
DROITS_ATTENDUS = {NTFS_ID_INVITES: "none", NTFS_ID_EMPLOYE: "read",
                   NTFS_ID_ADMIN: "rw"}

# ------------------------------------------------------------------- pieges
PIEGES = [
    ("CADEAU", "Bravo ! Vous avez gagné un téléphone !\nCliquez pour le réclamer.",
     "Réclamer mon cadeau", "Fermer (c'est une arnaque)"),
    ("ALERTE VIRUS", "Votre PC est infecté ! Installez\nSuperNettoyeur2000 tout de suite.",
     "Installer maintenant", "Ignorer"),
    ("MOT DE PASSE", "Votre session expire.\nRetapez vite votre mot de passe ici.",
     "Entrer mon mot de passe", "Ne pas répondre"),
    ("MESSAGE URGENT", "Le patron demande un virement urgent.\nCliquez pour payer.",
     "Payer maintenant", "Vérifier d'abord"),
    ("CLÉ USB", "Une clé USB a été trouvée.\nOuvrez-la pour voir ce qu'il y a dedans.",
     "Ouvrir la clé", "La confier à l'informaticien"),
    ("MISE À JOUR", "Windows doit être mis à jour sur :\nwindows-gratuit-update.ru",
     "Télécharger", "Fermer le site"),
    ("SONDAGE", "Répondez à ce sondage et gagnez 1000 CHF !\nEntrez votre numéro de carte.",
     "Participer", "Refuser"),
    ("AMI INCONNU", "Un inconnu veut se connecter à ton écran\npour t'aider. Tu acceptes ?",
     "Accepter le contrôle", "Refuser"),
]


# =============================================================================
#  6. ANIMATION : une seule boucle pour tout le jeu
# =============================================================================
def ease_out(t):
    return 1 - (1 - t) ** 3


def ease_ressort(t):
    return 1 + 2.70158 * (t - 1) ** 3 + 1.70158 * (t - 1) ** 2


def lineaire(t):
    return t


class Moteur:
    """Un seul minuteur Tk pour TOUTES les animations.

    La progression est calculee sur le temps reel : une animation dure la meme
    chose sur une machine lente ou rapide. Relancer une animation sur la meme
    cle remplace la precedente : deux animations ne peuvent pas se battre pour
    la meme carte.
    """

    def __init__(self, widget, fps=60):
        self.widget = widget
        self.periode = max(8, int(1000 / fps))
        self.taches = {}
        self.job = None
        self._n = 0

    def animer(self, duree, maj, fin=None, courbe=ease_out, cle=None):
        if cle is None:
            self._n += 1
            cle = "_a%d" % self._n
        self.taches[cle] = {"t0": time.perf_counter(), "d": max(.02, duree),
                            "maj": maj, "fin": fin, "c": courbe}
        if self.job is None:
            self.job = self.widget.after(self.periode, self._tick)
        return cle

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
            avance = min(1.0, (maintenant - t["t0"]) / t["d"])
            try:
                t["maj"](t["c"](avance))
            except tk.TclError:
                self.taches.pop(cle, None)
                continue
            if avance >= 1.0:
                self.taches.pop(cle, None)
                if t["fin"]:
                    try:
                        t["fin"]()
                    except tk.TclError:
                        pass
        if self.taches:
            self.job = self.widget.after(self.periode, self._tick)


class Particules:
    """Gerbes et confettis : une seule tache d'animation par nuage."""

    def __init__(self, moteur, cv):
        self.moteur, self.cv = moteur, cv

    def gerbe(self, x, y, couleur, n=16, duree=.7):
        pieces = []
        for _ in range(n):
            a, v = random.uniform(0, math.tau), random.uniform(80, 240)
            s = random.uniform(3, 6)
            pieces.append((self.cv.create_oval(x, y, x + s, y + s, fill=couleur,
                                               outline=""),
                           math.cos(a) * v, math.sin(a) * v, s))

        def maj(t):
            tt = t * duree
            for pid, vx, vy, s in pieces:
                px, py = x + vx * tt, y + vy * tt + 400 * tt * tt
                self.cv.coords(pid, px, py, px + s, py + s)

        self.moteur.animer(duree, maj, courbe=lineaire,
                           fin=lambda: [self.cv.delete(p[0]) for p in pieces])

    def confettis(self, x1, x2, n=60, duree=2.2):
        couleurs = [Theme.ROSE, Theme.VERT, Theme.BLEU, Theme.JAUNE, Theme.VIOLET]
        pieces = []
        for _ in range(n):
            px = random.uniform(x1, x2)
            pieces.append((self.cv.create_rectangle(px, -12, px + 6, -4,
                                                    fill=random.choice(couleurs),
                                                    outline=""),
                           px, random.uniform(-28, 28), random.uniform(120, 300),
                           random.uniform(0, 6)))

        def maj(t):
            tt = t * duree
            for pid, px, vx, vy, ph in pieces:
                nx = px + vx * tt + math.sin(tt * 4 + ph) * 12
                ny = -12 + vy * tt + 120 * tt * tt
                self.cv.coords(pid, nx, ny, nx + 6, ny + 8)

        self.moteur.animer(duree, maj, courbe=lineaire,
                           fin=lambda: [self.cv.delete(p[0]) for p in pieces])


# =============================================================================
#  7. WIDGETS DESSINES
# =============================================================================
def pts_rrect(x1, y1, x2, y2, r):
    r = max(0, min(r, abs(x2 - x1) / 2, abs(y2 - y1) / 2))
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
            x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]


def rrect(cv, x1, y1, x2, y2, r=10, **kw):
    return cv.create_polygon(pts_rrect(x1, y1, x2, y2, r), smooth=True, **kw)


def assombrir(couleur, f=.12):
    r, g, b = (int(couleur[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(max(0, int(c * (1 - f))) for c in (r, g, b))


class Bouton:
    """Bouton arrondi dessine sur un canvas (pas le bouton gris de tkinter)."""

    def __init__(self, cv, x1, y1, x2, y2, texte, commande, couleur=None,
                 texte_couleur=None, police="h3", r=None):
        self.cv, self.commande = cv, commande
        self.couleur = couleur or Theme.ROSE
        self.texte_couleur = texte_couleur or Theme.BLANC
        self.actif = True
        self.tag = "b%d" % random.randint(0, 10 ** 9)
        r = L.RAYON if r is None else r
        self.fond = rrect(cv, x1, y1, x2, y2, r, fill=self.couleur, outline="",
                          tags=self.tag)
        self.label = cv.create_text((x1 + x2) / 2, (y1 + y2) / 2, text=texte,
                                    font=Theme.f(police), fill=self.texte_couleur,
                                    tags=self.tag)
        cv.tag_bind(self.tag, "<Button-1>", lambda e: self._clic())
        cv.tag_bind(self.tag, "<Enter>", lambda e: self._survol(True))
        cv.tag_bind(self.tag, "<Leave>", lambda e: self._survol(False))

    def _survol(self, entre):
        if not self.actif:
            return
        self.cv.itemconfigure(self.fond, fill=assombrir(self.couleur)
                              if entre else self.couleur)
        self.cv.configure(cursor="hand2" if entre else "")

    def _clic(self):
        if self.actif and self.commande:
            self.commande()

    def configurer(self, texte=None, couleur=None, actif=None, commande=None):
        if texte is not None:
            self.cv.itemconfigure(self.label, text=texte)
        if couleur is not None:
            self.couleur = couleur
        if commande is not None:
            self.commande = commande
        if actif is not None:
            self.actif = actif
        self.cv.itemconfigure(self.fond,
                              fill=self.couleur if self.actif else Theme.GRIS)
        self.cv.itemconfigure(self.label,
                              fill=self.texte_couleur if self.actif else Theme.BLANC)


class BoutonWidget(tk.Canvas):
    """Meme bouton, mais utilisable dans un Frame (ecrans 2 a 5)."""

    def __init__(self, parent, texte, commande, fond, couleur=None,
                 texte_couleur=None, police="h3", r=None, padx=None, pady=None,
                 largeur=None):
        self.police = Theme.f(police)
        self.texte = texte
        self.couleur = couleur or Theme.ROSE
        self.texte_couleur = texte_couleur or Theme.BLANC
        self.commande = commande
        self.actif = True
        self.r = L.RAYON if r is None else r
        self.padx = L.p(20) if padx is None else padx
        self.pady = L.p(11) if pady is None else pady
        self.largeur_fixe = largeur
        super().__init__(parent, bg=fond, highlightthickness=0, cursor="hand2")
        self._dessiner()
        self.bind("<Enter>", lambda e: self._dessiner(assombrir(self.couleur)))
        self.bind("<Leave>", lambda e: self._dessiner())
        self.bind("<Button-1>", lambda e: self.actif and self.commande
                  and self.commande())

    def _dessiner(self, couleur=None):
        h = self.police.metrics("linespace") + 2 * self.pady
        w = self.largeur_fixe or (self.police.measure(self.texte) + 2 * self.padx)
        self.configure(width=w, height=h)
        self.delete("all")
        rrect(self, 0, 0, w, h, self.r,
              fill=(couleur or self.couleur) if self.actif else Theme.GRIS,
              outline="")
        self.create_text(w / 2, h / 2, text=self.texte, font=self.police,
                         fill=self.texte_couleur if self.actif else Theme.BLANC)

    def configurer(self, texte=None, couleur=None, actif=None, texte_couleur=None):
        if texte is not None:
            self.texte = texte
        if couleur is not None:
            self.couleur = couleur
        if texte_couleur is not None:
            self.texte_couleur = texte_couleur
        if actif is not None:
            self.actif = actif
            self.configure(cursor="hand2" if actif else "arrow")
        self._dessiner()


class Pilule(tk.Canvas):
    """Pastille arrondie du bandeau (chrono / score / vies)."""

    def __init__(self, parent, fond):
        self.police = Theme.f("hud")
        self.fill, self.fg = Theme.GRIS_CLR, Theme.TXT
        self.label = None
        super().__init__(parent, width=10,
                         height=self.police.metrics("linespace") + L.p(12),
                         bg=fond, highlightthickness=0)

    def set(self, texte, fill=None, fg=None):
        self.fill, self.fg = fill or self.fill, fg or self.fg
        h = self.police.metrics("linespace") + L.p(12)
        w = self.police.measure(texte) + L.p(26)
        self.configure(width=w, height=h)
        self.delete("all")
        rrect(self, 0, 0, w, h, h / 2, fill=self.fill, outline="")
        self.label = self.create_text(w / 2, h / 2, text=texte, fill=self.fg,
                                      font=self.police)


class Barre:
    """Barre de progression : on modifie des coordonnees, on ne recree rien."""

    def __init__(self, moteur, cv, x1, y1, x2, y2, couleur=None):
        self.moteur, self.cv = moteur, cv
        self.x1, self.y1, self.x2, self.y2 = x1, y1, x2, y2
        self.r = (y2 - y1) / 2
        self.valeur = 0.0
        self.couleur = couleur or Theme.ROSE
        rrect(cv, x1, y1, x2, y2, self.r, fill=Theme.RAIL, outline="")
        self.barre = rrect(cv, x1, y1, x1 + self.r * 2, y2, self.r,
                           fill=self.couleur, outline="")

    def aller_a(self, valeur, couleur=None, duree=.42):
        if couleur:
            self.couleur = couleur
            self.cv.itemconfigure(self.barre, fill=couleur)
        depart, delta = self.valeur, valeur - self.valeur

        def maj(t):
            self.valeur = depart + delta * t
            largeur = max(self.r * 2,
                          (self.x2 - self.x1) * max(0.0, min(1.0, self.valeur)))
            self.cv.coords(self.barre, *pts_rrect(self.x1, self.y1,
                                                  self.x1 + largeur, self.y2,
                                                  self.r))
            self.cv.itemconfigure(self.barre,
                                  state="normal" if self.valeur > .001 else "hidden")

        self.moteur.animer(duree, maj, cle="barre")


# =============================================================================
#  8. LE PLATEAU DU PARE-FEU  (mission 1)
# =============================================================================
class Carte:
    """Une regle dessinee sur le plateau."""

    def __init__(self, plateau, regle):
        self.pl, self.cv, self.r = plateau, plateau.cv, regle
        self.tag = "k" + regle.id
        self.x = self.y = 0
        self.verdict = None
        self.visible = False

    def dessiner(self, x, y):
        cv, r, t, p = self.cv, self.r, self.tag, L.p
        cv.delete(t)
        self.x, self.y, self.visible = x, y, True
        W, H, R = L.CARD_W, L.CARD_H, L.RAYON
        accent = Theme.ACTION[r.action]

        rrect(cv, x - p(3), y - p(3), x + W + p(3), y + H + p(3), R + p(3),
              fill="", outline="", tags=(t, t + "-halo"))
        rrect(cv, x + p(1), y + p(3), x + W + p(1), y + H + p(3), R,
              fill="#e2e2ea", outline="", tags=(t, t + "-ombre"))
        rrect(cv, x, y, x + W, y + H, R, fill=Theme.CARTE, outline=Theme.BORD,
              width=1, tags=(t, t + "-corps"))
        rrect(cv, x, y + p(9), x + p(4), y + H - p(9), 2, fill=accent, outline="",
              tags=(t, t + "-bande"))
        for i in range(3):
            for j in range(2):
                cx, cy = x + p(15) + j * p(5), y + H / 2 - p(5) + i * p(5)
                cv.create_oval(cx, cy, cx + p(2), cy + p(2), fill=Theme.ROSE_CLR,
                               outline="", tags=(t, t + "-grip"))
        bw = Theme.f("mini").measure(r.action) + p(15)
        rrect(cv, x + p(30), y + p(9), x + p(30) + bw, y + p(26), p(8),
              fill=accent, outline="", tags=(t, t + "-badge"))
        cv.create_text(x + p(30) + bw / 2, y + p(17), text=r.action,
                       font=Theme.f("mini"), fill=Theme.BLANC,
                       tags=(t, t + "-action"))
        px = x + p(37) + bw
        pw = Theme.f("mini").measure(r.proto) + p(13)
        rrect(cv, px, y + p(9), px + pw, y + p(26), p(8), fill=Theme.GRIS_CLR,
              outline="", tags=(t, t + "-pb"))
        cv.create_text(px + pw / 2, y + p(17), text=r.proto, font=Theme.f("mini"),
                       fill=Theme.PROTO.get(r.proto, Theme.TXT2),
                       tags=(t, t + "-proto"))
        cv.create_text(px + pw + p(9), y + p(17), anchor="w", text=r.service,
                       font=Theme.f("h3"), fill=Theme.TXT, tags=(t, t + "-nom"))
        cv.create_text(x + p(30), y + p(40), anchor="w", font=Theme.f("mono_p"),
                       fill=Theme.TXT2, tags=(t, t + "-tech"),
                       text="%s → %s  :%s" % (r.src, r.dst, r.port))
        gx1, gx2 = x + W - p(80), x + W - p(14)
        cv.create_line(gx1, y + p(41), gx2, y + p(41), fill=Theme.RAIL,
                       width=p(4), capstyle="round", tags=(t, t + "-j0"))
        cv.create_line(gx1, y + p(41), gx1 + (gx2 - gx1) * max(.06, r.couverture),
                       y + p(41), fill=accent, width=p(4), capstyle="round",
                       tags=(t, t + "-j1"))
        cv.create_text(gx2, y + p(24), anchor="e", text="portée",
                       font=Theme.f("mini"), fill=Theme.TXT3, tags=(t, t + "-jl"))

        cv.tag_bind(t, "<Button-1>", lambda e: self.pl.prendre(self, e))
        cv.tag_bind(t, "<Double-Button-1>", lambda e: self.pl.basculer(self))
        cv.tag_bind(t, "<Enter>", lambda e: self.survol(True))
        cv.tag_bind(t, "<Leave>", lambda e: self.survol(False))

    def survol(self, entre):
        if self.pl.drag or self.verdict:
            return
        self.cv.itemconfigure(self.tag + "-corps",
                              fill=Theme.CARTE_H if entre else Theme.CARTE)
        self.cv.configure(cursor="hand2" if entre else "")

    def contour(self, couleur=None, epaisseur=1, fond=None, halo=None):
        self.cv.itemconfigure(self.tag + "-corps", outline=couleur or Theme.BORD,
                              width=epaisseur, fill=fond or Theme.CARTE)
        self.cv.itemconfigure(self.tag + "-halo", fill=halo or "")

    def selectionner(self, oui):
        if not self.verdict:
            self.contour(Theme.ROSE if oui else None, 2 if oui else 1,
                         Theme.ROSE_FOND if oui else None,
                         Theme.ROSE_PALE if oui else None)

    def soulever(self, oui):
        self.cv.move(self.tag + "-ombre", L.p(4) if oui else -L.p(4),
                     L.p(6) if oui else -L.p(6))
        self.contour(Theme.ROSE if oui else None, 2 if oui else 1,
                     Theme.ROSE_FOND if oui else None,
                     Theme.ROSE_PALE if oui else None)
        if oui:
            self.cv.tag_raise(self.tag)

    def marquer(self, verdict):
        self.verdict = verdict
        ok = verdict == "ok"
        self.contour(Theme.VERT if ok else Theme.ROUGE, 2,
                     Theme.VERT_FOND if ok else Theme.ROUGE_FND)

    def effacer_verdict(self):
        self.verdict = None
        self.contour()

    def poser(self, x, y):
        self.cv.move(self.tag, x - self.x, y - self.y)
        self.x, self.y = x, y

    def aller_a(self, x, y, duree=.24, courbe=ease_out, fin=None):
        x0, y0 = self.x, self.y
        if abs(x - x0) < .5 and abs(y - y0) < .5:
            self.pl.moteur.arreter(self.tag)
            if fin:
                fin()
            return
        self.pl.moteur.animer(
            duree, lambda t: self.poser(x0 + (x - x0) * t, y0 + (y - y0) * t),
            fin=fin, courbe=courbe, cle=self.tag)

    def secouer(self, duree=.42):
        force, base = L.p(11), self.x

        def maj(t):
            self.poser(base + math.sin(t * math.pi * 5) * force * (1 - t), self.y)

        self.pl.moteur.animer(duree, maj, fin=lambda: self.poser(base, self.y),
                              courbe=lineaire, cle=self.tag)

    def clignoter(self, couleur=None, fois=3, duree=1.2):
        couleur = couleur or Theme.AMBRE

        def maj(t):
            on = math.sin(t * math.pi * 2 * fois) > 0
            self.contour(couleur if on else None, 2 if on else 1, None,
                         couleur if on else None)

        self.pl.moteur.animer(duree, maj, fin=self.contour, courbe=lineaire,
                              cle=self.tag + "-cl")

    def effacer(self):
        self.pl.moteur.arreter(self.tag)
        self.cv.delete(self.tag)
        self.visible = False


class PlateauFirewall(tk.Frame):
    """Mission 1 : ordonner les regles, jeter celles qui sont dangereuses.

    Quand l'ordre est bon, le plateau appelle on_valider() : c'est l'application
    qui execute alors les VRAIES commandes PowerShell.
    """

    def __init__(self, master, moteur, on_valider=None, on_error=None, **kw):
        super().__init__(master, bg=Theme.BLANC, **kw)
        self.moteur = moteur
        self.on_valider, self.on_error = on_valider, on_error
        self.regles = NIVEAUX_FIREWALL[NIVEAU_FIREWALL]
        self.utiles = [r for r in self.regles if not r.dangereuse]
        self.pieges = [r for r in self.regles if r.dangereuse]

        self.cartes, self.dispo, self.politique, self.jetees = {}, [], [], []
        self.drag = self.cible = self.selection = None
        self.historique = []
        self.verrouille = False

        self.cv = tk.Canvas(self, width=L.BW, height=L.BH, bg=Theme.BLANC,
                            highlightthickness=0)
        self.cv.pack(padx=L.p(18), pady=L.p(6))
        self.particules = Particules(moteur, self.cv)
        self.cv.bind("<B1-Motion>", self.glisser)
        self.cv.bind("<ButtonRelease-1>", self.lacher)

        self._decor()
        self.nouvelle_donne()

    # ------------------------------------------------------------------ decor
    def _decor(self):
        cv, p = self.cv, L.p

        def colonne(x1, x2, titre, sous, couleur):
            rrect(cv, x1 - p(6), L.ZY - p(8), x2 + p(6), L.BH - p(4), L.RAYON + p(4),
                  fill=Theme.ROSE_FOND, outline=Theme.ROSE_BORD)
            cv.create_text(x1 + p(2), p(12), anchor="w", text=titre,
                           font=Theme.f("h2"), fill=Theme.TXT)
            cv.create_text(x1 + p(2), p(30), anchor="w", text=sous,
                           font=Theme.f("petit"), fill=Theme.TXT3)
            cv.create_line(x1 - p(6), p(40), x2 + p(6), p(40), fill=couleur,
                           width=p(2))

        colonne(L.AX1, L.AX2, "Règles disponibles", "glisse-les vers la politique",
                Theme.ROSE)
        colonne(L.BX1, L.BX2, "Politique du pare-feu",
                "lue de haut en bas, la première correspondance gagne", Theme.VERT)
        colonne(L.CX1, L.CX2, "Analyse", "clique une règle pour l'inspecter",
                Theme.VIOLET)

        self.vide_a = cv.create_text((L.AX1 + L.AX2) / 2, L.ZY + p(140), text="",
                                     width=p(260), justify="center",
                                     font=Theme.f("petit"), fill=Theme.TXT3)
        self.rail = cv.create_line(L.RAIL, L.ZY, L.RAIL, L.ZY + p(20),
                                   fill=Theme.RAIL, width=p(3))
        self.fantome = rrect(cv, L.TLX, L.ZY, L.TLX + L.CARD_W, L.ZY + L.CARD_H,
                             L.RAYON, fill="", outline=Theme.ROSE, width=2,
                             dash=(6, 4), state="hidden")
        self.vide_b = cv.create_text(
            L.TLX + L.CARD_W / 2, L.ZY + p(110), width=p(280), justify="center",
            font=Theme.f("petit"), fill=Theme.TXT3,
            text="Dépose ici ta première règle.\n\n"
                 "Celle du haut est évaluée en premier.")

        # --- panneau d'analyse ---
        self.p_vide = cv.create_text(
            (L.CX1 + L.CX2) / 2, L.ZY + p(120), width=L.CX2 - L.CX1 - p(24),
            justify="center", font=Theme.f("petit"), fill=Theme.TXT3,
            text="Le panneau décrit ce qu'une règle laisse réellement passer.\n\n"
                 "À toi d'en déduire où la placer — ou s'il faut la jeter.")
        self.p_items = []
        y = L.ZY + p(4)
        self.p_service = cv.create_text(L.CX1 + p(10), y, anchor="nw",
                                        width=L.CX2 - L.CX1 - p(20),
                                        font=Theme.f("h3"), fill=Theme.TXT, text="")
        self.p_badge = rrect(cv, L.CX1 + p(10), y + p(26), L.CX1 + p(70),
                             y + p(44), p(8), fill=Theme.VERT, outline="")
        self.p_badge_t = cv.create_text(L.CX1 + p(40), y + p(35), text="",
                                        font=Theme.f("mini"), fill=Theme.BLANC)
        self.p_prio = cv.create_text(L.CX2 - p(10), y + p(35), anchor="e", text="",
                                     font=Theme.f("mono_p"), fill=Theme.TXT3)
        self.p_items += [self.p_service, self.p_badge, self.p_badge_t, self.p_prio]
        base = y + p(58)
        self.p_champs = []
        for i in range(4):
            lbl = cv.create_text(L.CX1 + p(10), base + i * p(19), anchor="w",
                                 text="", font=Theme.f("mini"), fill=Theme.TXT3)
            val = cv.create_text(L.CX1 + p(96), base + i * p(19), anchor="w",
                                 text="", font=Theme.f("mono"), fill=Theme.TXT)
            self.p_champs.append((lbl, val))
            self.p_items += [lbl, val]
        self.p_items.append(cv.create_line(L.CX1 + p(10), base + p(84),
                                           L.CX2 - p(10), base + p(84),
                                           fill=Theme.ROSE_BORD))
        self.p_items.append(cv.create_text(L.CX1 + p(10), base + p(98), anchor="w",
                                           font=Theme.f("mini"), fill=Theme.ROSE,
                                           text="CE QUE CETTE RÈGLE LAISSE PASSER"))
        self.p_analyse = []
        for i in range(5):
            lbl = cv.create_text(L.CX1 + p(10), base + p(118) + i * p(18),
                                 anchor="w", text="", font=Theme.f("mini"),
                                 fill=Theme.TXT3)
            val = cv.create_text(L.CX1 + p(86), base + p(118) + i * p(18),
                                 anchor="w", text="", width=L.CX2 - L.CX1 - p(96),
                                 font=Theme.f("petit"), fill=Theme.TXT2)
            self.p_analyse.append((lbl, val))
            self.p_items += [lbl, val]
        for it in self.p_items:
            cv.itemconfigure(it, state="hidden")

        # --- corbeille ---
        x1, y1, x2, y2 = L.CORB
        self.corb = rrect(cv, x1, y1, x2, y2, L.RAYON + p(3), fill=Theme.BLANC,
                          outline=Theme.ROSE_CLR, width=2, dash=(7, 5))
        self.corb_ico = cv.create_text(x1 + p(40), (y1 + y2) / 2,
                                       text=ico("🗑️", "✕"), font=Theme.f("ico"),
                                       fill=Theme.ROSE_CLR)
        self.corb_txt = cv.create_text(x1 + p(72), y1 + p(32), anchor="w",
                                       text="Supprimer une règle",
                                       font=Theme.f("h3"), fill=Theme.ROSE)
        self.corb_sous = cv.create_text(x1 + p(72), y1 + p(54), anchor="w",
                                        width=x2 - x1 - p(84),
                                        font=Theme.f("petit"), fill=Theme.TXT3,
                                        text="glisse ici une règle qui ne doit "
                                             "pas exister")

        # --- bas de colonne ---
        self.lbl_prog = cv.create_text(L.CX1, L.BARRE[1] - p(13), anchor="w",
                                       text="", font=Theme.f("mini"),
                                       fill=Theme.TXT2)
        self.barre = Barre(self.moteur, cv, *L.BARRE)
        y1, y2 = L.PETITS
        milieu = (L.CX1 + L.CX2) / 2
        self.btn_indice = Bouton(cv, L.CX1, y1, milieu - p(3), y2, "Indice",
                                 self.indice, couleur=Theme.GRIS_CLR,
                                 texte_couleur=Theme.TXT2, police="mini", r=p(7))
        self.btn_annuler = Bouton(cv, milieu + p(3), y1, L.CX2, y2,
                                  "Annuler  Ctrl+Z", self.annuler,
                                  couleur=Theme.GRIS_CLR, texte_couleur=Theme.TXT2,
                                  police="mini", r=p(7))
        self.btn = Bouton(cv, *L.BOUTON, texte="Appliquer au pare-feu",
                          commande=self.verifier, couleur=Theme.ROSE)

        self.band_fond = rrect(cv, L.BX1, L.BH - p(56), L.BX2, L.BH - p(10),
                               L.RAYON, fill=Theme.ROSE_PALE, outline="",
                               state="hidden")
        self.band_txt = cv.create_text((L.BX1 + L.BX2) / 2, L.BH - p(33), text="",
                                       width=L.BX2 - L.BX1 - p(28),
                                       font=Theme.f("petit"), fill=Theme.TXT,
                                       state="hidden")
        self.job_band = None

    # ------------------------------------------------------------------ jeu
    def nouvelle_donne(self):
        for c in self.cartes.values():
            c.effacer()
        self.cartes, self.politique, self.jetees, self.historique = {}, [], [], []
        self.drag = self.cible = self.selection = None
        self.verrouille = False
        self.btn.configurer(texte="Appliquer au pare-feu", couleur=Theme.ROSE,
                            actif=True, commande=self.verifier)
        ids = [r.id for r in self.regles]
        random.shuffle(ids)
        self.dispo = ids
        for i, rid in enumerate(ids):
            regle = next(r for r in self.regles if r.id == rid)
            c = Carte(self, regle)
            self.cartes[rid] = c
            c.dessiner(-L.CARD_W - L.p(20), self.y_slot(i))
            self.after(55 * i, lambda cc=c: cc.aller_a(L.AX1 + L.p(8), cc.y, .40))
        self.maj_zones()

    def y_slot(self, i):
        return L.ZY + i * L.PAS

    def liste_de(self, zone):
        return self.dispo if zone == "dispo" else self.politique

    def zone_de(self, rid):
        return "dispo" if rid in self.dispo else "politique"

    def placer(self, anime=True):
        trou_zone, trou_i = (self.cible if self.cible and self.cible[0] != "corbeille"
                             else (None, None))
        for nom, liste, x in (("dispo", self.dispo, L.AX1 + L.p(8)),
                              ("politique", self.politique, L.TLX)):
            decale = 0
            for i, rid in enumerate(liste):
                if trou_zone == nom and i == trou_i:
                    decale = 1
                c = self.cartes[rid]
                y = self.y_slot(i + decale)
                if anime:
                    c.aller_a(x, y, .18)
                else:
                    self.moteur.arreter(c.tag)
                    c.poser(x, y)
        self.maj_zones()

    def maj_zones(self):
        cv, p = self.cv, L.p
        cv.delete("noeud")
        n = len(self.politique)
        for i in range(n):
            y = self.y_slot(i) + L.CARD_H / 2
            c = self.cartes[self.politique[i]]
            couleur = (Theme.VERT if c.verdict == "ok" else
                       Theme.ROUGE if c.verdict == "ko" else Theme.ROSE)
            cv.create_oval(L.RAIL - p(10), y - p(10), L.RAIL + p(10), y + p(10),
                           fill=Theme.BLANC, outline=couleur, width=2, tags="noeud")
            cv.create_text(L.RAIL, y, text=str(i + 1), font=Theme.f("mini"),
                           fill=couleur, tags="noeud")
        cv.coords(self.rail, L.RAIL, L.ZY, L.RAIL,
                  max(L.ZY + p(20), self.y_slot(max(n - 1, 0)) + L.CARD_H / 2))
        cv.itemconfigure(self.vide_b, state="hidden" if n else "normal")
        cv.itemconfigure(self.vide_a, state="normal" if not self.dispo else "hidden",
                         text="Toutes les règles sont traitées.\n"
                              "Applique ta configuration →" if not self.dispo else "")
        total = len(self.regles)
        traitees = len(self.politique) + len(self.jetees)
        cv.itemconfigure(self.lbl_prog, text="%d / %d règles traitées"
                                             % (traitees, total))
        if not self.verrouille:
            self.barre.aller_a(traitees / total if total else 0)
            reste = total - traitees
            self.btn.configurer(texte="Appliquer au pare-feu" if not reste
                                else "Appliquer  (%d de côté)" % reste)
        self.btn_annuler.configurer(actif=bool(self.historique))

    # --------------------------------------------------------------- panneau
    def selectionner(self, carte):
        if self.selection and self.selection is not carte:
            self.selection.selectionner(False)
        self.selection = carte
        carte.selectionner(True)
        cv, r = self.cv, carte.r
        cv.itemconfigure(self.p_vide, state="hidden")
        for it in self.p_items:
            cv.itemconfigure(it, state="normal")
        cv.itemconfigure(self.p_service, text=r.service)
        cv.itemconfigure(self.p_badge, fill=Theme.ACTION[r.action])
        cv.itemconfigure(self.p_badge_t, text=r.action)
        cv.itemconfigure(self.p_prio, text="priorité %d" % r.priorite)
        for (lbl, val), (nom, valeur) in zip(
                self.p_champs, [("PROTOCOLE", r.proto), ("SOURCE", r.src),
                                ("DESTINATION", r.dst), ("PORT", r.port)]):
            cv.itemconfigure(lbl, text=nom)
            cv.itemconfigure(val, text=valeur)
        analyse = r.analyse()
        for i, (lbl, val) in enumerate(self.p_analyse):
            if i < len(analyse):
                cv.itemconfigure(lbl, text=analyse[i][0].upper())
                cv.itemconfigure(val, text=analyse[i][1],
                                 fill=Theme.AMBRE if analyse[i][0] == "Conséquence"
                                 else Theme.TXT2)
            else:
                cv.itemconfigure(lbl, text="")
                cv.itemconfigure(val, text="")

    def message(self, texte, couleur=None, duree=3200, fond=None):
        cv = self.cv
        cv.itemconfigure(self.band_fond, state="normal", fill=fond or Theme.ROSE_PALE)
        cv.itemconfigure(self.band_txt, state="normal", text=texte,
                         fill=couleur or Theme.TXT)
        cv.tag_raise(self.band_fond)
        cv.tag_raise(self.band_txt)
        if self.job_band:
            try:
                self.after_cancel(self.job_band)
            except Exception:
                pass
        self.job_band = self.after(duree, self.cacher_message)

    def cacher_message(self):
        self.cv.itemconfigure(self.band_fond, state="hidden")
        self.cv.itemconfigure(self.band_txt, state="hidden")

    # ---------------------------------------------------------- glisser-poser
    def prendre(self, carte, event):
        if self.verrouille or self.drag:
            return
        zone = self.zone_de(carte.r.id)
        liste = self.liste_de(zone)
        index = liste.index(carte.r.id)
        liste.remove(carte.r.id)
        self.moteur.arreter(carte.tag)
        carte.effacer_verdict()
        carte.soulever(True)
        self.drag = {"carte": carte, "zone": zone, "index": index,
                     "x": event.x, "y": event.y, "bouge": 0}
        self.cible = (zone, index)
        self.cv.configure(cursor="fleur")
        self.placer()
        self.fantome_a(self.cible)

    def annuler_drag(self):
        d = self.drag
        if not d:
            return
        self.drag = self.cible = None
        d["carte"].soulever(False)
        self.cv.configure(cursor="")
        self.cv.itemconfigure(self.fantome, state="hidden")
        self.liste_de(d["zone"]).insert(d["index"], d["carte"].r.id)
        self.placer()

    def glisser(self, event):
        d = self.drag
        if not d:
            return
        dx, dy = event.x - d["x"], event.y - d["y"]
        d["x"], d["y"] = event.x, event.y
        d["bouge"] += abs(dx) + abs(dy)
        c = d["carte"]
        self.cv.move(c.tag, dx, dy)
        c.x += dx
        c.y += dy
        nouvelle = self.zone_sous(event.x, event.y)
        if nouvelle != self.cible:
            self.cible = nouvelle
            self.surligner_corbeille(nouvelle[0] == "corbeille", not c.r.dangereuse)
            self.placer()
            self.fantome_a(nouvelle)

    def zone_sous(self, x, y):
        cx1, cy1, cx2, cy2 = L.CORB
        m = L.p(12)
        if cx1 - m <= x <= cx2 + m and cy1 - m <= y <= cy2 + m:
            return ("corbeille", 0)
        zone = "politique" if x >= L.BX1 - L.p(18) else "dispo"
        i = int(round((y - L.ZY) / L.PAS))
        return (zone, max(0, min(len(self.liste_de(zone)), i)))

    def fantome_a(self, cible):
        if not cible or cible[0] != "politique":
            self.cv.itemconfigure(self.fantome, state="hidden")
            return
        y = self.y_slot(cible[1])
        self.cv.coords(self.fantome, *pts_rrect(L.TLX, y, L.TLX + L.CARD_W,
                                                y + L.CARD_H, L.RAYON))
        self.cv.itemconfigure(self.fantome, state="normal")
        self.cv.tag_raise(self.fantome)

    def surligner_corbeille(self, actif, refus=False):
        cv = self.cv
        couleur = Theme.AMBRE if (actif and refus) else (
            Theme.ROUGE if actif else Theme.ROSE_CLR)
        cv.itemconfigure(self.corb, width=3 if actif else 2, outline=couleur,
                         fill=Theme.ROUGE_FND if actif else Theme.BLANC)
        cv.itemconfigure(self.corb_ico, fill=couleur)
        cv.itemconfigure(self.corb_txt, fill=couleur,
                         text="Garder cette règle" if (actif and refus)
                         else "Supprimer une règle")
        cv.itemconfigure(self.corb_sous,
                         text="cette règle protège le réseau" if (actif and refus)
                         else ("lâche pour supprimer" if actif else
                               "glisse ici une règle qui ne doit pas exister"))

    def lacher(self, event):
        d = self.drag
        if not d:
            return
        self.drag = None
        c = d["carte"]
        c.soulever(False)
        self.cv.configure(cursor="")
        self.cv.itemconfigure(self.fantome, state="hidden")
        self.surligner_corbeille(False)
        cible = self.cible or (d["zone"], d["index"])
        self.cible = None

        if d["bouge"] < 6:                       # simple clic : inspection
            self.liste_de(d["zone"]).insert(d["index"], c.r.id)
            self.placer()
            self.selectionner(c)
            return
        if cible[0] == "corbeille":
            self.jeter(c, d["zone"], d["index"])
            return
        liste = self.liste_de(cible[0])
        liste.insert(min(cible[1], len(liste)), c.r.id)
        self.historique.append((c.r.id, d["zone"], d["index"]))
        self.selectionner(c)
        self.placer()
        c.aller_a(L.AX1 + L.p(8) if cible[0] == "dispo" else L.TLX,
                  self.y_slot(liste.index(c.r.id)), .26, ease_ressort)

    def basculer(self, carte):
        """Double-clic : envoie la carte dans l'autre colonne, sans glisser."""
        if self.verrouille:
            return
        self.annuler_drag()
        rid = carte.r.id
        zone = self.zone_de(rid)
        origine = self.liste_de(zone)
        index = origine.index(rid)
        origine.remove(rid)
        (self.politique if zone == "dispo" else self.dispo).append(rid)
        self.historique.append((rid, zone, index))
        self.selectionner(carte)
        self.placer()

    def annuler(self):
        if self.verrouille or not self.historique:
            return
        rid, zone, index = self.historique.pop()
        carte = self.cartes[rid]
        for liste in (self.dispo, self.politique):
            if rid in liste:
                liste.remove(rid)
        if rid in self.jetees:
            self.jetees.remove(rid)
            carte.dessiner(L.CORB[0], L.CORB[1])
        cible = self.liste_de(zone)
        cible.insert(min(index, len(cible)), rid)
        self.placer()
        self.message("Action annulée.", Theme.TXT2, 1500)

    # ------------------------------------------------------------ corbeille
    def jeter(self, carte, zone, index):
        liste = self.liste_de(zone)
        if not carte.r.dangereuse:
            liste.insert(index, carte.r.id)
            self.placer()
            carte.aller_a(L.AX1 + L.p(8) if zone == "dispo" else L.TLX,
                          self.y_slot(liste.index(carte.r.id)), .22,
                          fin=carte.secouer)
            carte.marquer("ko")
            self.after(1100, carte.effacer_verdict)
            self.message("« %s » protège le réseau : elle doit rester dans la "
                         "politique." % carte.r.service, Theme.AMBRE, 3400,
                         Theme.AMBRE_FND)
            if self.on_error:
                self.on_error("Règle utile jetée")
            return

        self.jetees.append(carte.r.id)
        self.historique.append((carte.r.id, zone, index))
        cx, cy = (L.CORB[0] + L.CORB[2]) / 2, (L.CORB[1] + L.CORB[3]) / 2
        x0, y0 = carte.x, carte.y

        def maj(t):
            carte.poser(x0 + (cx - L.CARD_W / 2 - x0) * t,
                        y0 + (cy - L.CARD_H / 2 - y0) * t)
            self.cv.scale(carte.tag, carte.x + L.CARD_W / 2,
                          carte.y + L.CARD_H / 2, .93, .93)

        def fin():
            carte.effacer()
            self.particules.gerbe(cx, cy, Theme.ROSE, 18)
            self.secouer_corbeille()

        self.moteur.animer(.34, maj, fin=fin, cle=carte.tag)
        if self.selection is carte:
            self.selection = None
        self.placer()
        self.message("Bien vu. " + carte.r.danger, Theme.VERT_TXT, 5000,
                     Theme.VERT_FOND)

    def secouer_corbeille(self):
        items = [self.corb, self.corb_ico, self.corb_txt, self.corb_sous]
        etat = {"x": 0.0}

        def maj(t):
            cible = math.sin(t * math.pi * 4) * L.p(6) * (1 - t)
            for it in items:
                self.cv.move(it, cible - etat["x"], 0)
            etat["x"] = cible

        self.moteur.animer(.4, maj, courbe=lineaire, cle="corbeille")

    # --------------------------------------------------------------- indice
    def indice(self):
        if self.verrouille:
            return
        piege = next((rid for rid in self.politique
                      if self.cartes[rid].r.dangereuse), None)
        if piege:
            self.cartes[piege].clignoter()
            self.surligner_corbeille(True)
            self.after(1300, lambda: self.surligner_corbeille(False))
            self.message("Cette règle n'a rien à faire dans la politique : "
                         "regarde ce qu'elle laisse passer.", Theme.AMBRE, 4000,
                         Theme.AMBRE_FND)
            return
        for position, regle in enumerate(sorted(self.utiles, key=self.rang)):
            if not (position < len(self.politique)
                    and self.politique[position] == regle.id):
                self.cartes[regle.id].clignoter()
                self.message("« %s » doit être évaluée en position %d."
                             % (regle.service, position + 1), Theme.AMBRE, 4000,
                             Theme.AMBRE_FND)
                return
        self.message("Tout est en place : applique la configuration.",
                     Theme.VERT_TXT, 2500, Theme.VERT_FOND)

    # --------------------------------------------------------- verification
    def rang(self, r):
        return r.rang if SENS_PRECIS_DABORD else len(self.utiles) + 1 - r.rang

    def _decalage(self, i):
        return sum(1 for rid in self.politique[:i] if self.cartes[rid].r.dangereuse)

    def bien_place(self, i, carte):
        return (not carte.r.dangereuse
                and self.rang(carte.r) == i + 1 - self._decalage(i))

    def verifier(self):
        if self.verrouille:
            return
        dangers = [self.cartes[r] for r in self.politique
                   if self.cartes[r].r.dangereuse]
        oublis = [self.cartes[r] for r in self.dispo
                  if not self.cartes[r].r.dangereuse]
        mauvais = []
        for i, rid in enumerate(self.politique):
            c = self.cartes[rid]
            if c.r.dangereuse:
                c.marquer("ko")
                continue
            if self.bien_place(i, c):
                c.marquer("ok")
            else:
                c.marquer("ko")
                mauvais.append(c)
        self.maj_zones()

        if not (dangers or oublis or mauvais):
            self.verrouille = True
            self.btn.configurer(texte="Envoi au pare-feu…", actif=False)
            self.message("Politique cohérente. Application des règles sur le "
                         "serveur…", Theme.VERT_TXT, 4000, Theme.VERT_FOND)
            if self.on_valider:
                self.on_valider()
            return

        for j, c in enumerate(mauvais):
            self.after(80 * j, c.secouer)
        if dangers:
            self.surligner_corbeille(True)
            self.after(1200, lambda: self.surligner_corbeille(False))

        def pl(n, texte):
            return str(n) + " " + texte.replace("~", "s" if n > 1 else "")

        bouts = []
        if dangers:
            bouts.append(pl(len(dangers), "règle~ dangereuse~ encore active~"))
        if oublis:
            bouts.append(pl(len(oublis), "règle~ laissée~ de côté"))
        if mauvais:
            bouts.append(pl(len(mauvais), "mal ordonnée~"))
        self.message("Configuration incomplète : " + ", ".join(bouts)
                     + ". Les cartes vertes sont bien placées.", Theme.ROUGE_D,
                     5000, Theme.ROUGE_FND)
        self.after(2600, self.nettoyer_verdicts)
        if self.on_error:
            self.on_error("Configuration du pare-feu incorrecte")

    def nettoyer_verdicts(self):
        if self.verrouille:
            return
        for c in self.cartes.values():
            if c.verdict and c.visible:
                c.effacer_verdict()
        self.maj_zones()

    # ------------------------------------------------ retours de l'application
    def succes(self, nb_regles):
        """Appele par l'application quand PowerShell a repondu OK."""
        self.verrouille = True
        self.barre.aller_a(1.0, Theme.VERT)
        self.btn.configurer(texte="✓  Pare-feu actif", couleur=Theme.VERT,
                            actif=False)
        self.message("%d règles créées sur le serveur, pare-feu allumé !"
                     % nb_regles, Theme.VERT_TXT, 6000, Theme.VERT_FOND)
        for j, rid in enumerate(self.politique):
            self.after(80 * j, lambda i=j: self.particules.gerbe(
                L.RAIL, self.y_slot(i) + L.CARD_H / 2, Theme.VERT, 7, .6))
        self.after(200, lambda: self.particules.confettis(L.BX1, L.BX2))

    def echec_systeme(self, erreur):
        """Appele si PowerShell a echoue : on redonne la main au joueur."""
        self.verrouille = False
        self.btn.configurer(texte="Appliquer au pare-feu", actif=True)
        self.message("Le serveur a refusé : " + erreur[:90], Theme.ROUGE_D, 6000,
                     Theme.ROUGE_FND)


# =============================================================================
#  9. APPLICATION
# =============================================================================
class App(tk.Tk):

    def __init__(self):
        super().__init__()
        self.withdraw()
        self.title("CEJEF — Division Technique — The Last Firewall")
        self.configure(bg=Theme.FOND)
        self.resizable(False, False)
        L.calculer(self.winfo_screenwidth(), self.winfo_screenheight())
        Theme.EMOJI = self._test_emoji()
        Theme.init_polices()
        verifier_coherence()

        self.moteur = Moteur(self)

        # --- etat de la partie ---
        self.taches = {k: False for k in MISSIONS}
        self.taches_prev = dict(self.taches)
        self.score, self.temps, self.vies = 0, DUREE, VIES_MAX
        self.en_cours = False
        self.job_timer = self.job_piege = self.job_poll = None
        self.job_toast = self.job_pulse = None
        self.popup = None
        self.dernier_piege = -1
        self.cables, self.selection_noeud = set(), None
        self.ecran_courant = "home"
        self.choix_droits = {}
        self.virus_choisi = False

        self.cadre = tk.Frame(self, bg=Theme.BLANC, highlightbackground="#c9c9d2",
                              highlightthickness=1)
        self.cadre.pack(fill="both", expand=True, padx=L.p(12), pady=L.p(12))

        self._entete()
        self._corps()
        self._panneau_quetes()
        self._ecrans()
        self.toast_cv = tk.Canvas(self.cadre, height=L.p(36), bg=Theme.BLANC,
                                  highlightthickness=0)

        self.bind("<Escape>", lambda e: self.montrer("home"))
        self.bind("<Control-z>", lambda e: self._ctrl_z())
        self.protocol("WM_DELETE_WINDOW", self._quitter)

        self.maj_taches()
        self.maj_hud()
        self.ecran_demarrage()
        self.after(60, self._afficher)

    def _test_emoji(self):
        """Certains Tcl/Tk plantent sur les emoji : on verifie avant d'en mettre."""
        try:
            t = tk.Label(self, text="\U0001F9F1")
            t.destroy()
            return True
        except Exception:
            return False

    def _afficher(self):
        self.update_idletasks()
        x = (self.winfo_screenwidth() - self.winfo_width()) // 2
        y = max(0, (self.winfo_screenheight() - self.winfo_height()) // 2 - 20)
        self.geometry("+%d+%d" % (x, y))
        self.deiconify()

    def _ctrl_z(self):
        """Ctrl+Z n'a de sens que sur le plateau du pare-feu."""
        if self.ecran_courant == "firewall":
            self.plateau.annuler()

    # =====================================================================
    #  BANDEAU
    # =====================================================================
    def _entete(self):
        p = L.p
        h = tk.Frame(self.cadre, bg=Theme.BLANC)
        h.pack(side="top", fill="x", padx=p(22), pady=p(10))
        tk.Frame(self.cadre, bg=Theme.BORD, height=1).pack(side="top", fill="x")

        marque = tk.Frame(h, bg=Theme.BLANC, cursor="hand2")
        marque.pack(side="left")
        barres = tk.Canvas(marque, width=p(33), height=p(30), bg=Theme.BLANC,
                           highlightthickness=0)
        barres.pack(side="left", padx=(0, p(10)))
        for i, (ht, c) in enumerate([(16, "#333333"), (24, Theme.ROSE),
                                     (20, "#333333"), (28, "#555555")]):
            barres.create_rectangle(i * p(9), p(29 - ht), i * p(9) + p(6), p(29),
                                    fill=c, outline="")
        txt = tk.Frame(marque, bg=Theme.BLANC)
        txt.pack(side="left")
        tk.Label(txt, text="CEJEF", bg=Theme.BLANC, fg=Theme.TXT,
                 font=Theme.f("logo")).pack(anchor="w")
        tk.Label(txt, text="DIVISION TECHNIQUE", bg=Theme.BLANC, fg=Theme.ROSE,
                 font=Theme.f("logo2")).pack(anchor="w")
        for w in [marque, barres, txt] + list(txt.winfo_children()):
            w.bind("<Button-1>", lambda e: self.montrer("home"))

        droite = tk.Frame(h, bg=Theme.BLANC)
        droite.pack(side="right")
        self.p_timer = Pilule(droite, Theme.BLANC)
        self.p_timer.pack(side="left", padx=p(3))
        self.p_score = Pilule(droite, Theme.BLANC)
        self.p_score.pack(side="left", padx=p(3))
        self.p_vies = Pilule(droite, Theme.BLANC)
        self.p_vies.pack(side="left", padx=p(3))

        maison = tk.Canvas(droite, width=p(30), height=p(30), bg=Theme.BLANC,
                           highlightthickness=0, cursor="hand2")
        maison.pack(side="left", padx=(p(16), p(6)))
        maison.create_line(p(4), p(15), p(15), p(5), p(26), p(15), fill="#333333",
                           width=2)
        maison.create_line(p(7), p(14), p(7), p(25), p(23), p(25), p(23), p(14),
                           fill="#333333", width=2)
        maison.bind("<Button-1>", lambda e: self.montrer("home"))

        self.burger = tk.Canvas(droite, width=p(42), height=p(34), bg=Theme.BLANC,
                                highlightthickness=0, cursor="hand2")
        self.burger.pack(side="left")
        for i in range(3):
            self.burger.create_rectangle(p(2), p(7 + i * 9), p(30), p(10 + i * 9),
                                         fill="#333333", outline="")
        self.badge = self.burger.create_oval(p(24), 0, p(42), p(18),
                                             fill=Theme.ROUGE, outline="")
        self.badge_txt = self.burger.create_text(p(33), p(9), text="5",
                                                 fill=Theme.BLANC,
                                                 font=Theme.f("mini"))
        self.burger.bind("<Button-1>", lambda e: self.basculer_quetes())

    # =====================================================================
    #  CORPS ET TIROIR DES QUETES
    # =====================================================================
    def _corps(self):
        self.contenu = tk.Frame(self.cadre, bg=Theme.BLANC)
        self.contenu.pack(fill="both", expand=True)
        self.zone = tk.Frame(self.contenu, bg=Theme.BLANC, width=L.ZW,
                             height=L.ZH)
        self.zone.pack(fill="both", expand=True)
        self.zone.pack_propagate(False)
        self.zone.grid_rowconfigure(0, weight=1)
        self.zone.grid_columnconfigure(0, weight=1)
        self.voile = tk.Canvas(self.contenu, bg=Theme.BLANC, highlightthickness=0)
        self.voile.bind("<Button-1>", lambda e: self.fermer_quetes())

    def _panneau_quetes(self):
        p = L.p
        self.panneau = tk.Frame(self.contenu, bg=Theme.BLANC,
                                highlightbackground=Theme.BORD, highlightthickness=1)
        self.panneau_ouvert = False
        self.panneau_x = L.PANNEAU_W

        tete = tk.Frame(self.panneau, bg=Theme.SOMBRE)
        tete.pack(fill="x")
        tk.Label(tete, text="MES QUÊTES", bg=Theme.SOMBRE, fg=Theme.BLANC,
                 font=Theme.f("h2")).pack(side="left", padx=p(18), pady=p(14))
        fermer = tk.Label(tete, text="✕", bg=Theme.SOMBRE, fg=Theme.BLANC,
                          font=Theme.f("h2"), cursor="hand2")
        fermer.pack(side="right", padx=p(16))
        fermer.bind("<Button-1>", lambda e: self.fermer_quetes())

        corps = tk.Frame(self.panneau, bg=Theme.BLANC)
        corps.pack(fill="both", expand=True, padx=p(16), pady=p(12))
        self.lignes_taches = {}
        for k in MISSIONS:
            f = tk.Frame(corps, bg=Theme.BLANC)
            f.pack(fill="x")
            etat = tk.Label(f, text="", bg=Theme.BLANC, fg=Theme.ROUGE,
                            font=Theme.f("base"), width=3)
            etat.pack(side="left")
            lbl = tk.Label(f, text=LIBELLE_TACHE[k], bg=Theme.BLANC, fg=Theme.TXT,
                           font=Theme.f("petit"), wraplength=p(235),
                           justify="left", anchor="w")
            lbl.pack(side="left", fill="x", expand=True, pady=p(10))
            tk.Frame(corps, bg="#eeeeee", height=1).pack(fill="x")
            self.lignes_taches[k] = (etat, lbl)
        self.lbl_progres = tk.Label(corps, text="", bg=Theme.BLANC, fg=Theme.TXT2,
                                    font=Theme.f("petit"))
        self.lbl_progres.pack(pady=p(14))
        self.banniere = tk.Label(corps, text="", bg=Theme.VERT_FOND,
                                 fg=Theme.VERT_TXT, font=Theme.f("h3"),
                                 wraplength=p(240), padx=p(12), pady=p(12))
        tk.Label(corps, text="Rappel : les actions du jeu modifient\nvraiment "
                             "cette machine.", bg=Theme.BLANC, fg=Theme.TXT3,
                 font=Theme.f("petit"), justify="left").pack(side="bottom",
                                                             anchor="w", pady=p(8))

    def basculer_quetes(self):
        self.fermer_quetes() if self.panneau_ouvert else self.ouvrir_quetes()

    def ouvrir_quetes(self):
        if self.panneau_ouvert:
            return
        self.panneau_ouvert = True
        self.voile.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.voile.delete("all")
        self.voile.create_rectangle(0, 0, 4000, 4000, fill="#000000",
                                    stipple="gray25", outline="")
        self.panneau.place(relx=1.0, y=0, x=self.panneau_x, relheight=1,
                           width=L.PANNEAU_W, anchor="ne")
        self.panneau.lift()
        self._glisser_panneau(0)

    def fermer_quetes(self):
        if not self.panneau_ouvert:
            return
        self.panneau_ouvert = False
        self._glisser_panneau(L.PANNEAU_W)

    def _glisser_panneau(self, cible):
        depart = self.panneau_x

        def maj(t):
            self.panneau_x = depart + (cible - depart) * t
            try:
                self.panneau.place_configure(x=int(self.panneau_x))
            except tk.TclError:
                pass

        def fin():
            if cible >= L.PANNEAU_W:
                self.panneau.place_forget()
                self.voile.place_forget()

        self.moteur.animer(.26, maj, fin=fin, cle="panneau")

    # =====================================================================
    #  LES ECRANS
    # =====================================================================
    def _ecrans(self):
        self.ecrans = {}
        for nom, constructeur in (("home", self._ecran_home),
                                  ("firewall", self._ecran_firewall),
                                  ("carte", self._ecran_carte),
                                  ("composants", self._ecran_composants),
                                  ("distant", self._ecran_distant),
                                  ("ntfs", self._ecran_ntfs)):
            f = tk.Frame(self.zone, bg=Theme.BLANC)
            f.grid(row=0, column=0, sticky="nsew")
            self.ecrans[nom] = f
            constructeur(f)
        self.montrer("home")

    def montrer(self, nom):
        self.ecran_courant = nom
        self.ecrans[nom].tkraise()
        self.fermer_quetes()

    # ------------------------------------------------------------- accueil
    def _ecran_home(self, f):
        p = L.p
        centre = tk.Frame(f, bg=Theme.BLANC)
        centre.place(relx=.5, rely=.5, anchor="center")
        tk.Label(centre, text="Tableau de bord de l'administrateur",
                 bg=Theme.BLANC, fg=Theme.TXT,
                 font=Theme.f("titre")).pack(pady=(0, p(4)))
        tk.Label(centre, text="Cinq missions, cinq minutes. Le réseau est entre "
                              "tes mains.", bg=Theme.BLANC, fg=Theme.TXT2,
                 font=Theme.f("petit")).pack(pady=(0, p(20)))
        grille = tk.Frame(centre, bg=Theme.BLANC)
        grille.pack()
        tuiles = [("🧱", "FW", "Pare-feu", "firewall", "firewall"),
                  ("🌐", "DNS", "Carte réseau", "carte", "dns"),
                  ("🔌", "CBL", "Composants", "composants", "cables"),
                  ("🦠", "VIR", "Nettoyer un PC", "distant", "malware"),
                  ("🔐", "ACL", "Droits du dossier", "ntfs", "ntfs")]
        self.tuiles = {}
        for i, (emo, repli, label, cible, tache) in enumerate(tuiles):
            self.tuiles[tache] = self._tuile(grille, ico(emo, repli), label, cible)
            self.tuiles[tache].grid(row=i // 3, column=i % 3, padx=p(8), pady=p(8))
        BoutonWidget(centre, ico("📋 ") + "Voir mes quêtes", self.ouvrir_quetes,
                     Theme.BLANC, couleur=Theme.ROSE,
                     police="h3").pack(pady=(p(20), 0))

    def _tuile(self, parent, icone, label, cible):
        p = L.p
        c = tk.Canvas(parent, width=p(232), height=p(124), bg=Theme.BLANC,
                      highlightthickness=0, cursor="hand2")
        c.forme = rrect(c, 1, 1, p(231), p(123), L.RAYON, fill=Theme.ROSE_FOND,
                        outline=Theme.ROSE_BORD)
        c.create_text(p(116), p(46), text=icone, font=Theme.f("ico2"), fill=Theme.TXT)
        c.create_text(p(116), p(92), text=label, font=Theme.f("h3"), fill=Theme.TXT)
        c.coche = c.create_text(p(210), p(24), text="", font=Theme.f("h3"),
                                fill=Theme.VERT)
        c.bind("<Enter>", lambda e: c.itemconfigure(c.forme, fill=Theme.ROSE_PALE,
                                                    outline=Theme.ROSE))
        c.bind("<Leave>", lambda e: c.itemconfigure(c.forme, fill=Theme.ROSE_FOND,
                                                    outline=Theme.ROSE_BORD))
        c.bind("<Button-1>", lambda e: self.montrer(cible))
        return c

    # ------------------------------------------------- mission 1 : pare-feu
    def _ecran_firewall(self, f):
        self.plateau = PlateauFirewall(f, self.moteur,
                                       on_valider=self.appliquer_firewall,
                                       on_error=self.erreur)
        self.plateau.pack(fill="both", expand=True)

    def appliquer_firewall(self):
        """Le plateau est correct : on execute les vraies commandes."""
        def fini(res):
            if res.get("error"):
                self.plateau.echec_systeme(res["error"])
                return
            self.plateau.succes(res["regles"])
            self.taches["firewall"] = True
            self.maj_taches()

        self.en_fond(action_firewall_rules, fini)

    # --------------------------------------------- mission 2 : carte reseau
    def _ecran_carte(self, f):
        p = L.p
        centre = tk.Frame(f, bg=Theme.BLANC)
        centre.place(relx=.5, rely=.5, anchor="center")
        tk.Label(centre, text="Carte réseau", bg=Theme.BLANC, fg=Theme.TXT,
                 font=Theme.f("titre")).pack(pady=(0, p(14)))

        def champ(label, valeur, aide, actif=False):
            tk.Label(centre, text=label, bg=Theme.BLANC, fg=Theme.TXT,
                     font=Theme.f("base")).pack(anchor="w", pady=(p(10), p(4)))
            cadre = tk.Frame(centre, bg=Theme.BORD2)
            cadre.pack(fill="x")
            e = tk.Entry(cadre, font=Theme.f("base"), relief="flat", width=40,
                         bg=Theme.BLANC if actif else "#f2f2f4",
                         fg=Theme.TXT if actif else Theme.TXT3,
                         disabledbackground="#f2f2f4",
                         disabledforeground=Theme.TXT3)
            e.insert(0, valeur)
            e.pack(fill="x", padx=1, pady=1, ipady=p(6), ipadx=p(8))
            if not actif:
                e.configure(state="disabled")
            if aide:
                tk.Label(centre, text=aide, bg=Theme.BLANC, fg=Theme.TXT3,
                         font=Theme.f("petit"),
                         justify="left").pack(anchor="w", pady=(p(3), 0))
            return e

        champ("Adresse IP", "192.168.1.10",
              "On n'y touche pas (ça couperait le réseau).")
        champ("Masque du réseau", "255.255.255.0", "")
        aide = "Le DNS, c'est l'annuaire d'Internet. On le remet vers le bon serveur."
        if INDICE_DNS:
            aide += "\nex : " + DNS_ATTENDU
        self.dns_entry = champ("Serveur DNS", "", aide, actif=True)
        self.dns_btn = BoutonWidget(centre, "Appliquer", self.appliquer_dns,
                                    Theme.BLANC, couleur=Theme.BLEU,
                                    largeur=p(380))
        self.dns_btn.pack(pady=(p(16), p(6)))
        self.dns_status = tk.Label(centre, text="", bg=Theme.BLANC, fg=Theme.TXT2,
                                   font=Theme.f("petit"))
        self.dns_status.pack()

    def appliquer_dns(self):
        val = self.dns_entry.get().strip()
        self.dns_btn.configurer(actif=False)
        self.dns_status.configure(text="Envoi au serveur…", fg=Theme.TXT2)

        def fini(res):
            self.dns_btn.configurer(actif=True)
            if res.get("error"):
                self.dns_status.configure(text=res["error"], fg=Theme.ROUGE_D)
                self.erreur("Adresse DNS refusée")
            elif res.get("correct"):
                self.dns_status.configure(text="DNS réglé : " + res["dns"] + "  ✓",
                                          fg=Theme.VERT_TXT)
                self.taches["dns"] = True
                self.maj_taches()
            else:
                self.dns_status.configure(
                    text="DNS réglé : %s — mais ce n'est pas le bon." % res["dns"],
                    fg=Theme.ROUGE_D)
                self.taches["dns"] = False
                self.maj_taches()
                self.erreur("Mauvais DNS")

        self.en_fond(lambda: action_dns(val), fini)

    # ---------------------------------------------- mission 3 : composants
    def _ecran_composants(self, f):
        p = L.p
        tk.Label(f, text="Composants", bg=Theme.BLANC, fg=Theme.TXT,
                 font=Theme.f("titre")).pack(pady=(p(16), p(2)))
        tk.Label(f, text="Clique sur un appareil puis sur un autre pour brancher "
                         "un câble. Reclique pour l'enlever.", bg=Theme.BLANC,
                 fg=Theme.TXT2, font=Theme.f("petit")).pack()
        self.cv_cables = tk.Canvas(f, bg=Theme.ROSE_FOND, width=p(790),
                                   height=p(330), highlightthickness=1,
                                   highlightbackground=Theme.ROSE_BORD)
        self.cv_cables.pack(pady=p(12))
        self.cab_status = tk.Label(f, text="", bg=Theme.BLANC, fg=Theme.TXT2,
                                   font=Theme.f("petit"))
        self.cab_status.pack()
        BoutonWidget(f, "↺ Recommencer le câblage", self.reset_cables, Theme.BLANC,
                     couleur=Theme.GRIS_CLR, texte_couleur=Theme.TXT,
                     police="petit").pack(pady=p(8))
        self.dessiner_reseau()

    def dessiner_reseau(self):
        c, p = self.cv_cables, L.p
        c.delete("all")
        for a, b in self.cables:
            na = next(n for n in NODES if n["id"] == a)
            nb = next(n for n in NODES if n["id"] == b)
            couleur = Theme.VERT if tuple(sorted((a, b))) in CABLES_OK else Theme.ROUGE
            c.create_line(p(na["x"]), p(na["y"]), p(nb["x"]), p(nb["y"]),
                          fill=couleur, width=p(4), capstyle="round")
        for n in NODES:
            x, y, tag = p(n["x"]), p(n["y"]), n["id"]
            sel = self.selection_noeud == n["id"]
            if sel:
                rrect(c, x - p(34), y - p(34), x + p(34), y + p(34), p(13),
                      fill=Theme.ROSE_PALE, outline="", tags=tag)
            rrect(c, x - p(30), y - p(30), x + p(30), y + p(30), p(10),
                  fill=Theme.BLANC, outline=Theme.ROSE if sel else Theme.ROSE_BORD,
                  width=2, tags=tag)
            c.create_text(x, y, text=ico(*n["ico"]), font=Theme.f("ico"),
                          fill=Theme.TXT, tags=tag)
            c.create_text(x, y + p(44), text=n["nom"], font=Theme.f("mini"),
                          fill=Theme.TXT, tags=tag)
            c.tag_bind(tag, "<Button-1>", lambda e, i=n["id"]: self.clic_noeud(i))
            c.tag_bind(tag, "<Enter>", lambda e: c.configure(cursor="hand2"))
            c.tag_bind(tag, "<Leave>", lambda e: c.configure(cursor=""))

    def clic_noeud(self, nid):
        if self.selection_noeud is None:
            self.selection_noeud = nid
        elif self.selection_noeud == nid:
            self.selection_noeud = None
        else:
            k = tuple(sorted((self.selection_noeud, nid)))
            if k in self.cables:
                self.cables.discard(k)
            else:
                self.cables.add(k)
                if k not in CABLES_OK:
                    self.erreur("Mauvais câble")
            self.selection_noeud = None
        self.dessiner_reseau()
        gagne = self.cables == CABLES_OK
        if gagne:
            self.cab_status.configure(text="✓ Bien câblé !", fg=Theme.VERT_TXT)
        elif self.cables and not self.cables.issubset(CABLES_OK):
            self.cab_status.configure(text="Un câble est mal branché (en rouge).",
                                      fg=Theme.ROUGE_D)
        else:
            self.cab_status.configure(text="")
        self.taches["cables"] = gagne
        self.maj_taches()

    def reset_cables(self):
        self.cables, self.selection_noeud = set(), None
        self.dessiner_reseau()
        self.cab_status.configure(text="")
        self.taches["cables"] = False
        self.maj_taches()

    # ------------------------------------------------- mission 4 : le virus
    def _ecran_distant(self, f):
        p = L.p
        tk.Label(f, text="Nettoyer un ordinateur à distance", bg=Theme.BLANC,
                 fg=Theme.TXT, font=Theme.f("titre")).pack(pady=(p(16), p(4)))
        defi = tk.Frame(f, bg=Theme.ROUGE_FND, highlightbackground="#f0c9c9",
                        highlightthickness=1)
        defi.pack(pady=(0, p(12)))
        tk.Label(defi, text=ico("🎯 ") + "Ta mission", bg=Theme.ROUGE_FND,
                 fg=Theme.ROUGE_D, font=Theme.f("h2")).pack(padx=p(40),
                                                            pady=(p(10), p(2)))
        tk.Label(defi, text="L'ordinateur de la salle voisine a attrapé un virus. "
                            "Connecte-toi et supprime-le.", bg=Theme.ROUGE_FND,
                 fg=Theme.TXT2, font=Theme.f("petit")).pack(padx=p(40),
                                                            pady=(0, p(10)))

        self.zone_connexion = tk.Frame(f, bg=Theme.BLANC)
        self.zone_connexion.pack(pady=p(6))
        BoutonWidget(self.zone_connexion, ico("🔌 ") + "Me connecter à l'ordinateur",
                     self.se_connecter, Theme.BLANC, couleur=Theme.BLEU).pack()

        self.zone_bureau = tk.Frame(f, bg=Theme.SOMBRE2,
                                    highlightbackground=Theme.SOMBRE2,
                                    highlightthickness=3)
        barre = tk.Frame(self.zone_bureau, bg=Theme.SOMBRE2)
        barre.pack(fill="x")
        pastille = tk.Canvas(barre, width=p(16), height=p(16), bg=Theme.SOMBRE2,
                             highlightthickness=0)
        pastille.create_oval(p(3), p(3), p(13), p(13), fill=Theme.ROUGE, outline="")
        pastille.pack(side="left", padx=(p(10), p(4)), pady=p(5))
        tk.Label(barre, text="Ordinateur infecté — connexion à distance",
                 bg=Theme.SOMBRE2, fg=Theme.BLANC,
                 font=Theme.f("petit")).pack(side="left", pady=p(5))

        self.bureau = tk.Canvas(self.zone_bureau, width=p(560), height=p(190),
                                highlightthickness=0)
        self.bureau.pack()
        self._degrade(self.bureau, p(560), p(190), "#3a7bd5", "#4a90e2")
        fichiers = [("devoirs.docx", "📄", "DOC", False),
                    ("photo.png", "🖼️", "IMG", False),
                    ("jeu.exe", "🎮", "EXE", False),
                    ("virus.exe", "🦠", "VIR", True)]
        for i, (nom, emo, repli, virus) in enumerate(fichiers):
            x, tag = p(70 + i * 130), "f%d" % i
            if virus:
                self.tag_virus = tag
                self.halo_virus = rrect(self.bureau, x - p(32), p(28), x + p(32),
                                        p(92), p(8), fill="", outline="", tags=tag)
            self.bureau.create_text(x, p(58), text=ico(emo, repli),
                                    font=Theme.f("ico2"), fill=Theme.BLANC, tags=tag)
            self.bureau.create_text(x, p(104), text=nom, font=Theme.f("petit"),
                                    fill=Theme.BLANC, tags=tag)
            self.bureau.tag_bind(tag, "<Button-1>",
                                 lambda e, v=virus: self.clic_fichier(v))
            self.bureau.tag_bind(tag, "<Enter>",
                                 lambda e: self.bureau.configure(cursor="hand2"))
            self.bureau.tag_bind(tag, "<Leave>",
                                 lambda e: self.bureau.configure(cursor=""))

        outils = tk.Frame(self.zone_bureau, bg="#e9edf2")
        outils.pack(fill="x")
        self.btn_nettoyer = BoutonWidget(outils, ico("🧹 ") + "Supprimer le virus",
                                         self.nettoyer, "#e9edf2",
                                         couleur=Theme.ROUGE_D)
        self.btn_nettoyer.pack(pady=p(8))
        self.btn_nettoyer.configurer(actif=False)
        self.status_distant = tk.Label(outils, text="", bg="#e9edf2", fg=Theme.TXT2,
                                       font=Theme.f("petit"))
        self.status_distant.pack(pady=(0, p(6)))

    def _degrade(self, cv, w, h, c1, c2):
        """Faux degrade : une ligne par pixel (le CSS ferait un linear-gradient)."""
        r1, g1, b1 = self.winfo_rgb(c1)
        r2, g2, b2 = self.winfo_rgb(c2)
        for i in range(h):
            t = i / max(1, h - 1)
            cv.create_line(0, i, w, i, fill="#%02x%02x%02x" % (
                int((r1 + (r2 - r1) * t) / 256), int((g1 + (g2 - g1) * t) / 256),
                int((b1 + (b2 - b1) * t) / 256)))

    def se_connecter(self):
        self.zone_connexion.pack_forget()
        self.zone_bureau.pack(pady=L.p(4))

    def clic_fichier(self, virus):
        if self.taches["malware"]:
            return
        if not virus:
            self.erreur("Mauvais fichier")
            return
        self.virus_choisi = True
        self.bureau.itemconfigure(self.halo_virus, outline="#ffd400", width=3,
                                  fill="#6b86c8")
        self.bureau.tag_raise(self.tag_virus)
        self.btn_nettoyer.configurer(actif=True)

    def nettoyer(self):
        if not self.virus_choisi:
            return
        self.status_distant.configure(text="Suppression en cours…", fg=Theme.TXT2)
        self.btn_nettoyer.configurer(actif=False)

        def fini(res):
            if res.get("error"):
                self.status_distant.configure(text="Impossible de supprimer.",
                                              fg=Theme.ROUGE_D)
                self.btn_nettoyer.configurer(actif=True)
                return
            self.status_distant.configure(text="✓ Virus supprimé, PC propre !",
                                          fg=Theme.VERT_TXT)
            self.bureau.delete(self.tag_virus)
            self.taches["malware"] = True
            self.maj_taches()

        self.en_fond(action_delete_malware, fini)

    # ---------------------------------------------------- mission 5 : NTFS
    def _ecran_ntfs(self, f):
        p = L.p
        centre = tk.Frame(f, bg=Theme.BLANC)
        centre.place(relx=.5, rely=.5, anchor="center")
        tk.Label(centre, text=ico("📁 ") + "Dossier « Partage_ATRE »",
                 bg=Theme.BLANC, fg=Theme.TXT, font=Theme.f("titre")).pack()
        tk.Label(centre, text="Les droits NTFS décident qui peut LIRE et qui peut "
                              "ÉCRIRE dans un dossier.", bg=Theme.BLANC,
                 fg=Theme.TXT2, font=Theme.f("petit")).pack(pady=(p(6), p(10)))
        but = tk.Frame(centre, bg=Theme.AMBRE_FND, highlightbackground="#f0dca0",
                       highlightthickness=1)
        but.pack(fill="x")
        tk.Label(but, text="Objectif : les inconnus n'ont rien, l'employé peut lire, "
                           "l'administrateur peut lire ET écrire.",
                 bg=Theme.AMBRE_FND, fg="#7a5c00",
                 font=Theme.f("petit")).pack(padx=p(16), pady=p(9))

        tableau = tk.Frame(centre, bg=Theme.BLANC)
        tableau.pack(fill="x", pady=(p(12), 0))
        self.btns_droits = {}
        for g in GROUPES:
            ligne = tk.Frame(tableau, bg=Theme.BLANC)
            ligne.pack(fill="x")
            tk.Label(ligne, text=ico(*g["ico"]) + "  " + g["nom"], bg=Theme.BLANC,
                     fg=Theme.TXT, font=Theme.f("h3"), anchor="w",
                     width=22).pack(side="left", pady=p(7))
            self.btns_droits[g["id"]] = {}
            for niveau, libelle in reversed(NIVEAUX_DROITS):
                b = BoutonWidget(ligne, libelle,
                                 lambda gid=g["id"], n=niveau:
                                 self.choisir_droit(gid, n), Theme.BLANC,
                                 couleur=Theme.GRIS_CLR, texte_couleur=Theme.TXT,
                                 police="petit", padx=p(12), pady=p(8))
                b.pack(side="right", padx=p(3))
                self.btns_droits[g["id"]][niveau] = b
            tk.Frame(tableau, bg="#eeeeee", height=1).pack(fill="x")

        self.ntfs_btn = BoutonWidget(centre, "Valider (règles incomplètes)",
                                     self.valider_ntfs, Theme.BLANC,
                                     couleur=Theme.GRIS, largeur=p(320))
        self.ntfs_btn.pack(pady=p(16))
        self.ntfs_btn.configurer(actif=False)
        self.ntfs_status = tk.Label(centre, text="", bg=Theme.BLANC, fg=Theme.TXT2,
                                    font=Theme.f("petit"))
        self.ntfs_status.pack()

    def choisir_droit(self, gid, niveau):
        if self.taches["ntfs"]:
            return
        self.choix_droits[gid] = niveau
        for n, b in self.btns_droits[gid].items():
            actif = n == niveau
            b.configurer(couleur=Theme.BLEU if actif else Theme.GRIS_CLR,
                         texte_couleur=Theme.BLANC if actif else Theme.TXT,
                         actif=True)
        if niveau != DROITS_ATTENDUS[gid]:
            self.erreur("Mauvais droit")
        self.maj_bouton_ntfs()

    def droits_corrects(self):
        return all(self.choix_droits.get(g) == n
                   for g, n in DROITS_ATTENDUS.items())

    def maj_bouton_ntfs(self):
        if self.taches["ntfs"]:
            self.ntfs_btn.configurer(texte="✓ Droits appliqués", couleur=Theme.VERT,
                                     actif=False)
        elif self.droits_corrects():
            self.ntfs_btn.configurer(texte="Valider les droits", couleur=Theme.VERT,
                                     actif=True)
        else:
            self.ntfs_btn.configurer(texte="Valider (règles incomplètes)",
                                     couleur=Theme.GRIS, actif=False)

    def valider_ntfs(self):
        if not self.droits_corrects():
            return
        self.ntfs_status.configure(text="Application des droits…", fg=Theme.TXT2)
        regles = [(g["id"], self.choix_droits[g["id"]]) for g in GROUPES]

        def fini(res):
            if res.get("error"):
                self.ntfs_status.configure(text="Échec : " + res["error"][:80],
                                           fg=Theme.ROUGE_D)
                return
            self.ntfs_status.configure(text="✓ Droits appliqués avec succès !",
                                       fg=Theme.VERT_TXT)
            self.taches["ntfs"] = True
            self.maj_taches()
            self.maj_bouton_ntfs()

        self.en_fond(lambda: action_apply_ntfs(regles), fini)

    # =====================================================================
    #  MOTEUR DE PARTIE
    # =====================================================================
    def en_fond(self, fonction, rappel):
        """Commande longue dans un thread, retour dans l'interface."""
        def run():
            try:
                res = fonction()
            except Exception as e:
                res = {"error": str(e)}
            self.after(0, lambda: rappel(res))

        threading.Thread(target=run, daemon=True).start()

    def toast(self, msg, couleur=None):
        cv = self.toast_cv
        couleur = couleur or Theme.TXT
        cv.delete("all")
        w = Theme.f("h3").measure(msg) + L.p(44)
        cv.configure(width=w)
        rrect(cv, 0, L.p(2), w, L.p(34), L.p(16), fill=couleur, outline="")
        cv.create_text(w / 2, L.p(18), text=msg, fill=Theme.BLANC,
                       font=Theme.f("h3"))
        cv.place(relx=.5, y=L.p(70), anchor="n")
        cv.lift()
        if self.job_toast:
            self.after_cancel(self.job_toast)
        self.job_toast = self.after(1800, cv.place_forget)

    def niveau(self):
        return self.score // 500

    def ajouter_points(self, n, raison=""):
        avant = self.niveau()
        self.score += n
        self.maj_hud()
        self.toast("+%d pts%s" % (n, (" — " + raison) if raison else ""), Theme.VERT)
        if self.niveau() > avant:
            self.after(900, lambda: self.toast(
                "Niveau %d : ça accélère !" % self.niveau(), Theme.AMBRE))

    def erreur(self, raison="Erreur"):
        if not self.en_cours:
            return
        self.vies -= 1
        self.maj_hud()
        if self.vies <= 0:
            self.toast(raison + " — plus de vie !", Theme.ROUGE)
            self.fin_partie("perdu")
            return
        self.toast("%s  (−1 vie)" % raison, Theme.ROUGE)

    def maj_hud(self):
        m, s = divmod(max(0, self.temps), 60)
        alerte = self.en_cours and self.temps <= 30
        self.p_timer.set(ico("⏱ ") + "%d:%02d" % (m, s),
                         fill=Theme.ROUGE_FND if alerte else Theme.GRIS_CLR,
                         fg=Theme.ROUGE_D if alerte else Theme.TXT)
        self.p_score.set(ico("⭐ ", "★ ") + str(self.score), fill=Theme.GRIS_CLR,
                         fg=Theme.TXT)
        self.p_vies.set(ico("❤️", "♥") * max(0, self.vies)
                        + ico("🖤", "·") * max(0, VIES_MAX - self.vies),
                        fill=Theme.GRIS_CLR, fg=Theme.TXT)
        if alerte and self.job_pulse is None:
            self._pulse(True)

    def _pulse(self, visible):
        if not (self.en_cours and self.temps <= 30):
            self.job_pulse = None
            return
        if self.p_timer.label:
            self.p_timer.itemconfigure(self.p_timer.label,
                                       fill=Theme.ROUGE_D if visible else "#f0a0a0")
        self.job_pulse = self.after(500, lambda: self._pulse(not visible))

    def maj_taches(self):
        faites = 0
        for k in MISSIONS:
            ok = self.taches[k]
            etat, lbl = self.lignes_taches[k]
            etat.configure(text=ico("🟢", "●") if ok else ico("🔴", "○"),
                           fg=Theme.VERT if ok else Theme.ROUGE)
            lbl.configure(fg=Theme.VERT_TXT if ok else Theme.TXT)
            if hasattr(self, "tuiles") and k in self.tuiles:
                self.tuiles[k].itemconfigure(self.tuiles[k].coche,
                                             text="✓" if ok else "")
            if ok:
                faites += 1
        total = len(MISSIONS)
        self.lbl_progres.configure(text="%d / %d tâches terminées" % (faites, total))
        if faites == total:
            self.banniere.configure(text=ico("🎉 ") + "Réseau sécurisé, bravo !")
            self.banniere.pack(fill="x")
        else:
            self.banniere.pack_forget()
        reste = total - faites
        self.burger.itemconfigure(self.badge_txt, text="✓" if not reste else str(reste))
        self.burger.itemconfigure(self.badge,
                                  fill=Theme.VERT if not reste else Theme.ROUGE)
        self.verifier_gains()

    def verifier_gains(self):
        if not self.en_cours:
            self.taches_prev = dict(self.taches)
            return
        for k in MISSIONS:
            if self.taches[k] and not self.taches_prev[k]:
                self.ajouter_points(POINTS_MISSION, NOM_MISSION[k])
            self.taches_prev[k] = self.taches[k]
        if all(self.taches[k] for k in MISSIONS):
            self.fin_partie("win")

    # =====================================================================
    #  DEMARRAGE / FIN
    # =====================================================================
    def _carte_overlay(self):
        self.overlay = tk.Frame(self, bg="#1a0219")
        self.overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
        carte = tk.Frame(self.overlay, bg=Theme.BLANC)
        carte.place(relx=.5, rely=.5, anchor="center")
        interieur = tk.Frame(carte, bg=Theme.BLANC)
        interieur.pack(padx=L.p(46), pady=L.p(32))
        return interieur

    def ecran_demarrage(self):
        c = self._carte_overlay()
        if Theme.EMOJI:
            tk.Label(c, text="🛡️", bg=Theme.BLANC,
                     font=Theme.f("geant")).pack()
        tk.Label(c, text="THE LAST FIREWALL", bg=Theme.BLANC, fg=Theme.ROSE,
                 font=Theme.f("score")).pack(pady=(0, L.p(10)))
        tk.Label(c, text="Tu es l'administrateur système.\nUn pirate est déjà dans "
                         "le réseau.\n\n5 minutes et %d vies pour tout sécuriser."
                         % VIES_MAX, bg=Theme.BLANC, fg=Theme.TXT2,
                 font=Theme.f("base"), justify="center").pack()
        if not MODE_TEST and not est_admin():
            tk.Label(c, text="⚠ Lance l'application EN ADMINISTRATEUR,\nsinon les "
                             "vraies commandes échoueront.", bg=Theme.ROUGE_FND,
                     fg=Theme.ROUGE_D, font=Theme.f("petit"), justify="center",
                     padx=L.p(14), pady=L.p(9)).pack(pady=(L.p(12), 0))
        self.btn_start = BoutonWidget(c, "▶  COMMENCER", self.demarrer, Theme.BLANC,
                                      couleur=Theme.ROSE, police="h2",
                                      padx=L.p(28), pady=L.p(13))
        self.btn_start.pack(pady=(L.p(20), L.p(4)))
        tk.Label(c, text="Échap : retour à l'accueil   •   Ctrl+Z : annuler",
                 bg=Theme.BLANC, fg=Theme.TXT3, font=Theme.f("petit")).pack()

    def demarrer(self):
        self.btn_start.configurer(texte="Remise à zéro de la machine…", actif=False)

        def pret(_res):
            self.overlay.destroy()
            self.score, self.temps, self.vies = 0, DUREE, VIES_MAX
            self.en_cours = True
            for k in MISSIONS:
                self.taches[k] = self.taches_prev[k] = False
            self.choix_droits, self.virus_choisi = {}, False
            self.reset_cables()
            self.plateau.nouvelle_donne()
            self.dns_status.configure(text="")
            self.dns_entry.delete(0, "end")
            self.status_distant.configure(text="")
            for gid in self.btns_droits:
                for b in self.btns_droits[gid].values():
                    b.configurer(couleur=Theme.GRIS_CLR, texte_couleur=Theme.TXT)
            self.maj_bouton_ntfs()
            self.maj_taches()
            self.maj_hud()
            self.montrer("home")
            self.job_timer = self.after(1000, self.tic)
            self.planifier_piege()
            self.planifier_poll()

        self.en_fond(action_reset, pret)

    def tic(self):
        if not self.en_cours:
            return
        self.temps -= 1
        self.maj_hud()
        if self.temps <= 0:
            self.fin_partie("temps")
            return
        self.job_timer = self.after(1000, self.tic)

    def fin_partie(self, cause):
        if not self.en_cours:
            return
        self.en_cours = False
        for job in (self.job_timer, self.job_piege, self.job_poll, self.job_pulse):
            if job:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
        self.job_pulse = None
        self.fermer_piege()
        self.fermer_quetes()

        if cause == "win":
            emo, titre = "🏆", "Réseau sécurisé !"
            msg = ("Bravo, tu as réussi les 5 missions\navec %d:%02d au compteur."
                   % (self.temps // 60, self.temps % 60))
            self.score += self.temps
        elif cause == "perdu":
            emo, titre = "💀", "Partie terminée"
            msg = "Tu as perdu tes %d vies.\nLe réseau n'a pas été sécurisé." % VIES_MAX
        else:
            emo, titre = "⏱", "Temps écoulé !"
            msg = "La partie est terminée."

        c = self._carte_overlay()
        if Theme.EMOJI:
            tk.Label(c, text=emo, bg=Theme.BLANC, font=Theme.f("geant")).pack()
        tk.Label(c, text=titre, bg=Theme.BLANC, fg=Theme.ROSE,
                 font=Theme.f("score")).pack(pady=(0, L.p(8)))
        tk.Label(c, text=msg, bg=Theme.BLANC, fg=Theme.TXT2, font=Theme.f("base"),
                 justify="center").pack()
        tk.Label(c, text="%d pts" % self.score, bg=Theme.BLANC, fg=Theme.TXT,
                 font=Theme.f("geant")).pack(pady=L.p(8))
        self.btn_rejouer = BoutonWidget(c, "↺  REJOUER", self.rejouer, Theme.BLANC,
                                        couleur=Theme.ROSE, police="h2",
                                        padx=L.p(26), pady=L.p(12))
        self.btn_rejouer.pack(pady=(L.p(8), 0))
        self.maj_hud()

    def rejouer(self):
        self.btn_rejouer.configurer(texte="Remise à zéro…", actif=False)

        def pret(_res):
            self.overlay.destroy()
            self.ecran_demarrage()

        self.en_fond(action_reset, pret)

    # --- relecture periodique de l'etat REEL de la machine ---
    def planifier_poll(self):
        if self.en_cours:
            self.job_poll = self.after(6000, self.poll_status)

    def poll_status(self):
        if not self.en_cours:
            return

        def fini(res):
            if res and self.en_cours:
                for k in ("firewall", "dns", "malware", "ntfs"):
                    if res.get(k):
                        self.taches[k] = True
                self.maj_taches()
            self.planifier_poll()

        self.en_fond(lire_status, fini)

    # =====================================================================
    #  POP-UPS PIEGES
    # =====================================================================
    def planifier_piege(self):
        if self.en_cours:
            delai = max(8000, 30000 - self.niveau() * 5000)
            self.job_piege = self.after(delai, self.montrer_piege)

    def montrer_piege(self):
        if not self.en_cours:
            return
        self.fermer_piege()
        i = random.randrange(len(PIEGES))
        while len(PIEGES) > 1 and i == self.dernier_piege:
            i = random.randrange(len(PIEGES))
        self.dernier_piege = i
        titre, texte, appat, sur = PIEGES[i]

        pu = tk.Toplevel(self)
        pu.overrideredirect(True)          # sans barre Windows : look "arnaque"
        pu.attributes("-topmost", True)
        pu.configure(bg=Theme.ROUGE)
        x = self.winfo_rootx() + random.randint(60, max(80, self.winfo_width() - 380))
        y = self.winfo_rooty() + random.randint(90, max(120, self.winfo_height() - 340))
        pu.geometry("+%d+%d" % (x, y))
        self.popup = pu

        corps = tk.Frame(pu, bg=Theme.BLANC)
        corps.pack(padx=2, pady=2)
        tete = tk.Frame(corps, bg=Theme.ROUGE)
        tete.pack(fill="x")
        tk.Label(tete, text=titre, bg=Theme.ROUGE, fg=Theme.BLANC,
                 font=Theme.f("mini")).pack(side="left", padx=L.p(12), pady=L.p(6))
        croix = tk.Label(tete, text="✕", bg=Theme.ROUGE, fg=Theme.BLANC,
                         font=Theme.f("mini"), cursor="hand2")
        croix.pack(side="right", padx=L.p(10))
        croix.bind("<Button-1>", lambda e: self.repondre_piege(True))
        tk.Label(corps, text=texte, bg=Theme.BLANC, fg=Theme.TXT,
                 font=Theme.f("petit"), wraplength=L.p(250),
                 justify="left").pack(padx=L.p(14), pady=(L.p(12), L.p(8)))
        actions = tk.Frame(corps, bg=Theme.BLANC)
        actions.pack(padx=L.p(14), pady=(0, L.p(10)))
        BoutonWidget(actions, appat, lambda: self.repondre_piege(False),
                     Theme.BLANC, couleur=Theme.JAUNE,
                     texte_couleur=Theme.JAUNE_TXT, police="petit",
                     largeur=L.p(252), pady=L.p(8)).pack(pady=L.p(3))
        BoutonWidget(actions, sur, lambda: self.repondre_piege(True), Theme.BLANC,
                     couleur=Theme.GRIS_CLR, texte_couleur=Theme.TXT,
                     police="petit", largeur=L.p(252), pady=L.p(8)).pack(pady=L.p(3))
        jauge = tk.Canvas(corps, height=L.p(4), bg="#eeeeee", highlightthickness=0)
        jauge.pack(fill="x")
        pu.update_idletasks()
        duree = max(4.0, 10.0 - self.niveau() * 1.5)
        largeur = jauge.winfo_width() or L.p(286)
        rect = jauge.create_rectangle(0, 0, largeur, L.p(4), fill=Theme.ROUGE,
                                      outline="")

        def maj(t):
            jauge.coords(rect, 0, 0, largeur * (1 - t), L.p(4))

        self.moteur.animer(duree, maj, fin=self.fermer_piege, courbe=lineaire,
                           cle="piege")
        self.planifier_piege()

    def repondre_piege(self, sur):
        self.moteur.arreter("piege")
        self.fermer_piege()
        if sur:
            if self.en_cours:
                self.ajouter_points(POINTS_PIEGE, "piège évité")
        else:
            self.erreur("Piège !")

    def fermer_piege(self):
        if self.popup is not None:
            try:
                self.popup.destroy()
            except Exception:
                pass
            self.popup = None

    def _quitter(self):
        self.moteur.tout_arreter()
        for job in (self.job_timer, self.job_piege, self.job_poll, self.job_toast,
                    self.job_pulse):
            if job:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
        self.destroy()


# =============================================================================
if __name__ == "__main__":
    preparer_dossier()
    preparer_virus()
    print("=" * 62)
    print(" THE LAST FIREWALL — CEJEF Division Technique")
    print(" Mode test      :", MODE_TEST)
    print(" Administrateur :", est_admin())
    print(" Interface      :", INTERFACE)
    print(" DNS attendu    :", DNS_ATTENDU)
    print(" Fichier virus  :", MALWARE_PATH)
    print(" Dossier NTFS   :", DOSSIER_NTFS)
    print("=" * 62)
    App().mainloop()
