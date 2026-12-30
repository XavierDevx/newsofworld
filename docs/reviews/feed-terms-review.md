# Feed terms review

- **Date:** 2026-12-30 (both the collection and this review).
- **Reviewer:** a second agent (Claude), not the author of `docs/superpowers/plans/2026-12-29-entry-screen.md`. Task 2 of that plan.
- **Question:** may a public, non-commercial site list, for 7 days, each item's title and link (`title`), also the feed's short extract (`extract`), or nothing from the outlet (`none`)? The text is kept in public static files.
- **Method:** a script collected, per outlet, the feed's rights notice, the terms pages it found and keyword-matched sentences from them. This review read all of that output (134 outlets, 138 registry feeds). Nothing else was fetched. A refusal (403, 429, robots.txt) is recorded, not worked around.

## Rules applied

- `extract`: only with explicit permission in the text read (open licence, or feed terms allowing display with link or credit).
- `none`: the text restricts the feed or the content to personal use, bars use on other sites or apps, or bars storing, aggregating or automatically collecting it. Where only site-wide wording says so, it counts if it is that specific.
- `title`: everything else, including nothing readable, a refusal, and a bare reservation of rights (even one that lists "reproduction" or "storage" among the reserved acts) that does not address feeds. For outlets with nothing readable this is the plan's default, **not** a finding that listing titles is allowed. The owner can override any verdict in writing.
- **Confidence:** `high` means the sentences read directly support the verdict. `low` means it is a default, an inference, or rests on a truncated or ambiguous sentence.

## Limits of this review

- Only keyword-matched sentences were read, often cut off mid-sentence. A prohibition (or a permission) elsewhere on a page can be missed.
- Some pages found by the script are not the outlet's terms (article pages, Google, Apple, Mailchimp, Salesforce, Cloudflare). They were disregarded.
- Where a corporate page is linked from the outlet's home page (Euronews, PMC, Static Media, Webedia, Ziff Davis, France Médias Monde), it was taken to apply to that outlet.
- Licences cover what the publisher owns. Agency or partner text inside a feed may not be covered.
- This is not legal advice. It does not decide whether quotation or linking exceptions would allow more in any country.

## Applying it

- Written into `sources/sources.yaml` on 2026-12-30; a test keeps the registry equal to the table below, with the owner's decision on top. `news_use` defaults to `title`.
- **Owner's decision (Javier, 2026-12-30):** the `extract` feeds are published as `title`, because the screen does not meet their licence conditions. The table keeps the reviewer's verdicts; no feed publishes an extract.
- The verdicts reach the static news list only. The database path (worker, API, publish to D1) does not read `news_use`.
- Conditions for every `extract`: name the outlet, link to the original, show the feed's text unaltered, keep the site free of commerce and advertising. Extra conditions:
  - **CC licences** (Agência Pública BY-ND, The Conversation BY-ND, KFF Health News BY-NC-ND, Global Voices BY 3.0, Webedia sites non-commercial with attribution): name and link the licence, credit the author where the feed gives one, do not rewrite or translate. Cutting an extract short may count as a change under ND.
  - **Perfil, Ámbito:** permission comes from the RSS page; further conditions there were not captured. Do not suggest any relationship with Perfil.
  - **STAT:** only the headline and the visible paragraph(s), with a link.

## Counts

| Verdict | Outlets | of which high confidence | low confidence |
|---|---|---|---|
| `extract` | 13 | 10 | 3 |
| `title` | 89 | 1 | 88 |
| `none` | 32 | 20 | 12 |
| **Total** | 134 | | |

## Outlets

