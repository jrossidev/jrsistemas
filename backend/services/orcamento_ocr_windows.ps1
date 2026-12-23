param([Parameter(Mandatory = $true)][string]$Imagem)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType = WindowsRuntime]
$metodo = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
function Esperar-Operacao($Operacao, [Type]$Tipo) {
    $tarefa = $metodo.MakeGenericMethod($Tipo).Invoke($null, @($Operacao))
    $tarefa.Wait()
    $tarefa.Result
}
$arquivo = Esperar-Operacao ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Imagem)) ([Windows.Storage.StorageFile])
$fluxo = Esperar-Operacao ($arquivo.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decodificador = Esperar-Operacao ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($fluxo)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Esperar-Operacao ($decodificador.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$idioma = [Windows.Globalization.Language]::new('pt-BR')
$motor = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($idioma)
if ($null -eq $motor) { throw 'OCR pt-BR indisponivel.' }
$resultado = Esperar-Operacao ($motor.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$linhas = @($resultado.Lines | ForEach-Object {
    $palavras = @($_.Words | ForEach-Object {
        $r = $_.BoundingRect
        @{ text = $_.Text; x = $r.X; y = $r.Y; width = $r.Width; height = $r.Height }
    })
    @{ text = $_.Text; words = $palavras }
})
ConvertTo-Json -InputObject $linhas -Compress -Depth 6
$bitmap.Dispose()
$fluxo.Dispose()
