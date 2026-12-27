# Create desktop shortcut for zhidao auto-play (ASCII-only to avoid PS5.1 encoding issues)
# 默认取脚本所在目录，克隆到任意路径都能用；也可传入：.\make_shortcut.ps1 -Project E:\zhidao-auto
param([string]$Project = (Split-Path -Parent $MyInvocation.MyCommand.Path))

$ErrorActionPreference = 'Stop'

$project = $Project
$desktop = [Environment]::GetFolderPath('Desktop')
$lnk = Join-Path $desktop ([char]0x77E5 + [char]0x5230 + [char]0x81EA + [char]0x52A8 + [char]0x5237 + [char]0x8BFE + '.lnk')
$target = Join-Path $project 'start.bat'
$icon = Join-Path $project 'zhidao.ico'

foreach ($p in @($project, $target, $icon)) {
    if (-not (Test-Path $p)) { throw "missing: $p" }
}

$wsh = New-Object -ComObject WScript.Shell
$sc = $wsh.CreateShortcut($lnk)
$sc.TargetPath = $target
$sc.Arguments = ''
$sc.WorkingDirectory = $project
$sc.IconLocation = "$icon,0"
$sc.Description = 'Zhidao auto-play: answer video popups and keep playing'
$sc.WindowStyle = 1
$sc.Save()

Write-Output "DESKTOP=$desktop"
Write-Output "LNK=$lnk"
Write-Output "TARGET=$target"
Write-Output "ICON=$icon"
Write-Output "EXISTS=$(Test-Path $lnk)"
Write-Output "SIZE=$((Get-Item $lnk).Length)"
