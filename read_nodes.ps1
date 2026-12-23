$ProgressPreference='SilentlyContinue'
$ErrorActionPreference='Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Drawing,UIAutomationClient,UIAutomationTypes,System.Runtime.WindowsRuntime
Add-Type @'
using System;
using System.Runtime.InteropServices;
public class ReadFrame {
[DllImport("user32.dll")]public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr c);
[DllImport("user32.dll")]public static extern bool IsIconic(IntPtr h);
[DllImport("user32.dll")]public static extern bool GetWindowRect(IntPtr h,out System.Drawing.Rectangle r);
[DllImport("user32.dll")]public static extern bool PrintWindow(IntPtr h,IntPtr dc,uint f);

}
'@ -ReferencedAssemblies System.Drawing
$null=[ReadFrame]::SetThreadDpiAwarenessContext([intptr](-4))
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Globalization.Language,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.SoftwareBitmap,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
$asTask=([System.WindowsRuntimeSystemExtensions].GetMethods()|Where-Object {$_.Name -eq "AsTask" -and $_.IsGenericMethod -and $_.GetParameters().Length -eq 1 -and $_.GetGenericArguments().Length -eq 1})[0]
function Read-AsyncResult($op,$t){$task=$asTask.MakeGenericMethod($t).Invoke($null,@($op));$task.GetAwaiter().GetResult()}
$ru=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new('ru'))
$en=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new('en-US'))
$engine=$ru
function Read-Region([int]$left,[int]$top,[int]$width,[int]$height,[int]$scale){
 if($left -lt 0 -or $top -lt 0 -or $top+$height -gt $ht -or $left+$width -gt $w){return}
 $crop=[Drawing.Bitmap]::new(($width*$scale),($height*$scale))
 $cg=[Drawing.Graphics]::FromImage($crop)
 $cg.InterpolationMode=[Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
 $cg.DrawImage($bmp,[Drawing.Rectangle]::new(0,0,$crop.Width,$crop.Height),$left,$top,$width,$height,[Drawing.GraphicsUnit]::Pixel)
 $cg.Dispose()
 $ms=[IO.MemoryStream]::new()
 $crop.Save($ms,[Drawing.Imaging.ImageFormat]::Png);$crop.Dispose();$ms.Position=0
 $st=[IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($ms)
 $dec=Read-AsyncResult ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($st)) ([Windows.Graphics.Imaging.BitmapDecoder])
 $img=Read-AsyncResult ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
 $res=Read-AsyncResult ($engine.RecognizeAsync($img)) ([Windows.Media.Ocr.OcrResult])
 $img.Dispose();$st.Dispose();$ms.Dispose()
 foreach($line in $res.Lines){if($line.Text.Length -le 96 -and $line.Text -notmatch '://|@|\d{5}|[a-zA-Z0-9]{20}'){ $line.Text }}
}

function Get-Layout {
    if ([ReadFrame]::IsIconic($h)) { throw 'MINIMIZED' }
    $rect=New-Object Drawing.Rectangle
    if (![ReadFrame]::GetWindowRect($h,[ref]$rect) -or $rect -ne $r) { throw 'CHANGED' }
    $all=$win.FindAll([System.Windows.Automation.TreeScope]::Descendants,
                      [System.Windows.Automation.Condition]::TrueCondition)
    $items=@(foreach($item in $all) {
        if ($item.Current.ClassName -match '^ServerItem_QMLTYPE_\d+$') {
            # A subscription header is also a ServerItem but has a progress indicator.
            if ($item.FindFirst([System.Windows.Automation.TreeScope]::Children, $progressFilter)) { continue }
            $b=$item.Current.BoundingRectangle
            if ($b.Width -gt 100 -and $b.Height -gt 0) {
                [pscustomobject]@{x=$b.X-$r.X; y=$b.Y-$r.Y; w=$b.Width; height=$b.Height}
            }
        }
    })
    $group=$items | Group-Object height | Sort-Object Count -Descending | Select-Object -First 1
    if (!$group -or $group.Count -lt 1) { throw 'LAYOUT' }
    $rows=@($group.Group | Sort-Object y)
    $a=$rows[0]
    if ($a.height -lt 30 -or $a.height -gt 160 -or $a.x -lt 0 -or $a.x+$a.w -gt $w*0.85) { throw 'LAYOUT' }
    $bars=@(foreach($el in $all) {
        if ($el.Current.ControlType -ne [System.Windows.Automation.ControlType]::ScrollBar -or
            $el.Current.ClassName -notlike 'ScrollBar*') { continue }
        $b=$el.Current.BoundingRectangle
        if ($b.Height -gt 3*$a.height -and $b.Width -lt $a.height -and
            [math]::Abs($b.Right-$r.X-$a.x-$a.w) -lt $a.height) { $el }
    })
    if (!$bars.Count) {
        return [pscustomobject]@{row=$a; top=$a.y; bottom=$rows[-1].y+$a.height; range=$null}
    }
    if ($bars.Count -ne 1) { throw 'LAYOUT' }
    $b=$bars[0].Current.BoundingRectangle
    $pattern=$bars[0].GetCurrentPattern([System.Windows.Automation.RangeValuePattern]::Pattern)
    if ($pattern.Current.IsReadOnly -or $pattern.Current.Minimum -ne 0 -or $pattern.Current.Maximum -ne 100) { throw 'LAYOUT' }
    [pscustomobject]@{row=$a; top=$b.Top-$r.Y; bottom=$b.Bottom-$r.Y; range=$pattern}
}

function Move-List([double]$target) {
    # Only the verified, vertical UIA ScrollBar is writable. Never invoke a row.
    $range.SetValue($target)
    Start-Sleep -Milliseconds 250
    for ($i=0; $i -lt 6; $i++) {
        if ([math]::Abs($range.Current.Value-$target) -lt 0.1) { return }
        Start-Sleep -Milliseconds 100
    }
    throw 'SCROLL'
}

function Copy-Page($layout) {
    $bmp=[Drawing.Bitmap]::new($w,$ht,[Drawing.Imaging.PixelFormat]::Format32bppRgb)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $dc=$g.GetHdc()
    try { $ok=[ReadFrame]::PrintWindow($h,$dc,2) }
    finally { $g.ReleaseHdc($dc); $g.Dispose() }
    if (!$ok) { $bmp.Dispose(); throw 'CAPTURE' }
    [pscustomobject]@{image=$bmp; layout=$layout}
}

function Read-Page($frame) {
    $bmp=$frame.image
    $layout=$frame.layout
    $a=$layout.row
    $pitch=$a.height
    $x=[int]$a.x
    $first=$a.y
    if ($first -lt $layout.top) {
        $first+=[math]::Ceiling(($layout.top-$first)/$pitch)*$pitch
    }
    $scale=[math]::Max(2,[math]::Ceiling(112/$pitch))
    $engine=$ru
    if ($first -lt 0 -or $layout.bottom -gt $ht+1) { throw 'LAYOUT' }
    $rows=@(for ($y=$first; $y+$pitch -le $layout.bottom+1; $y+=$pitch) {
        $votes=0
        foreach ($off in 0.2,0.35,0.5,0.65,0.8) {
            $c=$bmp.GetPixel([int]($x+0.035*$pitch),[int]($y+$off*$pitch))
            if ($c.B-$c.R -gt 65 -and $c.B-$c.G -gt 65) { $votes++ }
        }
        $left=$x+0.8*$pitch
        $width=[math]::Min((350/60)*$pitch,$a.w-$pitch)
        $title=@(Read-Region $left $y $width ((34/60)*$pitch) $scale)
        if (!$title.Count) { $title=@(Read-Region $left $y (4.4*$pitch) (0.55*$pitch) 3) }
        if (!$title.Count) { $title=@(Read-Region $left $y (3.4*$pitch) (0.54*$pitch) 2) }
        $label=if ($title.Count -eq 1) { $title[0].Trim() } else { '' }
        if ($en -and $label -cmatch '\s[Зз]$') {
            $engine=$en
            $digits=Read-Region $left $y $width ((34/60)*$pitch) 3
            $engine=$ru
            if ("$digits" -match '\s3$') { $label=$label -replace '[Зз]$','3' }
        }
        $alt=''
        if ($label -match '\s\d+\+?$') {
            # A second scale lets us verify numbered entries against overlapping frames.
            $retry=@(Read-Region $left $y $width ((34/60)*$pitch) ($scale+1))
            if ($retry.Count -eq 1 -and $retry[0] -ne $label) { $alt=$retry[0].Trim() }
        }
        [pscustomobject]@{label=$label; alternate=$alt; marked=($votes -ge 4)}
    })
    $right=[int]($x+$a.w)
    $panel=@(Read-Region $right ($ht*0.15) ($w-$right) ($ht*0.79) ([math]::Max(1,[math]::Round(120/$pitch))))
    [pscustomobject]@{rows=$rows; first=$first; anchor=$a.y; pitch=$pitch
        connected=[bool]($panel -match '^ПОДКЛЮЧ[ЕЁ]Н$')
        panel=$panel}
}

function Read-Client {
    $timer=[Diagnostics.Stopwatch]::StartNew()
    $progressFilter=[System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::ProgressBar)
    if (!$ru) { throw 'OCR' }
    $p=@(Get-Process -Name Happ -ErrorAction SilentlyContinue | Where-Object {$_.MainWindowTitle -like 'Happ *'})
    if ($p.Count -ne 1) { throw 'MISSING' }
    $h=$p[0].MainWindowHandle
    $win=[System.Windows.Automation.AutomationElement]::FromHandle($h)
    if ($win.Current.ProcessId -ne $p[0].Id) { throw 'MISSING' }
    $r=New-Object Drawing.Rectangle
    if (![ReadFrame]::GetWindowRect($h,[ref]$r)) { throw 'MISSING' }
    $w=$r.Width-$r.X
    $ht=$r.Height-$r.Y
    if ($w*$ht -gt 12000000) { throw 'LAYOUT' }
    $initial=Get-Layout
    $range=$initial.range
    $old=if ($range) { [math]::Max(0.0,[math]::Min(100.0,$range.Current.Value)) } else { 0 }
    $frames=[Collections.ArrayList]::new()
    try {
        try {
            if ($old -gt 0.1) { Move-List 0 }
            $start=Get-Layout
            [void]$frames.Add((Copy-Page $start))
            if ($range) {
                Move-List 100
                $end=Get-Layout
                $stride=$start.bottom-$start.top-5*$start.row.height
                $count=1
                if ($stride -gt 0) {
                    $count=[math]::Max(1.0,[math]::Ceiling(($start.row.y-$end.row.y)/$stride))
                }
                # Bound the amount of image data. Gaps are reported by the reader.
                $count=[math]::Min($count,[math]::Max(1.0,[math]::Min(10.0,[math]::Floor(36000000/($w*$ht))-1)))
                for ($i=1; $i -le $count; $i++) {
                    if ($timer.Elapsed.TotalSeconds -gt 20) { throw 'TIMEOUT' }
                    if ($count -gt 1) { Move-List (100*$i/$count) }
                    $next=Get-Layout
                    if ($start.row.height -ne $next.row.height -or $start.row.x -ne $next.row.x -or !$next.range) { throw 'CHANGED' }
                    [void]$frames.Add((Copy-Page $next))
                }
            }
        } finally {
            try {
                if ($range) {
                    Move-List $old
                    if ([math]::Abs($range.Current.Value-$old) -gt 0.1) { throw 'RESTORE' }
                }
            } catch { throw 'RESTORE' }
        }
        $pages=@(foreach($frame in $frames) { Read-Page $frame })
        $names=@($pages | ForEach-Object { $_.rows.label } | Where-Object { $_ })
        foreach ($page in $pages) {
            $page.panel=@($page.panel | Where-Object { $_ -in $names })
        }
        [pscustomobject]@{pages=$pages}
    } finally { foreach($frame in $frames) { $frame.image.Dispose() } }
}

try { Read-Client | ConvertTo-Json -Depth 6 -Compress }
catch {
    $code=$_.Exception.Message
    if ($code -notin 'MISSING','MINIMIZED','LAYOUT','CHANGED','SCROLL','RESTORE','OCR','CAPTURE','TIMEOUT') { $code='FAILED' }
    [pscustomobject]@{error=$code} | ConvertTo-Json -Compress
}
