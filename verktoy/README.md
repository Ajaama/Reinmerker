# Oppdatere merkene

`python3 -I verktoy/oppdater.py --prov` viser hva som er endret i Mearka. Uten `--prov` skrives endringene.

Appen ligger på to adresser. Kjør med `--ogsa ../finnreinmerke/app` (app-mappen i en klone av Ajaama/finnreinmerke), og publiser begge repoene.

- Kode 0: ingen endringer, bare `sjekket.json` er oppdatert. Kode 10: endringer er skrevet og kan publiseres. Kode 2: stoppet, ingenting er skrevet.
- Skriptet stopper ved feil i hentingen, uvanlig store avvik og endringer i distriktene. `--godkjent` slipper bare gjennom store avvik, og skal brukes etter at noen har sett på dem.
- Navn, notater og favoritter ligger på telefonene, knyttet til merkets `id`. Fjernede merker flyttes til `arkiv` i `endringer.json` og slettes aldri, så det brukerne har lagret, fortsatt vises.
- Når et merkenummer registreres på nytt, får det ny `id`. Navn flyttes ikke over, fordi eieren kan være en annen.

Krever `pip install pillow numpy scikit-image`.
