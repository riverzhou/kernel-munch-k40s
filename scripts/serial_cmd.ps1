param(
    [string]$Port = 'COM7',
    [int]$Baud = 115200,
    [string]$Command = '',
    [int]$Seconds = 3
)
$p = New-Object System.IO.Ports.SerialPort $Port, $Baud, 'None', 8, 'One'
$p.ReadTimeout = 200
$p.Open()
Start-Sleep -Milliseconds 200
$null = $p.ReadExisting()
$p.Write("`r`n")
Start-Sleep -Milliseconds 300
$null = $p.ReadExisting()
if ($Command) {
    $p.Write($Command + "`r`n")
}
$end = (Get-Date).AddSeconds($Seconds)
while ((Get-Date) -lt $end) {
    $s = $p.ReadExisting()
    if ($s) { [Console]::Out.Write($s) }
    Start-Sleep -Milliseconds 100
}
$p.Close()
