/* 공항 목록: 코드|도시|공항 이름|나라|영문|다른 이름(검색용, 쉼표로 구분) */
window.AIRPORTS = `
ICN|인천|인천국제공항|한국|Seoul Incheon|서울
GMP|서울|김포국제공항|한국|Seoul Gimpo|김포
PUS|부산|김해국제공항|한국|Busan Gimhae|김해
CJU|제주|제주국제공항|한국|Jeju|
TAE|대구|대구국제공항|한국|Daegu|
CJJ|청주|청주국제공항|한국|Cheongju|
MWX|무안|무안국제공항|한국|Muan|광주,목포
KWJ|광주|광주공항|한국|Gwangju|
YNY|양양|양양국제공항|한국|Yangyang|강릉,속초
RSU|여수|여수공항|한국|Yeosu|
USN|울산|울산공항|한국|Ulsan|
NRT|도쿄|나리타 국제공항|일본|Tokyo Narita|나리타
HND|도쿄|하네다 공항|일본|Tokyo Haneda|하네다
KIX|오사카|간사이 국제공항|일본|Osaka Kansai|간사이,교토,나라
ITM|오사카|이타미 공항|일본|Osaka Itami|이타미
UKB|고베|고베 공항|일본|Kobe|
FUK|후쿠오카|후쿠오카 공항|일본|Fukuoka|하카타
KKJ|기타큐슈|기타큐슈 공항|일본|Kitakyushu|
OKA|오키나와|나하 공항|일본|Okinawa Naha|나하
ISG|이시가키|이시가키 공항|일본|Ishigaki|오키나와
SHI|미야코지마|시모지시마 공항|일본|Miyakojima Shimojishima|오키나와,미야코
CTS|삿포로|신치토세 공항|일본|Sapporo New Chitose|홋카이도,치토세
HKD|하코다테|하코다테 공항|일본|Hakodate|홋카이도
AKJ|아사히카와|아사히카와 공항|일본|Asahikawa|홋카이도
NGO|나고야|주부 국제공항|일본|Nagoya Chubu|주부
KOJ|가고시마|가고시마 공항|일본|Kagoshima|
KMJ|구마모토|구마모토 공항|일본|Kumamoto|
OIT|오이타|오이타 공항|일본|Oita|벳푸,유후인
NGS|나가사키|나가사키 공항|일본|Nagasaki|
HSG|사가|사가 공항|일본|Saga|
KMI|미야자키|미야자키 공항|일본|Miyazaki|
HIJ|히로시마|히로시마 공항|일본|Hiroshima|
OKJ|오카야마|오카야마 공항|일본|Okayama|
TAK|다카마쓰|다카마쓰 공항|일본|Takamatsu|
MYJ|마쓰야마|마쓰야마 공항|일본|Matsuyama|
YGJ|요나고|요나고 공항|일본|Yonago|돗토리
UBJ|우베|야마구치우베 공항|일본|Ube Yamaguchi|야마구치
SDJ|센다이|센다이 공항|일본|Sendai|
KIJ|니가타|니가타 공항|일본|Niigata|
TOY|도야마|도야마 공항|일본|Toyama|
KMQ|고마쓰|고마쓰 공항|일본|Komatsu|가나자와
AOJ|아오모리|아오모리 공항|일본|Aomori|
FSZ|시즈오카|시즈오카 공항|일본|Shizuoka|
IBR|이바라키|이바라키 공항|일본|Ibaraki|
PEK|베이징|서우두 국제공항|중국|Beijing Capital|북경
PKX|베이징|다싱 국제공항|중국|Beijing Daxing|북경
PVG|상하이|푸둥 국제공항|중국|Shanghai Pudong|상해
SHA|상하이|훙차오 국제공항|중국|Shanghai Hongqiao|상해
TAO|칭다오|자오둥 국제공항|중국|Qingdao|청도
DLC|다롄|저우수이쯔 국제공항|중국|Dalian|대련
SHE|선양|타오셴 국제공항|중국|Shenyang|심양
YNJ|옌지|옌지 차오양촨 국제공항|중국|Yanji|연길,백두산
TSN|톈진|빈하이 국제공항|중국|Tianjin|천진
YNT|옌타이|펑라이 국제공항|중국|Yantai|연태
WEH|웨이하이|웨이하이 국제공항|중국|Weihai|위해
HRB|하얼빈|타이핑 국제공항|중국|Harbin|
CGQ|창춘|룽자 국제공항|중국|Changchun|장춘
CAN|광저우|바이윈 국제공항|중국|Guangzhou|광주(중국)
SZX|선전|바오안 국제공항|중국|Shenzhen|심천
XMN|샤먼|가오치 국제공항|중국|Xiamen|하문
HGH|항저우|샤오산 국제공항|중국|Hangzhou|항주
NKG|난징|루커우 국제공항|중국|Nanjing|남경
CTU|청두|솽류 국제공항|중국|Chengdu Shuangliu|성도
TFU|청두|톈푸 국제공항|중국|Chengdu Tianfu|성도
CKG|충칭|장베이 국제공항|중국|Chongqing|중경
XIY|시안|셴양 국제공항|중국|Xi'an|서안
KMG|쿤밍|창수이 국제공항|중국|Kunming|곤명
DYG|장자제|허화 국제공항|중국|Zhangjiajie|장가계
KWL|구이린|량장 국제공항|중국|Guilin|계림
SYX|싼야|펑황 국제공항|중국|Sanya|하이난
HAK|하이커우|메이란 국제공항|중국|Haikou|하이난
HKG|홍콩|홍콩 국제공항|홍콩|Hong Kong|
MFM|마카오|마카오 국제공항|마카오|Macau|
TPE|타이베이|타오위안 국제공항|대만|Taipei Taoyuan|대만,타오위안
TSA|타이베이|쑹산 공항|대만|Taipei Songshan|대만,송산
KHH|가오슝|가오슝 국제공항|대만|Kaohsiung|대만
RMQ|타이중|타이중 국제공항|대만|Taichung|대만
UBN|울란바토르|칭기즈칸 국제공항|몽골|Ulaanbaatar|몽골
BKK|방콕|수완나품 국제공항|태국|Bangkok Suvarnabhumi|수완나품
DMK|방콕|돈므앙 국제공항|태국|Bangkok Don Mueang|돈므앙
HKT|푸껫|푸껫 국제공항|태국|Phuket|푸켓
CNX|치앙마이|치앙마이 국제공항|태국|Chiang Mai|
KBV|끄라비|끄라비 국제공항|태국|Krabi|크라비
USM|코사무이|사무이 공항|태국|Koh Samui|사무이
SGN|호찌민|떤선녓 국제공항|베트남|Ho Chi Minh City|호치민,사이공
HAN|하노이|노이바이 국제공항|베트남|Hanoi|
DAD|다낭|다낭 국제공항|베트남|Da Nang|호이안
CXR|나트랑|깜라인 국제공항|베트남|Nha Trang Cam Ranh|냐짱,깜란
PQC|푸꾸옥|푸꾸옥 국제공항|베트남|Phu Quoc|
DLI|달랏|리엔크엉 공항|베트남|Da Lat|
HPH|하이퐁|깟비 국제공항|베트남|Hai Phong|하롱베이
MNL|마닐라|니노이 아키노 국제공항|필리핀|Manila|
CEB|세부|막탄 세부 국제공항|필리핀|Cebu|막탄
CRK|클락|클락 국제공항|필리핀|Clark|앙헬레스
MPH|보라카이|카티클란 공항|필리핀|Boracay Caticlan|카티클란
KLO|칼리보|칼리보 국제공항|필리핀|Kalibo|보라카이
TAG|보홀|팡라오 국제공항|필리핀|Bohol Panglao|팡라오
SIN|싱가포르|창이 국제공항|싱가포르|Singapore Changi|창이
KUL|쿠알라룸푸르|쿠알라룸푸르 국제공항|말레이시아|Kuala Lumpur|
BKI|코타키나발루|코타키나발루 국제공항|말레이시아|Kota Kinabalu|
PEN|페낭|페낭 국제공항|말레이시아|Penang|
LGK|랑카위|랑카위 국제공항|말레이시아|Langkawi|
DPS|발리|응우라라이 국제공항|인도네시아|Bali Denpasar|덴파사르
CGK|자카르타|수카르노하타 국제공항|인도네시아|Jakarta|
SAI|시엠립|시엠립 앙코르 국제공항|캄보디아|Siem Reap Angkor|앙코르와트
VTE|비엔티안|왓따이 국제공항|라오스|Vientiane|라오스
LPQ|루앙프라방|루앙프라방 국제공항|라오스|Luang Prabang|라오스
RGN|양곤|양곤 국제공항|미얀마|Yangon|
KTM|카트만두|트리부반 국제공항|네팔|Kathmandu|
DEL|델리|인디라 간디 국제공항|인도|Delhi|뉴델리
BOM|뭄바이|차트라파티 시바지 국제공항|인도|Mumbai|
MLE|몰디브|벨라나 국제공항|몰디브|Maldives Male|말레
GUM|괌|괌 국제공항|미국|Guam|
SPN|사이판|사이판 국제공항|미국|Saipan|
ROR|팔라우|팔라우 국제공항|팔라우|Palau Koror|
SYD|시드니|시드니 공항|호주|Sydney|
MEL|멜버른|멜버른 공항|호주|Melbourne|
BNE|브리즈번|브리즈번 공항|호주|Brisbane|
OOL|골드코스트|골드코스트 공항|호주|Gold Coast|
CNS|케언스|케언스 공항|호주|Cairns|
AKL|오클랜드|오클랜드 공항|뉴질랜드|Auckland|
NAN|피지|난디 국제공항|피지|Fiji Nadi|난디
HNL|호놀룰루|대니얼 K. 이노우에 국제공항|미국|Honolulu|하와이,와이키키
LAX|로스앤젤레스|로스앤젤레스 국제공항|미국|Los Angeles|LA,엘에이
SFO|샌프란시스코|샌프란시스코 국제공항|미국|San Francisco|
SEA|시애틀|시애틀 타코마 국제공항|미국|Seattle|
LAS|라스베이거스|해리 리드 국제공항|미국|Las Vegas|
JFK|뉴욕|존 F. 케네디 국제공항|미국|New York JFK|
EWR|뉴욕|뉴어크 리버티 국제공항|미국|New York Newark|뉴어크
ORD|시카고|오헤어 국제공항|미국|Chicago O'Hare|
ATL|애틀랜타|하츠필드 잭슨 국제공항|미국|Atlanta|
DFW|댈러스|댈러스 포트워스 국제공항|미국|Dallas Fort Worth|
IAD|워싱턴|덜레스 국제공항|미국|Washington Dulles|워싱턴DC
BOS|보스턴|로건 국제공항|미국|Boston|
YVR|밴쿠버|밴쿠버 국제공항|캐나다|Vancouver|
YYZ|토론토|피어슨 국제공항|캐나다|Toronto|
CUN|칸쿤|칸쿤 국제공항|멕시코|Cancun|
MEX|멕시코시티|베니토 후아레스 국제공항|멕시코|Mexico City|
LHR|런던|히스로 공항|영국|London Heathrow|히드로
CDG|파리|샤를 드골 공항|프랑스|Paris Charles de Gaulle|
FRA|프랑크푸르트|프랑크푸르트 공항|독일|Frankfurt|
MUC|뮌헨|뮌헨 공항|독일|Munich|
AMS|암스테르담|스히폴 공항|네덜란드|Amsterdam Schiphol|
FCO|로마|피우미치노 공항|이탈리아|Rome Fiumicino|
MXP|밀라노|말펜사 공항|이탈리아|Milan Malpensa|
VCE|베네치아|마르코 폴로 공항|이탈리아|Venice|베니스
BCN|바르셀로나|엘프라트 공항|스페인|Barcelona|
MAD|마드리드|바라하스 공항|스페인|Madrid|
LIS|리스본|리스본 공항|포르투갈|Lisbon|
ZRH|취리히|취리히 공항|스위스|Zurich|스위스
VIE|빈|빈 국제공항|오스트리아|Vienna|비엔나
PRG|프라하|바츨라프 하벨 공항|체코|Prague|
BUD|부다페스트|부다페스트 공항|헝가리|Budapest|
ZAG|자그레브|자그레브 공항|크로아티아|Zagreb|크로아티아
WAW|바르샤바|쇼팽 공항|폴란드|Warsaw|
HEL|헬싱키|헬싱키 반타 공항|핀란드|Helsinki|
CPH|코펜하겐|코펜하겐 공항|덴마크|Copenhagen|
ATH|아테네|아테네 국제공항|그리스|Athens|
IST|이스탄불|이스탄불 공항|튀르키예|Istanbul|터키
DXB|두바이|두바이 국제공항|아랍에미리트|Dubai|
AUH|아부다비|자이드 국제공항|아랍에미리트|Abu Dhabi|
DOH|도하|하마드 국제공항|카타르|Doha|
TAS|타슈켄트|타슈켄트 국제공항|우즈베키스탄|Tashkent|
ALA|알마티|알마티 국제공항|카자흐스탄|Almaty|
VVO|블라디보스토크|블라디보스토크 국제공항|러시아|Vladivostok|
`.trim().split("\n").map(l => {
  const [code, city, name, country, en, alias] = l.split("|");
  return { code, city, name, country, en, alias: alias || "" };
});