| Outlet | Registry ids | Terms URL read (or why none) | What it says (paraphrase) | Verdict | Confidence |
|---|---|---|---|---|---|
| 20minutos | 20minutos | https://www.20minutos.es/estaticos/aviso-legal-condiciones-generales-servicio.html | No licence granted; article pages bar all reproduction without written permission. Feeds not addressed. | `title` | low |
| 404 Media | 404-media | https://www.404media.co/rss/ | RSS pages matched nothing about reuse, only a remark on AI scrapers. | `title` | low |
| 9to5Google | 9to5google | none: no terms link on home page | Nothing read. | `title` | low |
| 9to5Mac | 9to5mac | none: no terms link on home page | Nothing read. | `title` | low |
| ABC (España) | abc-es | https://www.abc.es/contacto/condiciones.html | Conduct rule against reproducing or altering site content beyond intended use. Feeds not addressed. | `title` | low |
| ABC News Australia (World) | abc-au-world | none: terms page returned 403 | Feed says all rights reserved; article page restricts agency material only. | `title` | low |
| ADN Radio Chile | adn-radio | https://www.adnradio.cl/page/aviso-legal.html | Generic ban on reproducing, distributing or communicating page content. Feeds not addressed. | `title` | low |
| ANSA (English) | ansa-english | https://www.ansa.it/sito/static/copyright_e_disclaimer.html | Bans reproduction, aggregation and archiving of site and content by systematic or automated activity. | `none` | high |
| AS (Spain) | as-es | none: home page returned 403 | Nothing read; feed carries a bare copyright line. | `title` | low |
| AS Chile | as-chile | none: no terms link on home page | Nothing read; feed carries a bare copyright line. | `title` | low |
| Africanews | africanews | https://www.euronews.com/terms-and-conditions | Euronews terms, linked here: personal home use only; no other websites; no database. | `none` | low |
| Agência Brasil | agencia-brasil | https://www.ebc.com.br/termos-de-uso-e-condicoes-gerais-do-portal-da-ebc | EBC portal is for personal, non-commercial purposes only. Feeds not named. | `none` | low |
| Agência Pública | apublica | https://apublica.org/republish-our-stories/ | CC BY-ND: sites may republish. Credit, link, no changes; republication rules apply. | `extract` | high |
| Al Jazeera English | aljazeera-english | https://www.aljazeera.com/terms-and-conditions/ | Matched sentences concern user submissions and AI outputs only. | `title` | low |
| Android Authority | android-authority | none: home page returned 403 | Nothing read. | `title` | low |
| Applesfera | applesfera | https://weblogs.webedia.es/condiciones-uso.html | Creative Commons: non-commercial copying and distribution allowed with attribution to the author. | `extract` | high |
| Ars Technica | ars-technica | https://arstechnica.com/reprints/ | No republishing online or caching without permission (site-wide boilerplate). Feeds not restricted by name. | `title` | low |
| BBC News (World) | bbc-world | https://www.bbc.co.uk/usingthebbc/terms (no sentences matched) | Feed points to section 15 (metadata and RSS) of the terms; its text was not captured. | `title` | low |
| CIPER Chile | ciper | none: only an article page matched | Nothing about reuse. | `title` | low |
| CNA (Channel NewsAsia) | channel-news-asia | https://www.channelnewsasia.com/rss | RSS service is for personal, non-commercial use. | `none` | high |
| CNBC | cnbc | none: no terms link on home page | Nothing read. | `title` | low |
| Carscoops | carscoops | https://www.static.com/terms | Static Media content is for personal, noncommercial use only. Feeds not named. | `none` | high |
| Chócale | chocale | none: only an article page matched | Nothing about reuse. | `title` | low |
| Cinco Días | cincodias | none: elpais.com returned 403 | Nothing read. | `title` | low |
| Clarín | clarin | https://www.clarin.com/ayuda/terminos-condiciones.html | Matched sentences concern registration and payment; feed says all rights reserved. | `title` | low |
| Collider | collider | https://www.valnetinc.com/en/terms-of-use | Terms cover RSS feeds; no matched sentence shows what use is barred. | `title` | low |
| Colombia Reports | colombia-reports | none: only an article page fetched | Nothing about reuse. | `title` | low |
| Deadline | deadline | https://www.pmc.com/terms-of-use | Bars automated tools that copy or aggregate the services, and republishing content. | `none` | high |
| Deutsche Welle (English) | dw-english | none: no terms link on home page | Nothing read. | `title` | low |
| Diario Financiero | df | https://www.df.cl/terminos-y-condiciones | Subscribers may use content only personally; publishing or displaying it is barred. | `none` | low |
| ESPN | espn-us | none: site answered 202 with no page | Nothing read. | `title` | low |
| El Confidencial | elconfidencial | https://www.elconfidencial.com/rss/ | Offers RSS feeds by section; no conditions captured. | `title` | low |
| El Espectador | elespectador | https://www.elespectador.com/terminos/terminos-y-condiciones/ | Generic ban on reproduction, transmission and storage, save legal exceptions. Feeds not addressed. | `title` | low |
| El Financiero | elfinanciero-mx | none: only feed and opinion pages matched | Nothing about reuse. | `title` | low |
| El Mundo | elmundo | https://www.elmundo.es/registro/avisolegal.html | No copying or distributing any part without authorisation; rejects quotation exception. Feeds not addressed. | `title` | low |
| El País | elpais | none: home page returned 403 | Nothing read. | `title` | low |
| El Tiempo | eltiempo | https://www.eltiempo.com/rss | RSS feeds only for personal, non-commercial use; reproduction and storage barred. | `none` | high |
| Engadget | engadget | https://www.static.com/terms | Static Media content is for personal, noncommercial use only. Feeds not named. | `none` | high |
| Espinof | espinof | https://weblogs.webedia.es/condiciones-uso.html | Creative Commons: non-commercial copying and distribution allowed with attribution to the author. | `extract` | high |
| Eurogamer | eurogamer | https://www.eurogamer.net/terms-and-conditions | Content licensed solely for private, personal, non-commercial use. | `none` | high |
| Euronews | euronews | https://www.euronews.com/terms-and-conditions | Personal home use only; no use on other websites; no bulk storage in databases. | `none` | high |
| Europa Press | europa-press | https://www.europapress.es/avisolegal.html | Bars reproduction and redistribution without permission; mentions some permission, excluding commercial use. | `title` | low |
| Ex-Ante | ex-ante | https://www.ex-ante.cl/terminos-y-condiciones/ | Subscribers: personal use; no copying premium content or mass automated extraction. | `title` | low |
| Folha de S.Paulo | folha | none: robots.txt disallows the terms site | Nothing read; feed says all rights reserved. | `title` | low |
| Fortune | fortune | https://fortune.com/terms-of-use/ | Web site services, unless stated otherwise, are for personal, non-commercial use only. | `none` | low |
| France 24 (English) | france24-english | https://www.francemm.com/fr/legal-notice | Publisher’s notice (French version): no reproduction or transfer to another site. | `none` | low |
| Genbeta | genbeta | https://weblogs.webedia.es/condiciones-uso.html | Creative Commons: non-commercial copying and distribution allowed with attribution to the author. | `extract` | high |
| Global Voices | global-voices | https://globalvoices.org/ (article footers and feed notice) | Site licensed Creative Commons Attribution 3.0; redistribute freely following attribution policy. | `extract` | high |
| Globo Esporte | globo-esporte | none: no terms link on home page | Nothing read; feed carries a bare copyright line. | `title` | low |
| Hipertextual | hipertextual | none: no terms link on home page | Nothing read. | `title` | low |
| IEEE Spectrum | ieee-spectrum | https://www.ieee.org/about/help/site-terms-conditions.html (202, nothing captured) | Matched text is about reprint sales and privacy, not feeds. | `title` | low |
| IGN | ign | https://www.ziffdavis.com/terms-of-use | Bars publishing, distributing, displaying or aggregating content, and robots, unless expressly permitted. | `none` | high |
| IndieWire | indiewire | https://www.pmc.com/terms-of-use | Bars automated tools that copy or aggregate the services, and republishing content. | `none` | high |
| Infobae | infobae | https://www.infobae.com/terminos-y-condiciones/ | No copying or distributing any part without authorisation; rejects quotation exception. Feeds not addressed. | `title` | low |
| Interferencia | interferencia | https://interferencia.cl/terminos-y-condiciones-de-uso | No retransmitting or publishing full versions without permission; excerpts not addressed. | `title` | high |
| KFF Health News | kff-health | https://www.kff.org/about-us/terms-of-use/ | KFF sites, KFF Health News included, are CC BY-NC-ND 4.0. | `extract` | high |
| La Jornada | jornada | none: home page returned 403 | Nothing read. | `title` | low |
| La Nación (Argentina) | lanacion-ar | https://www.lanacion.com.ar/ (article footer) | Total or partial reproduction of the newspaper barred. Feeds not addressed. | `title` | low |
| La Silla Vacía | lasillavacia | none: only Google terms and article pages | Matched text concerns cookies and Google, not this outlet’s content. | `title` | low |
| La Tercera | latercera | https://www.latercera.com/terminos-y-condiciones/ | Matched sentences concern personal data only. | `title` | low |
| La Vanguardia | lavanguardia | https://www.lavanguardia.com/avisolegal.html | No use, reproduction or extraction of content for data mining or any other purpose. | `none` | low |
| MIT Technology Review | mit-tech-review | https://www.technologyreview.com/terms-of-service/ | Terms cover RSS feeds; republishing is licensed; no restriction sentence captured. | `title` | low |
| MacRumors | macrumors | none: links led to YouTube and Apple | Nothing about this outlet. | `title` | low |
| Marca | marca | https://www.marca.com/corporativo/terminos-condiciones-uso.html | Bars scraping or any automated collection of content, and redistributing it, without written permission. | `none` | high |
| MercoPress | mercopress | https://en.mercopress.com/feeds | Explains what RSS is; no conditions captured. | `title` | low |
| Mexico News Daily | mexico-news-daily | none: only article pages fetched | Nothing about reuse. | `title` | low |
| Middle East Eye | middle-east-eye | https://www.middleeasteye.net/terms-and-conditions | Matched sentences concern user material and site security. | `title` | low |
| Mongabay | mongabay | https://mongabay.com/terms/ | Personal, non-commercial use only; use on any other website barred unless stated otherwise. | `none` | high |
| Motor1 | motor1 | none: home page returned 403 | Nothing read. | `title` | low |
| Motorpasión | motorpasion | https://weblogs.webedia.es/condiciones-uso.html | Creative Commons: non-commercial copying and distribution allowed with attribution to the author. | `extract` | high |
| Mundo Deportivo | mundo-deportivo | none: no terms link on home page | Nothing read. | `title` | low |
| Muy Interesante | muy-interesante | https://muyinteresante.okdiario.com/aviso-legal.html | Content may be viewed and stored only for personal, private use; republication barred. | `none` | low |
| NASA | nasa-news | none: no terms link on home page | Nothing read. | `title` | low |
| NPR News | npr-news | https://www.npr.org/about-npr/179876898/terms-of-use | Feed marked personal use; personal sites may show an entire feed, without redistributing it. | `none` | low |
| Nature | nature-news | none: no terms link on home page | Nothing read; feed says all rights reserved. | `title` | low |
| New Scientist | new-scientist | https://www.newscientist.com/rss-feeds/ | Any use of RSS feeds is personal and non-commercial. | `none` | high |
| Newtral | newtral | none: no terms link on home page | Nothing read. | `title` | low |
| Nintenderos | nintenderos | https://www.nintenderos.com/condiciones-de-uso/ | No licence to reproduce or distribute; commercial use barred. Feeds not addressed. | `title` | low |
| Nintendo Life | nintendo-life | https://www.nintendolife.com/terms | No redistribution of any contents except listed cases, which were not captured. | `title` | low |
| O Estado de S. Paulo | estadao | https://www.estadao.com.br/termo-de-uso | Matched sentences concern personal data and comments. | `title` | low |
| Ojo a la Tele | ojo-a-la-tele | none: no terms link on home page | Nothing read. | `title` | low |
| Olé | ole | https://www.ole.com.ar/terminos-y-condiciones | Matched sentences concern registration; feed says all rights reserved. | `title` | low |
| PC Gamer | pc-gamer | https://futureplc.com/terms-conditions/ (no sentences matched) | Nothing captured. | `title` | low |
| Perfil | perfil | https://www.perfil.com/paginas-estaticas/canales-rss-aRyGO0y2C3cJ | RSS channels let you add news to your own site, under service terms. | `extract` | low |
| Pisapapeles | pisapapeles | none: only feed links matched | Nothing about reuse. | `title` | low |
| Poder360 | poder360 | https://www.poder360.com.br/termos-de-uso/ (no sentences matched) | Nothing captured. | `title` | low |
| Politico Europe | politico-eu | https://www.politico.eu/terms-conditions/ | Display and storage for personal, non-commercial use only; no other reproduction. | `none` | high |
| Polygon | polygon | https://www.valnetinc.com/en/terms-of-use | Terms cover RSS feeds; no matched sentence shows what use is barred. | `title` | low |
| Prensa Latina | prensa-latina | none: only feed links matched | Nothing about reuse. | `title` | low |
| ProPublica | propublica | https://www.propublica.org/article/trump-venezuela-oil-agreement-terms (republish box) | CC BY-NC-ND, but no syndication, including on aggregator platforms such as Google News. | `title` | low |
| Publimetro Chile | publimetro-cl | none: no terms link on home page | Nothing read. | `title` | low |
| Quanta Magazine | quanta | https://www.quantamagazine.org/terms-conditions/ | Personal use only; no republishing, public display or storage beyond what law allows. | `none` | high |
| RFI en español | rfi-es | https://www.francemm.com/fr/legal-notice | No reproduction, representation or transfer to another site. | `none` | low |
| Radio Cooperativa | cooperativa | none: only an article page matched | Nothing about reuse. | `title` | low |
| Radio Universidad de Chile | radio-uchile | none: no terms link on home page | Nothing read. | `title` | low |
| Rest of World | rest-of-world | none: no terms link on home page | Nothing read; feed carries a bare copyright line. | `title` | low |
| STAT | stat-news | https://www.statnews.com/terms-conditions/ | Headline and visible paragraphs may be used with a link to the article. | `extract` | low |
| Science News | science-news | none: home page returned 403 | Nothing read. | `title` | low |
| ScienceDaily | sciencedaily | https://www.sciencedaily.com/terms.htm | Feeds free for commercial and non-commercial use; permitted uses not captured; no ads. | `title` | low |
| Scientific American | scientific-american | https://www.scientificamerican.com/page/terms-of-use/ | Personal, non-commercial licence only; no distribution or publication. | `none` | high |
| Semana | semana | none: robots.txt disallows the terms files | Nothing read. | `title` | low |
| SensaCine | sensacine | https://www.sensacine.com/servicios/terminos/ | No reproduction or public communication without consent; no commercial use. Feeds not addressed. | `title` | low |
| Sky News (World) | sky-news-world | none: home page returned 403 | Nothing read; feed says all rights reserved. | `title` | low |
| Sky Sports | sky-sports | https://www.sky.com/help/articles/skycom-terms-and-conditions (no sentences matched) | Nothing captured; feed says all rights reserved. | `title` | low |
| Smithsonian Magazine (Science and Nature) | smithsonian-science | none: si.edu terms returned 403 | The only page read belongs to Salesforce. | `title` | low |
| South China Morning Post | scmp | https://www.scmp.com/terms-conditions | Bars any automated system from accessing, extracting or indexing content, for any purpose. | `none` | high |
| TVLine | tvline | https://www.static.com/terms | Static Media content is for personal, noncommercial use only. Feeds not named. | `none` | high |
| TechCrunch | techcrunch | https://techcrunch.com/terms-of-service/ | Services solely for personal, noncommercial use; no republishing. Separate RSS terms not captured. | `none` | low |
| The Clinic | theclinic | https://legales.theclinic.cl/ (no sentences matched) | Nothing captured. | `title` | low |
| The Conversation (Global) | the-conversation | https://theconversation.com/us/republishing-guidelines | All work published under Creative Commons Attribution/No Derivatives. | `extract` | high |
| The Diplomat | the-diplomat | https://thediplomat.com/terms-of-use/ | Bars commercial bulk aggregation, text mining and AI scraping; non-commercial listing not addressed. | `title` | low |
| The Hollywood Reporter | hollywood-reporter | https://www.pmc.com/terms-of-use | Bars automated tools that copy or aggregate the services, and republishing content. | `none` | high |
| The Independent (World) | independent-world | none: home page returned 429 | Nothing read. | `title` | low |
| The Japan Times | japan-times | none: only section pages fetched | Nothing about reuse. | `title` | low |
| The Register | the-register | none: robots.txt disallows the home page | Nothing read. | `title` | low |
| The Times of Israel | times-of-israel | none: feed and home page returned 403 | Nothing read. | `title` | low |
| The Verge | the-verge | https://www.pmc.com/terms-of-use | PMC terms, linked here: bar automated copying or aggregation and republishing content. | `none` | low |
| UN News | un-news | none: feed and home page returned 404 | Nothing read. | `title` | low |
| Vandal | vandal | https://vandal.elespanol.com/estaticos/copyright | Press-dossier reuse needs authorisation; article pages bar reproduction. Feeds not addressed. | `title` | low |
| Variety | variety | https://www.pmc.com/terms-of-use | Bars automated tools that copy or aggregate the services, and republishing content. | `none` | high |
| Wired | wired | https://www.wired.com/about/rss-feeds/ | Invites adding feeds to your site, yet bars reproducing or caching material without permission. | `title` | low |
| World Health Organization | who-news | https://www.who.int/about/policies/copyright-notice | Extracts for research or private study; other non-commercial reuse unclear. CC covers publications. | `title` | low |
| Xataka | xataka | https://weblogs.webedia.es/condiciones-uso.html | Creative Commons: non-commercial copying and distribution allowed with attribution to the author. | `extract` | high |
| Xataka Ciencia | xataka-ciencia | https://weblogs.webedia.es/condiciones-uso.html | Creative Commons: non-commercial copying and distribution allowed with attribution to the author. | `extract` | high |
| Xinhua (English) | xinhua-english | https://www.xinhuanet.com/company/copyright.htm (no sentences matched) | Nothing captured. | `title` | low |
| bbc-world | bbc-sport, bbc-science, bbc-health | https://www.bbc.co.uk/usingthebbc/terms (no sentences matched) | Same as BBC News: RSS section of the terms not captured. | `title` | low |
| elDiario.es | eldiario-es | https://www.eldiario.es/aviso_legal/ (no sentences matched) | Nothing captured about reuse. | `title` | low |
| elpais | el-pais-ciencia, el-pais-salud | none: elpais.com returned 403 | Nothing read. | `title` | low |
| g1 (Globo) | g1 | https://g1.globo.com/institucional/termos-de-uso-do-g1.ghtml (no sentences matched) | Nothing captured. | `title` | low |
| infobae | infobae-deportes | https://www.infobae.com/terminos-y-condiciones/ | Same as Infobae: generic ban on copying or distributing; feeds not addressed. | `title` | low |
| latercera | culto-latercera | https://www.latercera.com/terminos-y-condiciones/ | Matched sentences concern personal data only. | `title` | low |
| npr-news | npr-science, npr-health | https://www.npr.org/about-npr/179876898/terms-of-use | Feed marked personal use; personal sites may show an entire feed, without redistributing it. | `none` | low |
| teleSUR | telesur | none: robots.txt disallows the home page | Nothing read. | `title` | low |
| Ámbito | ambito | https://www.ambito.com/contenidos/rss.html | RSS channels offered so you can include chosen news on your website. | `extract` | low |

