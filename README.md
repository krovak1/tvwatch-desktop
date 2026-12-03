# TV Watch (desktop – Linux a Windows)

IPTV přehrávač v PyQt6: více zdrojů playlistů (Free-TV, iptv-org, vlastní), kontrola funkčnosti kanálů,
filtry a řazení, oblíbené a seznamy, EPG jako časová osa, nahrávání s parametry a profily (ffmpeg),
plánování, timeshift. Android verze: repozitář `tvwatch-android`.

## Instalace
Hotové balíčky jsou v [Releases](../../releases):
- Fedora: `sudo dnf install ./tvwatch-*.noarch.rpm`
- Debian/Ubuntu: `sudo apt install ./tvwatch_*_all.deb`
- Windows: `TVWatch-*-setup.exe` (nebo `TVWatch-*-portable.zip`)

## Spuštění ze zdrojů
```bash
pip install -r requirements.txt
python run.py
```

## Sestavení
- Linux: `./build-deb.sh`, `./build-rpm.sh`
- Windows: `windows\build-windows.bat` (PyInstaller + NSIS)
- Vydání: `git tag v3.2 && git push --tags` – GitHub Actions sestaví vše a vytvoří Release.

Licence: MIT.

---
# TV Watch 3.2

IPTV přehrávač s programem (EPG), nahráváním a plánováním (PyQt6).

## Novinky ve 3.0
- Nové rozhraní: stránky **Přehrávač / Program / Nahrávky**, vektorové ikony, karty kanálů s průběhem pořadu.
- **Ovládání přes video** (překryv), samo se schová; pauza / pohyb myši ho zobrazí.
- **Program (EPG) jako časová osa**: kanály × čas, čára „teď“, přiblížení (Ctrl + kolečko), hledání pořadů,
  detail pořadu, nahrát pořad / všechny epizody jedním klikem. Lepší párování kanálů s EPG, více zdrojů.
- **Parametry nahrávání**: H.265/H.264 (CPU, VAAPI, AMF, NVENC, QSV) nebo kopie, MKV/MP4/TS, kvalita (CRF/QP) nebo datový tok,
  rychlost kódování, rozlišení, FPS, odstranění prokládání, zvuk (AAC/kopie, stopy), titulky (TS), šablona názvu,
  podsložky podle kanálu, dělení souborů, obnova spojení. **Profily** (vestavěné i vlastní), dialog „Nahrát s parametry…“.
- Stránka **Nahrávky**: probíhající (velikost, čas, stop), plán, pravidla pro série, hotové soubory.

## Zdroje, filtry a seznamy
- **Zdroje** (tlačítko v postranním panelu): zapnout/vypnout, přidat vlastní (URL nebo soubor M3U), upravit, odebrat, aktualizovat.
  Zapnuté zdroje se sloučí do jednoho seznamu. Vestavěné: **Free-TV** (svět), iptv-org podle země / jazyka / kategorie.
- **Aktualizace při každém spuštění**: kanály se hned zobrazí z mezipaměti, zdroje se na pozadí obnoví a následně se
  ověří funkčnost kanálů (oblíbené první). Nefunkční se skryjí. Vše se nastavuje v Nastavení → Zdroje a aktualizace.
- **Filtry**: zdroj, země, skupina, jazyk, kvalita (SD/HD/FHD/4K), stav (funkční / nefunkční / neověřené), jen s EPG,
  jen s logem, řazení. **Seznamy kanálů**: vlastní pojmenované seznamy, přidání z kontextového menu, export do M3U.

## Linux
- ze zdrojů: `python3 run.py` (python3-pyqt6 vč. QtSvg a QtMultimedia, ffmpeg)
- balíčky: `sh build-rpm.sh` (Fedora) / `sh build-deb.sh` (Debian, Ubuntu) / `pip install .`
- H.265 na AMD: VAAPI (`mesa-va-drivers-freeworld` na Fedoře + ffmpeg z RPM Fusion). Ověření: `vainfo`.

## Windows
- ze zdrojů: `windows\run-windows.bat`; EXE + instalátor: `windows\build-windows.bat`
- H.265/H.264 na AMD: AMF (ovladač Adrenalin + ffmpeg s `hevc_amf`), dále NVENC, QSV a CPU.
- Konfigurace: %APPDATA%\TVWatch\config.json (starý formát nahrávání se převede automaticky).

## Klávesy
F fullscreen • Mezerník pauza • M ztlumit • N/P kanály • S snímek • Ctrl+R nahrávat • Ctrl+D oblíbený •
G program • I statistiky • W mini • T vždy nahoře • Ctrl+↑/↓ hlasitost

## Windows instalátor (NSIS)
`windows\build-windows.bat` sestaví EXE, přibalí ffmpeg a (je-li nainstalován NSIS, `winget install NSIS.NSIS`)
vyrobí `installer\TVWatch-3.2-setup.exe`. Průvodce: jazyk (CZ/SK/EN), instalace pro všechny / jen pro mě,
komponenty (aplikace, ffmpeg, Start menu, plocha, spouštění při přihlášení), složka, odinstalace s dotazem na nastavení.
Tichá instalace: `TVWatch-3.2-setup.exe /S /D=C:\\TVWatch` (komponenty podle výchozího výběru).
