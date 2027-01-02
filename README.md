# Satèl·lit recent: Pirineu, Catalunya, Alps i Selva Negra

L'última foto sense núvols de cada racó, muntada cada dia per a [Rutes i cims](https://github.com/daniroes/rutes-i-cims).

- Trossos de 512 px, zooms 10 a 13. Als Alps, el zoom 13 només hi és per sobre dels 1.500 m; a la Selva Negra, els Vosges i l'Alb de Suàbia, dels 1.000 m.
- `fes.py` tria, lloc a lloc, la imatge clara més nova dels últims 40 dies. Les dates van dins de cada tros (XMP).
- `n/`: on hi ha neu, a uns 26 m, amb el dia de cada píxel (canal vermell: 1 sense neu, 2 neu; verd: posició a la llista de dies de l'XMP).
- `n/<zona>.bin`: tota la neu d'una zona en un sol fitxer, per a l'app sense connexió.
- `estacions.json`: la neu que mesuren unes 900 estacions i quant s'hi equivoca el model del temps (`estacions.py`). L'app ho fa servir per corregir el gruix.
- `salut.json`: si cada servei que fa servir l'app encara respon i, si no, des de quan (`salut.py`). L'app avisa quan una font important fa tres dies que falla. Si una font d'estacions no respon, se'n manté l'última lectura fins a 84 hores.
- Opcional: amb una clau gratuïta d'[AEMET OpenData](https://opendata.aemet.es) desada com a secret `AEMET`, i `AEMET: ${{ secrets.AEMET }}` a l'`env` del pas que executa `fes.py`, també hi entren les estacions de l'Aragó i Navarra.
- GitHub Actions mira dos cops al dia si hi ha imatges noves, refà només els llocs que canvien i ho publica a GitHub Pages.
- `historial.csv`: cada foto publicada.

Neu mesurada: [WSL Institute for Snow and Avalanche Research SLF](https://www.slf.ch) (CC BY 4.0), [Météo-France](https://meteo.data.gouv.fr) (Licence Ouverte 2.0), Meteocat, [LWD Tirol](https://lawinen.report), [GeoSphere Austria](https://data.hub.geosphere.at) (CC BY 4.0), [Meteotrentino](https://www.meteotrentino.it), [Meteo Südtirol](https://data.civis.bz.it) (CC0), ARPA Lombardia, [ARPA Piemonte](https://www.arpa.piemonte.it) (CC BY 4.0), [ARPAV](https://www.arpa.veneto.it) (CC BY 4.0), [ARPA FVG](https://www.meteo.fvg.it) (CC BY 4.0), [Centro Funzionale Valle d'Aosta](https://cf.regione.vda.it), ARSO, [DWD](https://opendata.dwd.de) (CC BY 4.0) i el butlletí del [Servei Meteorològic Nacional d'Andorra](https://www.meteo.ad/estatneu). Model: MeteoSwiss i KNMI, via [Open-Meteo](https://open-meteo.com) (CC BY 4.0).

Conté dades Copernicus Sentinel modificades. Imatges de [Earth Search](https://earth-search.aws.element84.com/v1) (Element 84) i AWS Open Data. Altituds: [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/).

Cada dia, `salut.py` prova totes les fonts i `control.py` obre l'app publicada i compara el que surt amb els butlletins oficials (ICGC, SLF) i amb el que mesuren les estacions. El resultat és a `salut.json`, i l'app el llegeix.
