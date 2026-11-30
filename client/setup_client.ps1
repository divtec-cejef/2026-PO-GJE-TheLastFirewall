<#
==============================================================================
 INSTALLATION DU POSTE CLIENT  -  tout préparer en une fois
 CEJEF / Division Technique  -  portes ouvertes ATRE
==============================================================================
 À lancer UNE FOIS sur le poste client (le PC de « l'employé »),
 EN ADMINISTRATEUR :

     double-clic sur installer_client.bat
     (ou : powershell -ExecutionPolicy Bypass -File setup_client.ps1)

 Ce que fait le script, dans l'ordre :
   1. carte réseau     IP fixe 192.168.100.52/24
   2. liaison          ping vers le serveur
   3. identifiants     mémorise employe_atre pour le serveur, plus rien à taper
   4. raccourci        « Règlement ATRE » sur le Bureau, qui ouvre le dossier
   5. test             ouvre le partage une première fois

 Relançable sans risque.
==============================================================================
#>

param(
    [string]$IpServeur  = "192.168.100.51",
    [string]$IpClient   = "192.168.100.52",
    [string]$Passerelle = "192.168.100.1",  # le routeur de la salle
    [string[]]$Dns      = @("192.168.100.1", "8.8.8.8"),
    [int]   $Prefixe    = 24,
    [string]$NomPartage = "Reglement_Entreprise_ATRE",
    [string]$Utilisateur = "employe_atre",
    [string]$MotDePasse = "Atre2026!"       # le même que dans setup_serveur.ps1
)

$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$Host.UI.RawUI.WindowTitle = "Installation du poste client - CEJEF"

function OK   ($t) { Write-Host ("  [OK]  " + $t) -ForegroundColor Green }
function INFO ($t) { Write-Host ("  [..]  " + $t) -ForegroundColor Gray }
function WARN ($t) { Write-Host ("  [!!]  " + $t) -ForegroundColor Yellow }
function KO   ($t) { Write-Host ("  [KO]  " + $t) -ForegroundColor Red }
function Etape($t) { Write-Host ""; Write-Host ("  " + $t) -ForegroundColor Cyan
                     Write-Host ("  " + ("-" * 60)) -ForegroundColor DarkGray }

$partage = "\\" + $IpServeur + "\" + $NomPartage

Write-Host ""
Write-Host "  INSTALLATION DU POSTE CLIENT  -  The Last Firewall" -ForegroundColor Cyan
Write-Host "  CEJEF / Division Technique" -ForegroundColor DarkGray
Write-Host ("  " + ("=" * 60)) -ForegroundColor DarkGray

$admin = ([Security.Principal.WindowsPrincipal] `
          [Security.Principal.WindowsIdentity]::GetCurrent()
         ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) {
    KO "Ce script doit être lancé EN ADMINISTRATEUR (double-clic sur installer_client.bat)."
    Read-Host "  Entrée pour fermer"
    exit 1
}

# =============================================================================
Etape "1/5  Carte réseau"
# =============================================================================
$carte = Get-NetAdapter -Physical | Where-Object Status -eq "Up" |
         Sort-Object ifIndex | Select-Object -First 1
if (-not $carte) {
    KO "Aucune carte réseau branchée. Brancher le câble vers le switch puis relancer."
} else {
    $alias = $carte.Name
    INFO ("carte utilisée : « " + $alias + " »")
    $deja = Get-NetIPAddress -InterfaceAlias $alias -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object { $_.IPAddress -eq $IpClient }
    if ($deja) {
        OK ("adresse déjà en place : " + $IpClient + "/" + $Prefixe)
    } else {
        Set-NetIPInterface -InterfaceAlias $alias -Dhcp Disabled -ErrorAction SilentlyContinue
        Get-NetIPAddress -InterfaceAlias $alias -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue
        Get-NetRoute -InterfaceAlias $alias -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object DestinationPrefix -eq "0.0.0.0/0" |
            Remove-NetRoute -Confirm:$false -ErrorAction SilentlyContinue
        try {
            New-NetIPAddress -InterfaceAlias $alias -IPAddress $IpClient `
                             -PrefixLength $Prefixe -DefaultGateway $Passerelle `
                             -ErrorAction Stop | Out-Null
            OK ("adresse fixée : " + $IpClient + "/" + $Prefixe + ", passerelle " + $Passerelle)
        } catch {
            KO ("impossible de fixer l'adresse : " + $_.Exception.Message)
        }
    }
    # la passerelle (sans elle : plus d'Internet). Ajoutee si elle manque.
    $route = Get-NetRoute -InterfaceAlias $alias -DestinationPrefix "0.0.0.0/0" `
                          -ErrorAction SilentlyContinue
    if (-not ($route | Where-Object NextHop -eq $Passerelle)) {
        $route | Remove-NetRoute -Confirm:$false -ErrorAction SilentlyContinue
        try {
            New-NetRoute -InterfaceAlias $alias -DestinationPrefix "0.0.0.0/0" `
                         -NextHop $Passerelle -ErrorAction Stop | Out-Null
            OK ("passerelle remise : " + $Passerelle)
        } catch { KO ("passerelle : " + $_.Exception.Message) }
    } else {
        OK ("passerelle en place : " + $Passerelle)
    }
    try {
        Set-DnsClientServerAddress -InterfaceAlias $alias -ServerAddresses $Dns -ErrorAction Stop
        OK ("DNS : " + ($Dns -join ", "))
    } catch { KO ("DNS : " + $_.Exception.Message) }
    Set-NetConnectionProfile -InterfaceAlias $alias -NetworkCategory Private -ErrorAction SilentlyContinue
}

# =============================================================================
Etape "2/5  Liaison avec le serveur"
# =============================================================================
Start-Sleep -Seconds 2
if (Test-Connection -ComputerName $IpServeur -Count 2 -Quiet -ErrorAction SilentlyContinue) {
    OK ("le serveur " + $IpServeur + " répond au ping")
} else {
    WARN ("le serveur " + $IpServeur + " ne répond pas au ping")
    WARN "normal si son pare-feu est allumé (il bloque le ping) ; on teste le partage quand même"
}

# =============================================================================
Etape "3/5  Identifiants mémorisés"
# =============================================================================
# cmdkey garde l'identifiant dans le Gestionnaire d'identification de Windows :
# l'Explorateur ne redemandera plus le mot de passe devant les visiteurs.
cmdkey /delete:$IpServeur 2>$null | Out-Null
$r = cmdkey /add:$IpServeur /user:($IpServeur + "\" + $Utilisateur) /pass:$MotDePasse 2>&1
if ($LASTEXITCODE -eq 0) {
    OK ("identifiant " + $Utilisateur + " mémorisé pour " + $IpServeur)
} else {
    KO ("cmdkey : " + $r)
}

# =============================================================================
Etape "4/5  Raccourci sur le Bureau"
# =============================================================================
try {
    $bureau = [Environment]::GetFolderPath("Desktop")
    $ancien = Join-Path $bureau "Partage ATRE.lnk"
    if (Test-Path $ancien) { Remove-Item $ancien -Force -ErrorAction SilentlyContinue }
    $lnk    = Join-Path $bureau "Règlement ATRE.lnk"
    $shell  = New-Object -ComObject WScript.Shell
    $s      = $shell.CreateShortcut($lnk)
    $s.TargetPath   = $partage
    $s.IconLocation = "%SystemRoot%\system32\imageres.dll,137"
    $s.Description  = "Le dossier partagé du serveur"
    $s.Save()
    OK "raccourci « Règlement ATRE » créé sur le Bureau"
} catch {
    WARN ("raccourci non créé : " + $_.Exception.Message)
}

# =============================================================================
Etape "5/5  Ouverture du partage"
# =============================================================================
INFO ("test de " + $partage)
$ok = $false
try {
    $ok = Test-Path -LiteralPath $partage -ErrorAction Stop
} catch { $ok = $false }
if ($ok) {
    OK "le partage s'ouvre : le poste apparaît maintenant sur le tableau de bord du serveur"
    Start-Process explorer.exe $partage
} else {
    KO "le partage ne s'ouvre pas"
    WARN "vérifier : le serveur est allumé ? setup_serveur.ps1 a été lancé ? même mot de passe des deux côtés ?"
    WARN ("à la main : Explorateur -> " + $partage)
}

Write-Host ""
Write-Host ("  " + ("=" * 60)) -ForegroundColor DarkGray
Write-Host "  Poste client prêt." -ForegroundColor Green
Write-Host "  Pendant la visite : double-clic sur « Règlement ATRE » sur le Bureau," -ForegroundColor Gray
Write-Host "  et le poste s'affiche dans « Qui est connecté au serveur »." -ForegroundColor Gray
Write-Host ""
Read-Host "  Entrée pour fermer"
