$mysql = "C:\Program Files\MySQL\MySQL Server 8.3\bin\mysql.exe"
$log = "D:\Codes\xr_base_api\dw_api\oss_progress.log"
$total = [int](& $mysql -uroot -p1234 case_archiving -N -e "SELECT COUNT(id) FROM case_attachments;" 2>$null)

while ($true) {
    $done = [int](& $mysql -uroot -p1234 case_archiving -N -e "SELECT COUNT(*) FROM case_attachments WHERE oss_path IS NOT NULL;" 2>$null)
    $pct = if ($total -gt 0) { [math]::Round(100.0 * $done / $total, 1) } else { 0 }
    $pending = $total - $done
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $line = "$ts | OSS上传: $done / $total ($pct%) | 剩余: $pending"
    Add-Content -Path $log -Value $line
    Write-Output $line
    if ($done -ge $total) { break }
    Start-Sleep -Seconds 30
}
