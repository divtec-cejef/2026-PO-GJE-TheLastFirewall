<#
==============================================================================
 REMETTRE LE SERVEUR DANS SON ÉTAT NORMAL  -  après le jeu
 CEJEF / Division Technique  -  portes ouvertes ATRE
==============================================================================
 À lancer sur le SERVEUR, EN ADMINISTRATEUR, quand on a fini de jouer :

     double-clic sur restaurer_reseau.bat

 Ce que fait le script :
   1. carte réseau   IP 192.168.100.51 / 255.255.255.0 (seulement si elle a changé)
   2. passerelle     192.168.100.1 (sans elle, plus d'Internet)
   3. DNS            192.168.100.1 puis 8.8.8.8
   4. pare-feu       rallume les 3 profils, retire les règles TLF- du jeu
   5. test           passerelle, nom de domaine, Internet

 Relançable autant de fois qu'on veut. Le jeu lui-même remet déjà le DNS
 quand on le quitte ; ce script remet TOUT, même après un plantage.
==============================================================================
#>

param(
    [string]  $Interface  = "Ethernet",
    [string]  $Ip         = "192.168.100.51",
    [int]     $Prefixe    = 24,                 # 255.255.255.0
    [string]  $Passerelle = "192.168.100.1",
    [string[]]$Dns        = @("192.168.100.1", "8.8.8.8"),
    [switch]  $GarderPareFeuEteint             # pour ne pas toucher au pare-feu
)

$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$Host.UI.RawUI.WindowTitle = "Remise à zéro du réseau - CEJEF"

function OK   ($t) { Write-Host ("  [OK]  " + $t) -ForegroundColor Green }
function INFO ($t) { Write-Host ("  [..]  " + $t) -ForegroundColor Gray }
function KO   ($t) { Write-Host ("  [KO]  " + $t) -ForegroundColor Red }
function Etape($t) { Write-Host ""; Write-Host ("  " + $t) -ForegroundColor Cyan
                     Write-Host ("  " + ("-" * 60)) -ForegroundColor DarkGray }

Write-Host ""
Write-Host "  REMISE À ZÉRO DU RÉSEAU DU SERVEUR" -ForegroundColor Cyan
Write-Host ("  " + ("=" * 60)) -ForegroundColor DarkGray

$admin = ([Security.Principal.WindowsPrincipal] `
          [Security.Principal.WindowsIdentity]::GetCurrent()
         ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) {
    KO "À lancer EN ADMINISTRATEUR (double-clic sur restaurer_reseau.bat)."
    Read-Host "  Entrée pour fermer"; exit 1
}

# =============================================================================
Etape "1/5  Adresse IP"
# =============================================================================
$carte = Get-NetAdapter -Name $Interface -ErrorAction SilentlyContinue
if (-not $carte) {
    $carte = Get-NetAdapter -Physical | Where-Object Status -eq "Up" |
             Sort-Object ifIndex | Select-Object -First 1
    if ($carte) { INFO ("carte « " + $Interface + " » introuvable, on prend « " + $carte.Name + " »")
                  $Interface = $carte.Name }
}
if (-not $carte) { KO "Aucune carte réseau branchée."; Read-Host "  Entrée pour fermer"; exit 1 }

$actuelle = Get-NetIPAddress -InterfaceAlias $Interface -AddressFamily IPv4 -ErrorAction SilentlyContinue
if ($actuelle | Where-Object { $_.IPAddress -eq $Ip -and $_.PrefixLength -eq $Prefixe }) {
    OK ("adresse déjà bonne : " + $Ip + "/" + $Prefixe + "  (on n'y touche pas)")
} else {
    INFO ("adresse actuelle : " + (($actuelle | ForEach-Object { $_.IPAddress + "/" + $_.PrefixLength }) -join ", "))
    Set-NetIPInterface -InterfaceAlias $Interface -Dhcp Disabled -ErrorAction SilentlyContinue
    $actuelle | Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue
    Get-NetRoute -InterfaceAlias $Interface -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue |
        Remove-NetRoute -Confirm:$false -ErrorAction SilentlyContinue
    try {
        New-NetIPAddress -InterfaceAlias $Interface -IPAddress $Ip -PrefixLength $Prefixe `
                         -DefaultGateway $Passerelle -ErrorAction Stop | Out-Null
        OK ("adresse remise : " + $Ip + "/" + $Prefixe)
    } catch { KO ("adresse : " + $_.Exception.Message) }
}

# =============================================================================
Etape "2/5  Passerelle"
# =============================================================================
$route = Get-NetRoute -InterfaceAlias $Interface -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue
if ($route | Where-Object NextHop -eq $Passerelle) {
    OK ("passerelle déjà bonne : " + $Passerelle)
} else {
    $route | Remove-NetRoute -Confirm:$false -ErrorAction SilentlyContinue
    try {
        New-NetRoute -InterfaceAlias $Interface -DestinationPrefix "0.0.0.0/0" `
                     -NextHop $Passerelle -ErrorAction Stop | Out-Null
        OK ("passerelle remise : " + $Passerelle)
    } catch { KO ("passerelle : " + $_.Exception.Message) }
}

# =============================================================================
Etape "3/5  DNS"
# =============================================================================
try {
    Set-DnsClientServerAddress -InterfaceAlias $Interface -ServerAddresses $Dns -ErrorAction Stop
    Clear-DnsClientCache -ErrorAction SilentlyContinue
    OK ("DNS préféré " + $Dns[0] + ", auxiliaire " + $Dns[1])
} catch { KO ("DNS : " + $_.Exception.Message) }

# =============================================================================
Etape "4/5  Pare-feu"
# =============================================================================
if ($GarderPareFeuEteint) {
    INFO "pare-feu laissé tel quel (option -GarderPareFeuEteint)"
} else {
    try {
        Set-NetFirewallProfile -Profile Domain, Public, Private -Enabled True -ErrorAction Stop
        OK "les 3 profils du pare-feu sont rallumés"
    } catch { KO ("pare-feu : " + $_.Exception.Message) }
    $regles = @(Get-NetFirewallRule -DisplayName "TLF-*" -ErrorAction SilentlyContinue)
    if ($regles.Count) {
        $regles | Remove-NetFirewallRule -ErrorAction SilentlyContinue
        OK ("" + $regles.Count + " règle(s) du jeu retirée(s)")
    } else { OK "aucune règle du jeu à retirer" }
    INFO "(le Bureau à distance et le partage restent autorisés)"
}

# =============================================================================
Etape "5/5  Test"
# =============================================================================
if (Test-Connection -ComputerName $Passerelle -Count 1 -Quiet -ErrorAction SilentlyContinue) {
    OK ("le routeur " + $Passerelle + " répond")
} else { KO ("le routeur " + $Passerelle + " ne répond pas (câble ? Wi-Fi ?)") }
try {
    $r = Resolve-DnsName "www.google.ch" -Type A -DnsOnly -ErrorAction Stop | Select-Object -First 1
    OK ("les noms de domaine marchent (www.google.ch -> " + $r.IPAddress + ")")
} catch { KO "les noms de domaine ne marchent pas (DNS)" }
if (Test-Connection -ComputerName "8.8.8.8" -Count 1 -Quiet -ErrorAction SilentlyContinue) {
    OK "Internet répond"
} else { KO "Internet ne répond pas" }

Write-Host ""
Write-Host ("  " + ("=" * 60)) -ForegroundColor DarkGray
Write-Host "  Réseau remis dans son état normal." -ForegroundColor Green
Write-Host ""
Read-Host "  Entrée pour fermer"