## For the owner to read (most consequential first)

"Consequential" means a wrong verdict would publish against the terms, or a large or prominent source is affected. Points marked *unverified* come from the reviewer's general knowledge, not from the collected text.

1. **BBC** (4 feeds, `title`): https://www.bbc.co.uk/usingthebbc/terms-of-use/#15metadataandrssfeeds. The publisher points to this section itself. Does it allow headlines and summaries on another site, and on what conditions?
2. **NPR** (3 feeds, `none`): https://www.npr.org/about-npr/179876898/terms-of-use. Does a filtered, merged, 7-day list served from public files fit "display an entire Content Feed" on a personal site without "redistributing" it? If yes, `extract`; this review says it does not.
3. **El Mundo** (`title`): https://www.elmundo.es/registro/avisolegal.html. Does it bar automated collection, as the same publisher's Marca terms do? If so, `none`.
4. **Europa Press** (`title`): https://www.europapress.es/avisolegal.html. What is "dicho permiso", and does the redistribution ban cover headlines?
5. **Collider and Polygon** (`title`): https://www.valnetinc.com/en/terms-of-use. The terms cover RSS feeds: do they limit them to personal use or bar aggregation? If so, `none`.
6. **Ámbito and Perfil** (`extract`): https://www.ambito.com/contenidos/rss.html (and https://www.ambito.com/contenidos/aviso-legal.html), https://www.perfil.com/paginas-estaticas/canales-rss-aRyGO0y2C3cJ. What conditions come with including the news on your site (credit, commercial use, how long copies may be kept)?
7. **Ars Technica and Wired** (`title`): https://arstechnica.com/rss-feeds/, https://www.wired.com/about/rss-feeds/. Does the Condé Nast ban on caching and reuse reach feed headlines? Read strictly, both are `none`.
8. **STAT** (`extract`): https://www.statnews.com/terms-conditions/. Is the "headline and visible paragraph(s)" permission given to any site, or only for a particular kind of reuse?
9. **ProPublica** (`title`): https://www.propublica.org/article/trump-venezuela-oil-agreement-terms (republish box). Does the ban on aggregator platforms apply to a headline-and-extract list? If not, the CC licence supports `extract`; if it reaches titles, `none`.
10. **Infobae, 20minutos, El Espectador** (`title`): https://www.infobae.com/terminos-y-condiciones/, https://www.20minutos.es/estaticos/aviso-legal-condiciones-generales-servicio.html, https://www.elespectador.com/terminos/terminos-y-condiciones/. Do you accept a title list against a general ban on reproduction (El Espectador's names storage)?
11. **Mundo Deportivo** (`title`): https://www.mundodeportivo.com/. *Unverified:* same group as La Vanguardia, marked `none`. Do its legal notice's terms match?
12. **Agência Pública and The Conversation** (`extract`): https://apublica.org/republish-our-stories/, https://theconversation.com/us/republishing-guidelines. Do the republication rules bar systematic or partial reuse (a cut extract under ND)?
13. **Webedia sites** (6 outlets, `extract`): https://weblogs.webedia.es/aviso-legal.html. Does the legal notice restrict what the Creative Commons clause on https://weblogs.webedia.es/condiciones-uso.html grants?
14. **Agência Brasil and Mongabay** (`none`): https://agenciabrasil.ebc.com.br/, https://mongabay.com/terms/. *Unverified:* both are believed to offer Creative Commons republication. If their own pages say so, the verdict can become `extract`.
15. **El País group** (El País, its science and health feeds, Cinco Días, AS; `title`, site refused the script): https://elpais.com/. Read the legal notice in a browser: does it limit RSS to personal use or bar aggregation? If so, `none`.

Also worth a look when there is time: TechCrunch's RSS terms (https://techcrunch.com/rss-terms-of-use/), which may be more generous than the general terms; The Verge's terms (the script reached PMC's); ScienceDaily (https://www.sciencedaily.com/terms.htm), which may support `extract`.

## Timeline drafts: a second use (added 2026-12-30)

The verdicts above answer whether a public site may list titles or extracts. The drafts job is another use: it reads the feeds, groups them
with a local embedding model, and sends **headlines** (never extracts) to the configured LLM provider. Nothing of a feed is stored.

- The Diplomat's terms, as summarised above, bar text mining and AI scraping: the job does not read it (`NO_MODEL` in `backend/now/affairs.py`).
- No other row records an AI bar. The review only read the sentences that matched its search, so that is not proof there is none.
- **Wikipedia API and current events portal: their terms have not been read** (the hosts did not resolve from the review session). The job
  names itself and this repository in its User-Agent, asks one request at a time, at least 1 s apart (6 s for the portal), does not retry,
  and stops on a 429. Text written from an article is marked CC BY-SA 4.0 and links the revision read. Check the User-Agent policy, API
  etiquette and attribution rules before publishing the first draft.
