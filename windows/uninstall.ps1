#Requires -Version 5.1
$Root = Split-Path -Parent $PSScriptRoot
foreach ($dir in @([Environment]::GetFolderPath("Desktop"), "$env:APPDATA\Microsoft\Windows\Start Menu\Programs")) {
    Remove-Item (Join-Path $dir "مترجم.lnk") -ErrorAction SilentlyContinue
}
Add-Type -AssemblyName PresentationFramework
$r = [System.Windows.MessageBox]::Show("تم حذف الاختصارات.`n`nتبي تحذف كل ملفات التطبيق والنماذج والنتائج المحفوظة؟ (ما ينتراجع عنه)", "مترجم", "YesNo", "Warning")
if ($r -eq "Yes") {
    Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$Root*" } | Stop-Process -Force
    Start-Process cmd -ArgumentList "/c timeout 2 >nul & rmdir /s /q `"$Root`"" -WindowStyle Hidden
}
