# Vuorovahti

[![CI](https://github.com/onniytikka/vuorovahti/actions/workflows/ci.yml/badge.svg)](https://github.com/onniytikka/vuorovahti/actions/workflows/ci.yml)

Selaimessa toimiva demo kotisiivousyrityksen päivittäiseen työnjohtoon. Kun siivooja ilmoittaa
aamulla olevansa sairaana, Vuorovahti näyttää, mitkä käynnit jäävät ilman tekijää, ehdottaa
sopivia sijaisia ja auttaa ilmoittamaan asiakkaalle.

**Demo:** _linkki lisätään julkaisun jälkeen_ · Kaikki tiedot ovat kuvitteellisia.

Etusivu avaa demopäivän, jolla on lyhyt ohje "Näin kokeilet". Ilmainen palvelin nukkuu
käyttämättömänä, joten ensimmäinen lataus voi kestää noin minuutin. Kirjautumista ei tarvita, ja
"Palauta demodata" -painike aloittaa tarinan alusta.

## Ongelma

_Täydennä: mikä työnjohtajan arjessa on hankalaa, kun joku sairastuu, ja mitä Vuorovahti
helpottaa._

## Työnkulku

_Täydennä, kun valmis: askel askeleelta, mitä työnjohtaja tekee ja mitä sovellus tekee._

## Tekniikka

| Osa | Valinta |
| --- | --- |
| Sovellus | Python 3.12, Flask (application factory + blueprint), Jinja-sivut |
| Tietokanta | PostgreSQL 16, SQLAlchemy |
| Testit | pytest (paikallisesti SQLite, CI:ssä oikea PostgreSQL) |
| Paketointi | Docker, Docker Compose |
| CI | GitHub Actions: ruff, testit PostgreSQL:ää vasten, koko pinon savutesti |
| Julkaisu | Render (render.yaml) |

## Käynnistys

Dockerilla (helpoin):

```bash
docker compose up --build
# avaa http://localhost:8000
```

Ilman Dockeria sovellusta (tietokanta silti Dockerissa):

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
docker compose up -d db
flask --app app init-db
flask --app app seed              # kuvitteellinen aikataulu alkaen tästä päivästä
flask --app app run --debug       # http://127.0.0.1:5000
```

`flask --app app seed` korvaa kaiken datan uudella kuvitteellisella aikataululla. Saman tekee
selaimessa "Palauta demodata" -painike.

### Julkaisu Renderiin

1. Render → New → Blueprint → valitse tämä repo. `render.yaml` luo ilmaisen web-palvelun ja
   PostgreSQL-tietokannan sekä generoi `SECRET_KEY`:n.
2. Käynnistyessä palvelu luo taulut ja lataa demodatan, jos tietokanta on tyhjä
   (`seed --if-empty`). Terveystarkistus: `/health`.

Huomioita:

- Ilmainen palvelu nukahtaa käyttämättömänä; ensimmäinen lataus kestää noin minuutin.
- Renderin ilmainen tietokanta vanhenee 30 päivässä. Luo se tarvittaessa uudelleen.
- `init-db` käyttää `create_all`:ia, joka ei lisää sarakkeita olemassa olevaan tauluun
  (projektissa ei ole migraatioita). Jos malli muuttuu julkaisun jälkeen, tietokanta luodaan
  uudelleen; demodatalle se riittää.

## Testaus

```bash
pytest
ruff check . && ruff format --check .
```

_Täydennä: mitä testit kattavat ja mitä testasin käsin._

## Roadmap

- [x] Runko: Flask + PostgreSQL, kuvitteellinen data (8 siivoojaa, 48 asiakasta, 3 viikkoa
      käyntejä), päivänäkymä, terveystarkistus, testit, Docker, CI
- [x] Poissaolon kirjaus: siivooja merkitään sairaaksi päiväksi → hänen käyntinsä muuttuvat
      tilaan "Ilman tekijää", ja muutos kirjataan tapahtumalokiin
- [x] Sijaisehdotukset perusteluineen: tuttu siivooja ensin, sama alue, vapaa matka-ajat ja
      ±30 min huomioiden, viikkotunnit eivät ylity, avainten saatavuus
- [x] Siirto yhdellä klikkauksella: käynti sijaiselle, tapahtuma lokiin, valmis viesti asiakkaalle
- [x] Viestien lähetys ja peruminen: "Lähetä viestit ja vahvista" tekee siirroista lopullisia
      (lähetys simuloitu), "Peru sairastuminen" palauttaa käynnit, joista ei ole vielä viestitty
- [x] Poikkeus: ei sopivaa sijaista tai avain poissa olevalla → "Soita asiakkaalle" ja seuraava
      vapaa aika tutulla siivoojalla
- [x] Päivän eurot: vaarassa oleva ja pelastettu liikevaihto sekä lisäajo
- [x] Jatkuvuusvahti: jos asiakkaalla kävi viimeksi vieras sijainen, vain tuttu siivooja tai soitto
- [ ] Julkaisu Renderiin ja "Palauta demodata" -painike
- [ ] Varmuusverkko: asiakkaat, joilla on vain yksi tuttu siivooja, ja ehdotettu varahenkilö
- [ ] Kuvaus: tärkeimmät valinnat, testaus ja keskeneräiset asiat

## Tärkeimmät valinnat

_Täydennä._

## Keskeneräistä

_Täydennä._

## Tekoälyn käyttö

Rakennettu tekoälyavusteisesti (Claude Code). Suunnittelin ja tarkistin jokaisen muutoksen ja
hyväksyin sen itse.
