Name:           tvwatch
Version:        6.1
Release:        1%{?dist}
Summary:        IPTV přehrávač s EPG, nahráváním a plánováním
License:        MIT
BuildArch:      noarch
Source0:        %{name}-%{version}.tar.gz

Requires:       python3
Requires:       python3-pyqt6
Requires:       qt6-qtmultimedia
Requires:       qt6-qtsvg
Recommends:     ffmpeg
Recommends:     mesa-va-drivers

%description
PyQt6 IPTV přehrávač: program (EPG) jako časová osa, nahrávání s parametry
a profily (H.265/H.264, VAAPI/NVENC/CPU, MKV/MP4/TS), plánování, série,
timeshift a ikona v oznamovací oblasti.

%prep
%setup -q

%build

%install
install -d %{buildroot}%{_datadir}/tvwatch
cp -r tvwatch %{buildroot}%{_datadir}/tvwatch/
find %{buildroot}%{_datadir}/tvwatch -name '__pycache__' -prune -exec rm -rf {} +
install -Dm755 tvwatch.sh %{buildroot}%{_bindir}/tvwatch
install -Dm644 tvwatch.desktop %{buildroot}%{_datadir}/applications/tvwatch.desktop
for s in 16 32 48 64 128 256 512; do
  install -Dm644 icons/$s.png %{buildroot}%{_datadir}/icons/hicolor/${s}x${s}/apps/tvwatch.png
done

%files
%{_bindir}/tvwatch
%{_datadir}/tvwatch
%{_datadir}/applications/tvwatch.desktop
%{_datadir}/icons/hicolor/*/apps/tvwatch.png

%changelog
* Sun Dec 27 2026 Marek Chromý <marek@localhost> - 6.1-1
- Přísnější kontrola kanálů, Domů jen s funkčními kanály, nové řady

* Sun Dec 27 2026 Marek Chromý <marek@localhost> - 6.0-1
- Stránka Domů, synchronizace přes pCloud a OneDrive, server pro vzdálené nahrávání

* Sun Dec 27 2026 Marek Chromý <marek@localhost> - 5.0-1
- Nový vzhled podle AudioForge a NewsForge, šest motivů, nová ikona, Zdroje a Nastavení jako stránky

* Sun Dec 27 2026 Marek Chromý <marek@localhost> - 4.1-1
- Obnova zaseknutého streamu, program česky/slovensky, okno neblokuje EPG, loga ani nahrávání

* Sat Dec 19 2026 Marek Chromý <marek@localhost> - 4.0-1
- Verze 4.0: nový vzhled (Tmavý, Světlý, Mušle), světlé ovládání videa, lepší párování programu

* Sat Dec 19 2026 Marek Chromý <marek@localhost> - 3.6.1-1
- Lepší párování kanálů s programem (CT 1 = ČT1)

* Sat Dec 19 2026 Marek Chromý <marek@localhost> - 3.6-1
- Nový vzhled ve stylu Stahovače, Strážce a Čističe (boční navigace, motivy Tmavý / Světlý / Mušle)

* Sat Dec 19 2026 Marek Chromý <marek@localhost> - 3.5-1
- Výkon: ikony kanálů se zmenšují jen jednou (cache), hledání se filtruje až po dopsání,
  kontrola funkčnosti kanálů se při přehrávání videa zpomalí, méně souběžných kontrol

* Sat Dec 05 2026 Marek Chromý <marek@localhost> - 3.4-1
- Seznamy zemí: CZ + SK dohromady, CZ, SK a další; informační řádek, skrývání nefunkčních
- Nastavení: záložka Správa zdrojů (přehled), filtr podle zdroje v pokročilých volbách
- Vzdálené ovládání z mobilní aplikace v téže Wi-Fi (PIN, vyhledání v síti, přehrát na PC)
- Windows: online instalátor (NSIS) i v GitHub Release

* Fri Dec 04 2026 Marek Chromý <marek@localhost> - 3.3-1
- Jednoduchý výběr zemí (tlačítko Země), zdroje vždy zapnuté
- Záložka Seznamy: automatické seznamy podle zemí + vlastní seznamy
- Odkazy na GitHub (blob) se převádějí na raw

* Sun Nov 29 2026 Marek Chromý <marek@localhost> - 3.2-1
- Tlačítko řazení kanálů (název A–Z/Z–A, země, skupina, zdroj, stav, kvalita)

* Sun Nov 15 2026 Marek Chromý <marek@localhost> - 3.1-1
- Nové rozhraní, EPG časová osa, parametry nahrávání a profily
