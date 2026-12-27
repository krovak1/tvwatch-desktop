# TV Watch 6.1

IPTV přehrávač s programem (EPG), nahráváním a plánováním (PyQt6).

## Novinky v 6.1
- **Kontrola kanálů** zkusí stáhnout i kousek videa. Dřív stačilo, že adresa vrátila playlist, takže prošly i kanály bez obrazu.
- **Domů ukazuje jen ověřené kanály.** Kanál, který nejde pustit nebo se během deseti minut třikrát přeruší, se tři dny nenabízí.
  Když mezitím pět minut hraje bez výpadku, vrátí se dřív.
- **Nové řady na Domů:** Pozdě večer, Seriály, Pro děti, Dokumenty, Zprávy, Hudba a Naplánované nahrávky.
  Když program neuvádí žánr, určí se podle zaměření kanálu.

## Novinky v 6.0
- **Domů:** velká karta s kanálem a řady Právě běží, Oblíbené, Večer v televizi, Filmy, Sport, Začíná za chvíli, Naposledy sledované
  a Nahrávky ze serveru. Tužkou nahoře jde řady přeskládat nebo vypnout.
- **Synchronizace přes pCloud nebo OneDrive** (složka `Databáze/tvwatch`): oblíbené, seznamy, země, zdroje, naposledy sledované,
  rozložení Domů a nahrávky jsou společné pro počítače i mobil. Volba „Sdílet jen nahrávky“ je pro další členy rodiny.
- **Server pro nahrávání:** jeden počítač se v Nastavení → Cloud a server označí jako server. Pořady vybrané v mobilu nebo na jiném
  počítači nahraje do své složky a s parametry ze svého nastavení. Když vysílání vypadne, naváže dalším souborem.
- **Přehrání nahrávek:** ve stejné síti přímo ze serveru, jinde z cloudu. Do cloudu se nahrávka pošle, jen když si o to řeknete,
  a po 14 dnech se odtamtud smaže (jde změnit). Místo, kde jste skončili, si pamatují všechna zařízení.

Zkouška synchronizace a serveru: `python3 tests/test_sync.py [adresa streamu]`

## Novinky v 5.0
- **Vzhled jako AudioForge a NewsForge:** levé menu s barevnými dlaždicemi, horní lišta s hledáním, kanály jako karty,
  panel přehrávače pod videem, barevné ikony a nová ikona aplikace.
- **Šest motivů:** Tmavý, Světlý, Mušle, Retro, Jantar a Neon (Nastavení → Vzhled, změna je vidět hned).
- **Zdroje a Nastavení** jsou stránky okna, změny se uloží i při odchodu na jinou stránku. Ctrl+1 až Ctrl+5 přepíná stránky.

## Novinky v 4.1
- **Záseky:** zastavený nebo přerušený stream se sám obnoví, případně přejde na záložní adresu.
- **Okno nezamrzá:** párování programu, loga, ukončení nahrávání a timeshiftu běží na pozadí.
- **Program česky, jinak slovensky:** nové párování kanálů, stanice s podobným názvem se nepletou.
- **Pády:** záznam v `crash.log` (vedle `log.txt`), v Nastavení → Přehrávání jde vypnout dekódování grafickou kartou.

## Novinky ve 4.0
- **Nový vzhled** stejný jako Stahovač, Strážce a Čistič: levá navigace s akcentovým proužkem, karty se zaoblenými rohy,
  přechodová tlačítka a tři motivy – **Tmavý, Světlý, Mušle** (přepínač dole v navigaci nebo Nastavení → Vzhled).
  Barva zvýraznění je ve výchozím stavu podle motivu, v Nastavení jde změnit.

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
vyrobí `installer\TVWatch-6.1-setup.exe`. Průvodce: jazyk (CZ/SK/EN), instalace pro všechny / jen pro mě,
komponenty (aplikace, ffmpeg, Start menu, plocha, spouštění při přihlášení), složka, odinstalace s dotazem na nastavení.
Tichá instalace: `TVWatch-6.1-setup.exe /S /D=C:\\TVWatch` (komponenty podle výchozího výběru).

## Vzdálené ovládání z mobilu
Nastavení → Vzdálené ovládání: PIN a adresa PC. Mobilní aplikace TV Watch (Android) PC najde v téže Wi-Fi, ovládá přehrávání a umí na PC poslat kanál. Porty: 47801/TCP (API), 47800/UDP (vyhledání). Spojení je nešifrované – jen domácí síť.
