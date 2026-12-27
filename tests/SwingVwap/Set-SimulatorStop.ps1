# Local file signal only. No NinjaTrader API calls. The strategy must be running
# EL-08C to see it. A file signal never proves that the simulator is flat.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Playback101','Sim101')][string]$Account,
    [Parameter(Mandatory)][ValidateSet('Status','Stop','Reset')][string]$Action,
    [string]$UserDataDir = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'NinjaTrader 8'),
    [switch]$VerifiedFlatNoWorkingOrders
)
$ErrorActionPreference = 'Stop'
$root = Join-Path $UserDataDir 'NinjexData/EdgeLab/V6E/Safety'
if (!(Test-Path -LiteralPath $root -PathType Container)) { throw "Check the safety directory printed by the strategy. Missing $root" }
$name = if ($Account -eq 'Sim101') { 'Sim101' } else { 'Playback101' }
$prefix = Join-Path $root $name
if ($Action -eq 'Stop') {
    [IO.File]::WriteAllText("$prefix.stop", [datetime]::UtcNow.ToString('o'))
    Write-Warning 'Stop requested. Verify the strategy halted, all orders cancelled and simulator flat in NinjaTrader. Intervene manually if necessary.'
}
if ($Action -eq 'Reset') {
    if (!$VerifiedFlatNoWorkingOrders) { throw 'Disable all instances, verify the simulator is flat with no working orders and reconcile the logs first.' }
    $lease = [IO.File]::Open("$prefix.lock",[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
    try {
        $archive = [datetime]::UtcNow.ToString('yyyyMMdd-HHmmss-fffffff')
        foreach ($suffix in 'pending','stop') {
            $file = "$prefix.$suffix"
            if (Test-Path -LiteralPath $file -PathType Leaf) {
                [IO.File]::Move($file,"$file.$archive.reviewed")
            }
        }
    } finally { $lease.Dispose() }
    Write-Output 'Review recorded. No strategy was started. Recheck the simulator before enabling.'
}
[pscustomobject]@{
    Account=$name
    StopRequested=(Test-Path -LiteralPath "$prefix.stop")
    UnresolvedEntry=(Test-Path -LiteralPath "$prefix.pending")
    Directory=$root
}
