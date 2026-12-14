INDEX = {'^GSPC':'标普500','^IXIC':'纳斯达克综合','^DJI':'道琼斯工业','^RUT':'罗素2000'}
SECTOR = {'XLK':'科技','XLF':'金融','XLE':'能源','XLV':'医疗','XLI':'工业','XLC':'通信服务','XLY':'可选消费','XLP':'必选消费','XLU':'公用事业','XLRE':'房地产','XLB':'原材料'}
STYLE = {'SPY':'标普500 ETF','QQQ':'纳指100 ETF','IWM':'小盘','RSP':'等权标普500','VUG':'成长','VTV':'价值','MTUM':'动量','QUAL':'质量','USMV':'低波动','SCHD':'高股息','DIA':'道指 ETF'}
THEME = {'SMH':'半导体','BOTZ':'机器人与AI','URA':'铀矿与核能','CIBR':'网络安全','XBI':'生物科技','ARKQ':'自主技术','IBIT':'比特币现货 ETF'}
MACRO = {'^VIX':('VIX 恐慌指数','点'),'DX-Y.NYB':('美元指数','点'),'GLD':('黄金 ETF','美元'),'USO':('原油 ETF','美元'),'DGS2':('2年期美债收益率','%'),'DGS10':('10年期美债收益率','%'),'BAMLH0A0HYM2':('高收益债信用利差','百分点')}
WEIGHTS = {'advance':0.20,'above50':0.20,'highlow':0.15,'vix':0.20,'momentum':0.15,'credit':0.10}
FACTOR_LABELS = {'advance':'上涨股票占比','above50':'站上50日均线占比','highlow':'52周新高减新低占比','vix':'VIX（反向）','momentum':'SPY 20日收益','credit':'高收益债利差（反向）'}
MIN_COVERAGE = .90
MIN_FACTOR_WEIGHT = .80
REFERENCE = list(dict.fromkeys([*INDEX,*SECTOR,*STYLE,*THEME,'^VIX','DX-Y.NYB','GLD','USO']))

# ETF proxies, not pure-play classifications. Curated watchlists may overlap.
THEME.update({'AIQ':'人工智能','QTUM':'量子计算与先进计算','UFO':'商业航天','NLR':'核能与铀','IGV':'软件与云服务','HACK':'网络安全（补充）','LIT':'锂电与储能','DRIV':'智能汽车','ARKK':'创新科技'})
THEME_MEMBERS = {
 'SMH':'NVDA AMD AVGO TSM ASML MU AMAT LRCX QCOM INTC', 'BOTZ':'NVDA ABB ISRG TER SYM',
 'URA':'CCJ UEC UUUU DNN LEU', 'CIBR':'CRWD PANW FTNT ZS OKTA', 'XBI':'MRNA BIIB GILD REGN VRTX',
 'ARKQ':'TSLA RKLB AVAV KTOS', 'IBIT':'COIN MSTR MARA RIOT CLSK', 'AIQ':'NVDA MSFT GOOGL AMZN META PLTR AMD',
 'QTUM':'IONQ RGTI QBTS QUBT IBM', 'UFO':'RKLB ASTS LUNR RDW IRDM', 'NLR':'CEG VST CCJ LEU BWXT SMR OKLO',
 'IGV':'MSFT CRM NOW ORCL ADBE SNOW', 'HACK':'CRWD PANW FTNT ZS OKTA', 'LIT':'ALB SQM TSLA',
 'DRIV':'TSLA GM F NVDA QCOM', 'ARKK':'TSLA COIN PLTR ROKU'}
THEME_MEMBERS = {k:v.split() for k,v in THEME_MEMBERS.items()}
REFERENCE = list(dict.fromkeys([*REFERENCE,*THEME,*[t for members in THEME_MEMBERS.values() for t in members]]))
