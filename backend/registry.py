from . import db
# Candidates are not represented as verified or usable feeds. No guessed API endpoints.
CATALOG='''
Central Bank of Iran|cbi.ir|iran
Statistical Center of Iran|amar.org.ir|iran
Securities and Exchange Organization|seo.ir|stock
Codal|codal.ir|stock
Tehran Securities Exchange Technology Management|tsetmc.com|stock
Tehran Stock Exchange|tse.ir|stock
Iran Fara Bourse|ifb.ir|stock
Iran Mercantile Exchange|ime.co.ir|stock
Iran Energy Exchange|irenex.ir|energy
Iran Customs Administration|irica.ir|trade
Ministry of Economic Affairs and Finance|mefa.ir|budget
Iran Parliament Research Center|rc.majlis.ir|budget
Plan and Budget Organization|mporg.ir|budget
Iran Chamber of Commerce|iccima.ir|trade
Trade Promotion Organization of Iran|tpo.ir|trade
Ministry of Industry Mine and Trade|mimt.gov.ir|trade
Ministry of Oil|mop.ir|energy
National Iranian Oil Company|nioc.ir|energy
Ministry of Roads and Urban Development|mrud.ir|real-estate
Ministry of Cooperatives Labour and Social Welfare|mcls.gov.ir|iran
Iran National Tax Administration|intamedia.ir|budget
Iran National Standards Organization|inso.gov.ir|trade
Iran Insurance Central|centinsur.ir|banking
Iran Deposit Guarantee Fund|idgf.ir|banking
IRNA|irna.ir|news
ISNA|isna.ir|news
Mehr News|mehrnews.com|news
Donyaye Eqtesad|donya-e-eqtesad.com|news
Financial Tribune|financialtribune.com|news
Tejarat News|tejaratnews.com|news
World Bank|worldbank.org|global
International Monetary Fund|imf.org|global
OECD|oecd.org|global
Bank for International Settlements|bis.org|banking
World Trade Organization|wto.org|trade
UN Trade and Development|unctad.org|trade
United Nations Statistics Division|unstats.un.org|global
UN Development Programme|undp.org|global
International Labour Organization|ilo.org|global
FAO|fao.org|global
International Energy Agency|iea.org|energy
OPEC|opec.org|energy
US Energy Information Administration|eia.gov|energy
International Renewable Energy Agency|irena.org|energy
European Central Bank|ecb.europa.eu|banking
Eurostat|ec.europa.eu/eurostat|global
European Commission|commission.europa.eu|global
Federal Reserve|federalreserve.gov|banking
Federal Reserve Bank of St Louis FRED|fred.stlouisfed.org|global
Federal Reserve Bank of New York|newyorkfed.org|banking
Federal Reserve Bank of Atlanta|atlantafed.org|global
Federal Reserve Bank of Dallas|dallasfed.org|global
Federal Reserve Bank of Chicago|chicagofed.org|global
Federal Reserve Bank of Philadelphia|philadelphiafed.org|global
Federal Reserve Bank of San Francisco|frbsf.org|global
US Bureau of Labor Statistics|bls.gov|global
US Bureau of Economic Analysis|bea.gov|global
US Census Bureau|census.gov|global
US Treasury|treasury.gov|budget
US Treasury Fiscal Data|fiscaldata.treasury.gov|budget
Congressional Budget Office|cbo.gov|budget
US Securities and Exchange Commission|sec.gov|stock
US Commodity Futures Trading Commission|cftc.gov|stock
US Federal Deposit Insurance Corporation|fdic.gov|banking
US Department of Agriculture|usda.gov|trade
US International Trade Commission|usitc.gov|trade
Bank of England|bankofengland.co.uk|banking
UK Office for National Statistics|ons.gov.uk|global
UK HM Treasury|gov.uk/government/organisations/hm-treasury|budget
UK Office for Budget Responsibility|obr.uk|budget
Bank of Canada|bankofcanada.ca|banking
Statistics Canada|statcan.gc.ca|global
Bank of Japan|boj.or.jp|banking
Statistics Bureau of Japan|stat.go.jp|global
Ministry of Finance Japan|mof.go.jp|budget
Reserve Bank of Australia|rba.gov.au|banking
Australian Bureau of Statistics|abs.gov.au|global
Reserve Bank of New Zealand|rbnz.govt.nz|banking
Stats NZ|stats.govt.nz|global
Swiss National Bank|snb.ch|banking
Swiss Federal Statistical Office|bfs.admin.ch|global
Deutsche Bundesbank|bundesbank.de|banking
Destatis|destatis.de|global
Banque de France|banque-france.fr|banking
INSEE|insee.fr|global
Banca d Italia|bancaditalia.it|banking
Istat|istat.it|global
Banco de Espana|bde.es|banking
INE Spain|ine.es|global
De Nederlandsche Bank|dnb.nl|banking
Statistics Netherlands|cbs.nl|global
Sveriges Riksbank|riksbank.se|banking
Statistics Sweden|scb.se|global
Norges Bank|norges-bank.no|banking
Statistics Norway|ssb.no|global
Danmarks Nationalbank|nationalbanken.dk|banking
Statistics Denmark|dst.dk|global
Central Bank of Republic of Turkiye|tcmb.gov.tr|banking
TurkStat|tuik.gov.tr|global
People's Bank of China|pbc.gov.cn|banking
National Bureau of Statistics China|stats.gov.cn|global
Hong Kong Monetary Authority|hkma.gov.hk|banking
Monetary Authority of Singapore|mas.gov.sg|banking
Singapore Department of Statistics|singstat.gov.sg|global
Reserve Bank of India|rbi.org.in|banking
Ministry of Statistics India|mospi.gov.in|global
Bank of Korea|bok.or.kr|banking
Statistics Korea|kostat.go.kr|global
Saudi Central Bank|sama.gov.sa|banking
Saudi General Authority for Statistics|stats.gov.sa|global
Central Bank of UAE|centralbank.ae|banking
Qatar Central Bank|qcb.gov.qa|banking
Central Bank of Kuwait|cbk.gov.kw|banking
Central Bank of Oman|cbo.gov.om|banking
Central Bank of Bahrain|cbb.gov.bh|banking
Central Bank of Iraq|cbi.iq|banking
Central Bank of Egypt|cbe.org.eg|banking
Central Bank of Brazil|bcb.gov.br|banking
IBGE Brazil|ibge.gov.br|global
Banco de Mexico|banxico.org.mx|banking
INEGI Mexico|inegi.org.mx|global
South African Reserve Bank|resbank.co.za|banking
Statistics South Africa|statssa.gov.za|global
Asian Development Bank|adb.org|global
African Development Bank|afdb.org|global
Inter-American Development Bank|iadb.org|global
European Bank for Reconstruction and Development|ebrd.com|global
Islamic Development Bank|isdb.org|global
World Gold Council|gold.org|gold
London Bullion Market Association|lbma.org.uk|gold
CME Group|cmegroup.com|stock
NASDAQ|nasdaq.com|stock
New York Stock Exchange|nyse.com|stock
London Stock Exchange|londonstockexchange.com|stock
TradingView|tradingview.com|stock
Yahoo Finance|finance.yahoo.com|stock
CoinGecko|coingecko.com|crypto
CoinMarketCap|coinmarketcap.com|crypto
Reuters|reuters.com|news
Associated Press|apnews.com|news
Financial Times|ft.com|news
Bloomberg|bloomberg.com|news
'''
def entries():
 rows=[]
 for i,line in enumerate(CATALOG.strip().splitlines()):
  name,domain,cat=line.split('|'); rows.append(dict(id=f'ref-{i+1:03}',name=name,url='https://'+domain,category=cat,access='unreviewed',status='unverified',credibility='candidate',frequency='daily',keyRequired=None,active=False,cost='unreviewed',rateLimit='unreviewed',terms='Permission and terms must be reviewed before activation',endpoint=None,publicationSchedule='unreviewed',connector=None))
 # Documented connectors, not network-verified in build environment.
 for r in rows:
  if r['name']=='World Bank':r.update(id='world-bank',access='API',connector='worldbank',active=True,status='untested',credibility='official',keyRequired=False,endpoint='https://api.worldbank.org/v2/',cost='public API; dataset-specific terms',rateLimit='not verified',terms='https://www.worldbank.org/en/about/legal/terms-of-use-for-datasets',publicationSchedule='annual indicators; publication varies')
  if r['name']=='European Central Bank':r.update(id='ecb',access='API',connector='ecb',active=True,status='untested',credibility='official',keyRequired=False,endpoint='https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A',cost='public API',rateLimit='not verified',terms='https://www.ecb.europa.eu/home/disclaimer/html/index.en.html',publicationSchedule='business days')
  if r['name']=='CoinGecko':r.update(id='coingecko',access='API',connector='coingecko',active=False,status='key_required',credibility='provider',keyRequired=True,endpoint='https://api.coingecko.com/api/v3/simple/price',cost='demo or paid depending on plan',terms='https://www.coingecko.com/en/api_terms')
  if r['name'] in ('US Energy Information Administration','Federal Reserve Bank of St Louis FRED'):r.update(access='API',keyRequired=True,status='key_required',credibility='official')
 return rows
def seed():
 for r in entries():
  if not db.get('sources',r['id']):db.put('sources',r)
