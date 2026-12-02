# Windows標準OCR(日本語)で画像を一括読み取り、1画像=1JSON（行テキスト＋座標）を書き出す
# usage: powershell -File ocr_batch.ps1 -ListFile <画像パス一覧.txt> -OutDir <出力dir>
param([string]$ListFile, [string]$OutDir)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, [Type]$t) { $m = $asTask.MakeGenericMethod($t); $task = $m.Invoke($null, @($op)); $task.Wait() | Out-Null; $task.Result }
$lang = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | Where-Object { $_.LanguageTag -eq 'ja' } | Select-Object -First 1
$eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
$paths = Get-Content -Encoding UTF8 $ListFile | Where-Object { $_.Trim() -ne '' }
$i = 0
foreach ($p in $paths) {
  $i++
  $p = [IO.Path]::GetFullPath($p.Trim())
  $name = [IO.Path]::GetFileNameWithoutExtension($p)
  $out = Join-Path $OutDir ($name + '.json')
  if (Test-Path $out) { continue }
  try {
    $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($p)) ([Windows.Storage.StorageFile])
    $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bmp = Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $res = Await ($eng.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
    $lines = foreach ($l in $res.Lines) {
      $ws = @($l.Words)
      $x1 = ($ws | ForEach-Object { $_.BoundingRect.X } | Measure-Object -Minimum).Minimum
      $y1 = ($ws | ForEach-Object { $_.BoundingRect.Y } | Measure-Object -Minimum).Minimum
      $x2 = ($ws | ForEach-Object { $_.BoundingRect.X + $_.BoundingRect.Width } | Measure-Object -Maximum).Maximum
      $y2 = ($ws | ForEach-Object { $_.BoundingRect.Y + $_.BoundingRect.Height } | Measure-Object -Maximum).Maximum
      [pscustomobject]@{ t = (($ws | ForEach-Object { $_.Text }) -join ' '); x = [int]$x1; y = [int]$y1; w = [int]($x2 - $x1); h = [int]($y2 - $y1) }
    }
    $obj = [pscustomobject]@{ file = $name; w = $bmp.PixelWidth; h = $bmp.PixelHeight; angle = $res.TextAngle; lines = @($lines) }
    [IO.File]::WriteAllText($out, ($obj | ConvertTo-Json -Depth 5 -Compress), (New-Object Text.UTF8Encoding $false))
    $stream.Dispose()
  } catch { Write-Output "ERR $name $_" }
  if ($i % 20 -eq 0) { Write-Output "$i / $($paths.Count)" }
}
Write-Output "DONE $($paths.Count)"
