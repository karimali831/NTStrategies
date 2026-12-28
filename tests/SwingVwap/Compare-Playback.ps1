# Compare overlapping, completed sessions of two independent annual Playback101 runs.
# Speeds are supplied by the operator. The CSV has no speed field.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][Alias('BuiltInLog')][string]$MaxLog,
    [Parameter(Mandatory)][Alias('BlueprintLog')][string]$ControlLog,
    [switch]$BlueprintControl,
    [string]$Through = '2026-01-05'
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$null = [datetime]::ParseExact($Through, 'yyyy-MM-dd', [cultureinfo]::InvariantCulture)

function Read-ReplaySample([string]$Path, [bool]$Exported=$false) {
    $prefix = if ($Exported) { 'ELBP1' } else { 'V6E2' }
    if ([IO.Path]::GetFileName($Path) -notmatch ('^'+$prefix+'-(\d\d-\d\d)-')) { throw "Keep the original $prefix filename for $Path" }
    $expiry = $Matches[1]
    $rows = @(Import-Csv -LiteralPath $Path)
    if (!$rows.Count -or $rows[0].Event -ne 'Armed' -or $rows[0].Detail -notmatch ' mode=Playback101 .* study=([\w-]+) next=(\d{8}) ') {
        throw "Expected a named, armed annual run in $Path"
    }
    $id = $Matches[1]
    $next = [datetime]::ParseExact($Matches[2], 'yyyyMMdd', [cultureinfo]::InvariantCulture).ToString('yyyy-MM-dd')
    $settings = $rows[0].Detail -replace ' study=[\w-]+ ', ' '
    $identity = ''
    if ($BlueprintControl) {
        # Only the membership list order and the research pin differ by design.
        # Preserve every other header field, including version and initial equity.
        $builtin='|H|COpen|D|E|CMid| '
        $portable='|H|COpen|CMid|D|E| '
        if ($settings -cnotmatch ' seconds=10 EL-08C\.8[CEF] mode=Playback101 .* incompleteDays=0 autoPairs=True( |$)') {
            throw "Expected a complete EL-08C.8C, EL-08C.8E or EL-08C.8F annual replay with 10 second delay in $Path"
        }
        if ($Exported) {
            $pin=' blueprint=ELBP1 (BP-[A-Z0-9]{4,32} r[1-9]\d* [a-f0-9]{64}) sourceStudy=[1-9]\d* plan=Control research$'
            if (!$settings.StartsWith($portable) -or $settings -cnotmatch $pin) {
                throw 'Expected exported Control with all five models and an ELBP1 pin.'
            }
            $identity=$Matches[1]
            $settings=($settings -creplace $pin,'').Replace($portable,$builtin)
        } elseif (!$settings.StartsWith($builtin) -or $settings.Contains(' blueprint=')) {
            throw 'Expected built-in Control.'
        }
        $settings+=" net=$($rows[0].Net) best=$($rows[0].BestClose) room=$($rows[0].RemainingAtFlat)"
    }
    $days = [ordered]@{}
    $current = ''
    $checkpoint = ''
    $last = ''
    $open=0
    $unsettled=$false
    foreach ($row in ($rows | Select-Object -Skip 1)) {
        $date = $row.TimeET.Substring(0,10)
        if ($date -gt $Through) { break }
        if ($row.Event -eq 'Terminated') { continue }
        if ($row.Event -in 'Halt','Gap','Observe','Preview','Armed') { throw "$date $($row.Event) $($row.Detail) in $Path" }
        if ($row.Event -eq 'Session') {
            if ($current -or $date -ne $next -or $days.Contains($date)) { throw "Missing, incomplete or duplicate session near $date in $Path" }
            $current = $date
            $days[$date] = [Collections.Generic.List[string]]::new()
        }
        if ($current -ne $date) { throw "Unexpected event outside session on $date in $Path" }
        if ($BlueprintControl) {
            if ($row.Event -eq 'Intent') {
                if ($unsettled) { throw "Overlapping intent on $date" }
                $unsettled=$true
            }
            if ($row.Event -eq 'Fill') {
                if (!$unsettled -or $row.Detail -notmatch ' open=(\d+)$') { throw "Unexpected fill on $date" }
                $open=[int]$Matches[1]
            }
            if ($row.Event -eq 'Reconciled') {
                if ($open -ne 0 -or !$unsettled) { throw "Unexpected reconciliation on $date" }
                $unsettled=$false
            }
            if ($row.Event -eq 'Checkpoint' -and ($unsettled -or $open)) { throw "Unsettled order on $date" }
        }
        if ($row.Event -eq 'Checkpoint') {
            if ($checkpoint) { throw "Duplicate checkpoint on $date in $Path" }
            $checkpoint = $row.Detail
        }
        if ($row.Event -eq 'Close') {
            if (!$checkpoint -or $row.Detail -notmatch '^Gap=False Minutes=540 LateNQ=\d+ LateMNQ=\d+$') {
                throw "Unverified close on $date in $Path"
            }
            if ($checkpoint -match '^Next (\d{4}-\d\d-\d\d) MNQ ') { $next = $Matches[1] }
            elseif ($checkpoint -eq 'Complete') { $next = '' }
            else { throw "Invalid checkpoint on $date in $Path" }
            $last = $date
            $checkpoint = ''
            $current = ''
        }
        $days[$date].Add("$($row.TimeET) $($row.Event) $($row.Detail) $($row.Net) $($row.BestClose) $($row.RemainingAtFlat)")
    }
    if ($last -ne $Through -or $current) { throw "Need a complete flat checkpoint and close through $Through in $Path" }
    return @{Pin=$identity; Id=$id; Settings=$settings; Expiry=$expiry; Days=$days}
}
$fast = Read-ReplaySample $MaxLog
$slow = Read-ReplaySample $ControlLog ([bool]$BlueprintControl)
if ($fast.Id -eq $slow.Id) { throw 'Use a fresh, independent annual study ID for the control.' }
if ($fast.Settings -cne $slow.Settings -or $fast.Expiry -ne $slow.Expiry) { throw 'Different build, expiry, start or settings.' }
if (($fast.Days.Keys -join ',') -ne ($slow.Days.Keys -join ',')) { throw 'Session coverage differs.' }
$differences = 0
$fills = 0
foreach ($date in $fast.Days.Keys) {
    $a = $fast.Days[$date]
    $b = $slow.Days[$date]
    $fills += @($a | Where-Object { $_ -match '^[\d-]+ [\d:.]+ Fill ' }).Count
    for ($i=0; $i -lt [Math]::Max($a.Count,$b.Count); $i++) {
        $left = if ($i -lt $a.Count) { $a[$i] } else { '<missing>' }
        $right = if ($i -lt $b.Count) { $b[$i] } else { '<missing>' }
        if ($left -cne $right) {
            Write-Warning "First difference on $date at event $($i+1). First [$left] Second [$right]"
            $differences++
            break
        }
    }
}
if ($differences) { throw "Review $differences differing session(s). Event order or timestamps alone may differ." }
if (!$fills) { throw 'No executions to compare in this sample.' }
if ($BlueprintControl) { "Control parity for $($slow.Pin)" }
"Identical logged events across $($fast.Days.Count) complete session(s), $fills fills through $Through. This only tests the sampled playback."
