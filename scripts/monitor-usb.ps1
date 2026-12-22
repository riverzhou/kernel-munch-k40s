param([int]$Seconds = 15)
$deadline = (Get-Date).AddSeconds($Seconds)
$last = ''
while ((Get-Date) -lt $deadline) {
    try {
        $items = Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue |
            Where-Object { $_.InstanceId -match 'VID_1D6B|VID_18D1|VID_0525|VID_2717' } |
            Sort-Object InstanceId |
            ForEach-Object { $_.InstanceId + '|' + $_.Status + '|' + $_.FriendlyName + '|' + $_.Problem }
        $signature = $items -join ' ;; '
        if ($signature -ne $last) {
            $last = $signature
            '{0:HH:mm:ss.fff} {1}' -f (Get-Date), $signature
        }
    } catch {}
    Start-Sleep -Milliseconds 150
}
