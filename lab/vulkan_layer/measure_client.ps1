# Read-only collection. Store only counters and selected HUD indicators.
param(
    [Parameter(Mandatory)][string]$Adb,
    [Parameter(Mandatory)][string]$Serial,
    [Parameter(Mandatory)][int]$GamePid,
    [Parameter(Mandatory)][int]$HostPid,
    [Parameter(Mandatory)][string]$OutputFile,
    [int]$Samples = 80
)
$ErrorActionPreference = 'Stop'
if (Test-Path -LiteralPath $OutputFile) { throw 'Refusing to overwrite capture' }
if ((Get-Process -Id $HostPid).ProcessName -ne 'MuMuNxDevice') { throw 'Wrong emulator process' }
$counters = @("\GPU Engine(pid_${HostPid}_*engtype_3D)\Utilization Percentage",
              "\GPU Process Memory(pid_${HostPid}_*)\Dedicated Usage",
              "\GPU Process Memory(pid_${HostPid}_*)\Shared Usage")
$previous = $null
$i = 0
Get-Counter -Counter $counters -SampleInterval 1 -MaxSamples $Samples | ForEach-Object {
    $now = $_.Timestamp.ToUniversalTime().Ticks / 1e7
    $gpu = $_.CounterSamples
    $proc = Get-Process -Id $HostPid
    $stat = & $Adb -s $Serial shell "pidof com.manjuu.promilia; cat /proc/uptime; cat /proc/$GamePid/stat; dumpsys activity activities | grep topResumedActivity"
    if ($stat[0] -ne "$GamePid" -or $stat[3] -notmatch 'com.manjuu.promilia/com.unity3d.player.UnityPlayerActivity') {
        throw 'Foreground or process changed'
    }
    $clock = [double]($stat[1].Split(' ')[0])
    $parts = $stat[2].Split(' ')
    $ticks = [long]$parts[13] + [long]$parts[14]
    $snap = & python -B "$PSScriptRoot/query.py" --adb $Adb --serial $Serial --pid $GamePid | ConvertFrom-Json
    if (!$snap.ready -or !$snap.main_thread -or $snap.pid -ne $GamePid -or !$snap.render) {
        throw 'Missing frame statistics'
    }
    $tmp = $snap.tmp_texts
    $hp = @($tmp | Where-Object { $_.path -match 'modulePlayerHp' -and $_.text -match '^\d+/\d+$' })
    $latency = @($tmp | Where-Object { $_.path -match 'NetworkInfo' -and $_.text -match '^\d+ms$' })
    $pss = $null
    if ($i % 4 -eq 0) {
        $mem = & $Adb -s $Serial shell "dumpsys meminfo $GamePid | grep 'TOTAL PSS:'"
        if ($mem -match 'TOTAL PSS:\s+(\d+)') { $pss = [math]::Round([int]$Matches[1]/1024,2) }
    }
    if ($previous) {
        $busy = @($gpu | Where-Object {$_.Path -like '*engtype_3d)*'} | ForEach-Object CookedValue)
        if (!$busy.Count) { throw 'Missing GPU counters' }
        $row = [ordered]@{
            sec = $clock
            dt = [math]::Round($clock - $previous.clock,3)
            game_cpu_cores = [math]::Round(($ticks-$previous.ticks)/100/($clock-$previous.clock),4)
            host_cpu_cores = [math]::Round(($proc.CPU-$previous.cpu)/($now-$previous.time),4)
            host_ws_mib = [math]::Round($proc.WorkingSet64/1MB,2)
            game_pss_mib = $pss
            gpu_3d_pct = [math]::Round(($busy | Measure-Object -Maximum).Maximum,4)
            dedicated_mib = [math]::Round(($gpu | Where-Object {$_.Path -like '*dedicated usage'} | Measure-Object CookedValue -Sum).Sum / 1MB,2)
            shared_mib = [math]::Round(($gpu | Where-Object {$_.Path -like '*shared usage'} | Measure-Object CookedValue -Sum).Sum / 1MB,2)
            gen = $snap.generation
            present = $snap.frame
            sample_ms = $snap.monotonic_ms
            tid = $snap.sampled_tid
            errors = $snap.error_count
            render = $snap.render
            tmp_truncated = $snap.tmp_texts_truncated
            city = @($tmp | Where-Object {$_.path -match 'pageMainCity'}).Count
            map = @($tmp | Where-Object {$_.path -match 'pageBigMap'}).Count
            tasks = @($tmp | Where-Object {$_.path -match 'module_left_task_hud'}).Count
            hp = $hp[0].text
            ping = $latency[0].text
        }
        ($row | ConvertTo-Json -Depth 4 -Compress) | Add-Content -LiteralPath $OutputFile -Encoding utf8
        if ($i % 8 -eq 1) { Write-Output "$i gen=$($row.gen) skipped=$($row.render.skipped) GPU=$($row.gpu_3d_pct) hp=$($row.hp)" }
    }
    $previous = @{ticks=$ticks;clock=$clock;cpu=$proc.CPU;time=$now}
    ++$i
}
