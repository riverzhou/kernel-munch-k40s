param(
    [string]$Port = "COM5",
    [Parameter(Mandatory = $true)][string]$Send,
    [int]$WaitMs = 1800,
    [string]$OutFile = ""
)
$ErrorActionPreference = "Stop"
$sp = New-Object System.IO.Ports.SerialPort
$sp.PortName = $Port
$sp.BaudRate = 115200
$sp.Parity = "None"
$sp.DataBits = 8
$sp.StopBits = "One"
$sp.Handshake = "None"
$sp.ReadTimeout = 200
$sp.WriteTimeout = 2000
$sp.DtrEnable = $true
$sp.RtsEnable = $true
try {
    $sp.Open()
    Start-Sleep -Milliseconds 250
    $before = $sp.ReadExisting()
    $sp.Write($Send.Replace("`r`n", "`n").Replace("`n", "`r`n") + "`r`n")
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.Append($before)
    $deadline = (Get-Date).AddMilliseconds($WaitMs)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 100
        $chunk = $sp.ReadExisting()
        if ($chunk.Length -gt 0) { [void]$sb.Append($chunk) }
    }
    $result = $sb.ToString()
    if ($OutFile -ne "") {
        [System.IO.File]::WriteAllText($OutFile, $result, (New-Object System.Text.UTF8Encoding($false)))
    } else {
        [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
        [Console]::Write($result)
    }
} finally {
    if ($sp.IsOpen) { $sp.Close() }
    $sp.Dispose()
}
