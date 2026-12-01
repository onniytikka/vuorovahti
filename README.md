# Vuorovahti

[![CI](https://github.com/onniytikka/vuorovahti/actions/workflows/ci.yml/badge.svg)](https://github.com/onniytikka/vuorovahti/actions/workflows/ci.yml)

Selaimessa toimiva demo kotisiivousyrityksen päivittäiseen työnjohtoon. Kun siivooja ilmoittaa
aamulla olevansa sairaana, Vuorovahti näyttää, mitkä käynnit jäävät ilman tekijää, ehdottaa
sopivia sijaisia ja auttaa ilmoittamaan asiakkaalle.

**Demo:** https://vuorovahti.onrender.com · Kaikki tiedot ovat kuvitteellisia.

Etusivu avaa demopäivän, jolla on lyhyt ohje "Näin kokeilet". Ilmainen palvelin nukkuu
käyttämättömänä, joten ensimmäinen lataus voi kestää noin minuutin. Kirjautumista ei tarvita, ja
"Palauta demodata" -painike aloittaa tarinan alusta.

![Päivänäkymä kesken demon: Aino on sairaana, 8.30 käynti on siirretty Mikolle, 11.30 käynnille
ehdotetaan sijaisia ja 14.30 käynti vaatii soiton](docs/screenshot.png)

## Ongelma

Kotisiivousyrityksen lupaus asiakkaalle on tuttu siivooja, ja tulot tulevat laskutetuista
tunneista. Kun siivooja ilmoittaa aamulla olevansa sairas, molemmat ovat vaarassa. Työnjohtajan
pitää nopeasti selvittää, mitkä käynnit jäävät ilman tekijää ja kuka voi tuurata: kenellä on
aikaa matkoineen, kuka mahtuu viikkotunteihinsa, pääseekö sijainen sisään ja tunteeko asiakas
hänet ennestään. Lisäksi asiakkaalle pitää kertoa muutoksesta. Jokainen käynti, jolle ei löydy
tekijää, on menetettyä liikevaihtoa.

Vuorovahti tekee nämä tarkistukset, ehdottaa sijaisia perusteluineen, kirjoittaa viestin
asiakkaalle valmiiksi ja näyttää, mitä aamu maksaa euroina.

## Työnkulku

1. Työnjohtaja avaa päivänäkymän: käynnit siivoojittain ja yhteenveto ylhäällä.
2. Hän merkitsee sairastuneen siivoojan sairaaksi. Tämän päivän käynnit siirtyvät tilaan
   "Ilman tekijää", ja muutos kirjataan tapahtumalokiin.
3. Jokaiselle käynnille sovellus ehdottaa enintään kolme sijaista. Kelpaava sijainen on
   aktiivinen ja paikalla, ehtii käynnille matkoineen työpäivän (8–17) sisällä ja mahtuu
   viikkotunteihinsa. Aloitus saa siirtyä enintään 30 minuuttia. Järjestys: kodin tunteva
   ensin, sitten sama alue, sitten vähiten viikkotunteja. Jokaisella ehdotuksella on perustelut,
   esim. "Käynyt täällä ennenkin · Sama alue · Alkaa 15 min myöhemmin · Viikolla 26 / 37 h".
4. "Siirrä" antaa käynnin sijaiselle. Palvelin tarkistaa säännöt uudelleen ja kirjaa siirron.
   Asiakkaalle on valmis viesti, jossa kerrotaan, kuka tulee ja milloin. Viestissä mainitaan
   myös, jos sijainen on käynyt kodissa ennenkin.
5. Jos kukaan ei kelpaa, käynti saa tilan "Soita asiakkaalle", syyn ja seuraavan vapaan ajan
   tutulla siivoojalla (10 arkipäivän sisällä, puolen tunnin välein). Kun asiakas suostuu
   puhelimessa, "Sovittu: siirrä tähän aikaan" siirtää käynnin. Palvelin hakee ajan uudelleen. Syitä on kolme: ainoa
   avain on sairaalla siivoojalla, vapaata sijaista ei ole, tai asiakkaalla kävi viimeksi vieras
   sijainen eikä tuttu ole vapaana (jatkuvuusvahti).
6. "Lähetä viestit ja vahvista" lähettää viestit (demossa simuloitu) ja tekee siirroista
   lopullisia. "Peru sairastuminen" palauttaa siivoojalle ne käynnit, joista asiakkaalle ei ole
   vielä viestitty.
7. Europaneeli näyttää vaarassa olevan liikevaihdon, pelastetun osuuden, soitettavat asiakkaat ja
   sijaisten lisäajon kustannuksen.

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

pytest-testit:

- Säännöt testataan tavallisilla olioilla ilman tietokantaa: sijaisten kelpoisuus ja järjestys,
  aloitusajan siirto, matka-ajat, jatkuvuusvahti, lisäajon laskenta ja eurot.
- Palvelut ja reitit testataan tietokantaa vasten: tilamuutokset, lokitapahtumat, viestit,
  peruminen, seuraava vapaa aika ja sivun sisältö. Paikallisesti testit ajetaan SQLitellä
  muistissa, CI:ssä oikeaa PostgreSQL 16:ta vasten.
- Virhetapaukset: tuplaklikkaus, vanhentunut sivu, kelpaamaton sijainen, jo lähetetty viesti,
  puuttuva siivooja (400), tuntematon käynti (404) ja GET-pyyntö lomakkeen osoitteeseen (405).
- Demon tarina ajetaan testissä päästä päähän siemendatalla, joten ohjeen askeleet pysyvät
  totena.
- CI (GitHub Actions) ajaa ruffin, testit PostgreSQL:ää vasten ja savutestin, joka käynnistää
  koko Docker-pinon.

Käsin: kävin demon läpi selaimessa paikallisesti. Siitä syntyivät viestien lähetys ja
sairastumisen peruminen. Julkaistulla sivulla koko tarina käytiin läpi 30.11.
automaattisella tarkistusskriptillä, minkä jälkeen data palautettiin.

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
- [x] Julkaisu Renderiin ja "Palauta demodata" -painike
- [ ] Varmuusverkko: asiakkaat, joilla on vain yksi tuttu siivooja, ja ehdotettu varahenkilö
- [x] Kuvaus: tärkeimmät valinnat, testaus ja keskeneräiset asiat

## Tärkeimmät valinnat

1. **Säännöt ovat tavallisia funktioita, eivät reittejä.** Esimerkiksi sijaisten järjestys
   (`rank_substitutes`) ottaa valmiiksi ladatun datan eikä tee kyselyjä, joten sen voi testata
   ilman tietokantaa. Hinta: data ladataan etukäteen yhdessä paikassa (`load_day_context`), ja
   funktioilla on enemmän parametreja.
2. **Palvelin päättää, ei sivu.** Siirrossa lomake lähettää vain siivoojan, ja palvelin ajaa
   säännöt uudelleen. Aloitusaika tulee säännöistä, ei lomakkeesta. Vanhentunut sivu tai
   tuplaklikkaus ei siksi riko mitään. Hinta: yksi ylimääräinen laskenta jokaisella klikkauksella.
3. **Mikä tallennetaan, mikä lasketaan.** Tilamuutokset ja sijaisen lisäajo tallennetaan
   tapahtumina, koska ne ovat päätöksen hetken tosiasioita. Soiton syy, seuraava vapaa aika ja
   jatkuvuusvahdin tila lasketaan sivua näytettäessä, joten ne eivät vanhene. Hinta: sivun
   lataus tekee enemmän kyselyjä, kun soitettavia käyntejä on useita.
4. **Luonnos ja lähetys erikseen.** Siirto on luonnos, kunnes viestit lähetetään. Lähetetty
   muutos jää voimaan, vaikka sairastuminen peruttaisiin, koska asiakkaalle on jo kerrottu.
   Hinta: yksi klikkaus lisää työnjohtajalle.
5. **Yksinkertaiset oletukset, jotka näkyvät.** Matka-ajat tulevat pienestä taulukosta (sama
   alue 30 min, naapurialue 45, kaukana 60) reitityspalvelun sijaan. Hinnat ja palkkakustannus
   ovat demo-oletuksia, jotka on merkitty sivulle. Rahat lasketaan `Decimal`illa.

## Keskeneräistä

- **Varmuusverkko** puuttuu: asiakkaat, joilla on vain yksi tuttu siivooja, ja heille ehdotettu
  varahenkilö.
- **Soitossa voi sopia vain ehdotetun ajan.** Jos asiakas haluaa jonkin muun ajan, sitä ei voi
  vielä valita. Seuraava askel olisi lista useammasta vapaasta ajasta.
- **Ei kirjautumista eikä CSRF-suojaa**, koska demo on julkinen. Oikeassa käytössä molemmat
  tarvitaan.
- **Ei migraatioita.** Taulut luodaan `create_all`:lla. Jatkossa Alembic.
- **Kyselyt:** asiakkaan edellinen käynti haetaan lataamalla koko historia, ja seuraavan vapaan
  ajan haku tekee kyselyt päivä kerrallaan. Isommalla datalla ne kannattaa yhdistää.
- **Samanaikaiset siirrot** tarkistetaan vain tilasta. Kahden työnjohtajan yhtäaikaiseen
  klikkaukseen tarvittaisiin rivilukko tai ehdollinen päivitys.
- Matka-ajat korvattaisiin reitityspalvelulla ja simuloitu lähetys tekstiviestirajapinnalla.
- Jatkoideoita: vapaa kapasiteetti alueittain myynnille, asiakkaan oma linkki ajan
  vaihtamiseen ja tekoälyn luonnostelemat viestit.

## Tekoälyn käyttö

Rakennettu tekoälyavusteisesti. Claude Code kirjoitti suurimman osan koodista. Minä päätin, mitä
rakennetaan ja missä järjestyksessä, kokeilin sovellusta selaimessa ja hyväksyin jokaisen
muutoksen ennen committia.

## Oikeudet

© 2026 Onni Tikka. Kaikki oikeudet pidätetään. Koodia saa lukea, ajaa omalla koneella ja
kokeilla demossa ennakkotehtävän arviointia varten. Muu käyttö, kuten kopiointi tai käyttö
kaupallisessa tuotteessa, vaatii kirjallisen luvan. Ks. [LICENSE](LICENSE).
