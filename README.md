# Git Diff Exporter

Git repository branch farklarını seçilen hedef klasöre aktarır.

## Çalıştırma

```powershell
python git_diff_exporter.py
```

## EXE oluşturma

```powershell
pyinstaller --clean --noconfirm GitDiffExporter.spec
```

Çıktı: `Git Diff Exporter/dist/GitDiffExporter.exe`

Uygulama açılışta `git_diff_exporter_settings.json` dosyasını okur. Repo listesi ve hedef klasör otomatik saklanır; `Ayarları export et` ile başka bir JSON dosyasına da aktarılabilir.
