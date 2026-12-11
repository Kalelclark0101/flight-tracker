# 항공권 가격 추적

여러 노선 세트(출발지·도착지·출발 기간·여행일수)의 항공권 가격을 매일 모아 누적 추이와 최저가 사이트를 보여줍니다.
데이터는 SerpApi의 Google Flights API에서 가져옵니다.

## 바로 보기 (샘플 데이터)
```bash
python3 collector.py --sample   # 샘플 데이터 생성
python3 server.py               # http://localhost:8000 접속
```
추가로 설치할 것은 없습니다. Python 3.9 이상만 있으면 되고 외부 라이브러리는 쓰지 않습니다.

## 실제 가격 수집
1. https://serpapi.com 에 가입하고 API 키를 복사합니다. 무료 플랜은 월 250회입니다.
2. 실행:
   ```bash
   export SERPAPI_KEY=발급받은키
   python3 collector.py --dry-run   # 오늘 조회할 날짜와 예상 호출 수 확인
   python3 collector.py             # 실제 수집 (첫 실제 수집 때 샘플 데이터는 지워짐)
   ```
   또는 웹 화면의 "지금 실제 수집" 버튼을 누릅니다. 이때는 서버를 실행하기 전에 키를 export 해 두어야 합니다.

## 세트 설정 (routes.json)
웹 화면 아래쪽 "노선 세트 설정"에서 추가·수정·삭제하고 저장합니다. 공항 코드는 IATA 3자리를 씁니다(ICN, KIX, NRT, DAD …).

| settings 항목 | 의미 |
|---|---|
| dates_per_set | 세트마다 하루에 조회할 출발일 수. 매일 범위 안에서 날짜를 바꿔 가며 조회해서 시간이 지나면 기간 전체가 채워집니다 |
| fetch_booking / booking_every_days | 사이트별 가격 조회 여부와 주기(일). 왕복은 1회에 2번 호출합니다 |
| monthly_quota | 이번 달 사용량이 이 값을 넘을 것 같으면 수집을 멈춥니다 |

무료 250회 기준으로 세트 3개, dates_per_set 1, booking_every_days 3이면 월 약 150회를 씁니다. 화면에 예상 사용량이 표시됩니다.

## 친구들과 함께 쓰기 (각자 내 세트)
- 친구들에게는 앱 주소(`https://<계정>.github.io/flight-tracker/`)만 보내면 됩니다. 처음 열면 `routes.json`의 세트와 목표가가 기본으로 들어갑니다.
- 그다음부터 세트는 **사람마다 따로**입니다. 세트 추가·수정·삭제, 목표가 모두 저장만 누르면 바로 반영되고, 다른 사람 화면에는 영향을 주지 않습니다.
- 한 사람당 세트는 5개까지입니다. 새로 만든 세트는 다음 날 아침 수집부터 가격이 쌓입니다.
- 같은 노선·날짜·좌석·인원 세트는 여러 사람이 만들어도 한 번만 조회합니다.
- 각자의 세트는 Cloudflare Worker(`worker/worker.js`)에 기기 코드로 저장됩니다. 다른 기기에서 같은 세트를 쓰려면 설정 → '내 기기 코드'를 복사해 그 기기에 넣으면 됩니다.
- SerpApi 무료 플랜(월 250회)은 모두가 나눠 씁니다. 서로 다른 세트가 5개를 넘으면 날마다 돌아가며 조회하므로 세트마다 며칠에 한 번씩 모입니다. 매일 모으려면 SerpApi 유료 플랜을 쓰세요.

## 목표가 알림 (휴대폰)
설정 → **휴대폰 알림** → **알림 받기**를 누르고 허용하면 끝입니다. '테스트 알림'으로 바로 확인할 수 있습니다.
- 안드로이드: 크롬·삼성 인터넷에서 바로 됩니다 (앱으로 설치하면 더 좋습니다).
- 아이폰·아이패드: iOS 16.4 이상에서, 먼저 **홈 화면에 추가**한 뒤 홈 화면 앱을 열어 켜야 합니다.
- 삼성 인터넷으로 설치한 앱은 앱 안에서 허용 창이 뜨지 않습니다. **삼성 인터넷 브라우저 탭**에서 주소를 열고, 사이트 알림 → 허용 또는 차단된 사이트 → '웹사이트 알림 자동 차단'을 끈 뒤 '알림 받기'를 누르세요. 한 번 허용하면 앱에서도 알림이 옵니다.

매일 아침 수집이 끝나면 GitHub Actions가 서버로 가격을 보내고, 서버가 각자의 목표가와 비교해 알림을 보냅니다.
같은 알림이 매일 반복되지 않도록, 목표가 위에서 아래로 내려온 날이나 지난 알림보다 3% 넘게 더 싸졌을 때만 보냅니다.

## 앱으로 설치
GitHub Pages 주소를 휴대폰에서 열고 다음처럼 설치합니다.
- 안드로이드 크롬: 메뉴(⋮) → **앱 설치**(또는 **홈 화면에 추가**). 설정 화면의 '설치하기' 버튼을 눌러도 됩니다.
- 아이폰 Safari: 공유 버튼 → **홈 화면에 추가**

## 디자인
`웹앱 디자인 가이드 1 — 코랄`을 따릅니다. 라벤더 화이트 바탕에 흰 카드를 쓰고, 강조색은 코랄 하나만 씁니다.
글꼴(Outfit, Pretendard), 아이콘(lucide), 차트(Chart.js)는 모두 `vendor/` 폴더에 들어 있어서 외부 CDN 없이 동작합니다.

## GitHub에 올리고 매일 자동 수집하기
1. **저장소 만들기**: github.com 로그인 → 오른쪽 위 `+` → New repository
   → 이름(예: `flight-tracker`) 입력 → Public 선택(무료 GitHub Pages는 Public 저장소에서만 됨) → Create repository
2. **파일 올리기** (둘 중 하나)
   - 웹에서: 저장소 화면의 "uploading an existing file" 링크를 누르고, 압축을 푼 `flight-tracker` 폴더 **안의** 파일과 폴더를 끌어다 놓기 → Commit changes.
     한 번에 100개까지만 올라가므로 `vendor` 폴더는 따로 한 번 더 올립니다.
   - 터미널에서:
     ```bash
     cd flight-tracker
     git init && git add . && git commit -m "처음 올림"
     git branch -M main
     git remote add origin https://github.com/<계정>/flight-tracker.git
     git push -u origin main
     ```
   - `.github` 폴더가 올라갔는지 꼭 확인하세요. Mac Finder에서는 숨김 폴더라 `Cmd + Shift + .`을 눌러야 보입니다.
3. **API 키 등록**: Settings → Secrets and variables → Actions → New repository secret → 이름 `SERPAPI_KEY`, 값에 키 붙여넣기
4. **쓰기 권한 주기**: Settings → Actions → General → Workflow permissions → "Read and write permissions" → Save
5. **웹 공개**: Settings → Pages → Source "Deploy from a branch" → Branch `main`, `/(root)` → Save
   → 몇 분 뒤 `https://<계정>.github.io/flight-tracker/` 주소로 열립니다.
6. **처음 한 번 실행**: Actions 탭 → "매일 항공권 가격 수집" → Run workflow
   → 초록 체크가 뜨면 성공입니다. 그 뒤로는 매일 한국시간 오전 6시쯤 자동으로 실행됩니다.

GitHub Pages 화면에서 세트를 저장하면 routes.json 파일이 내려받아집니다.
저장소의 routes.json을 연 뒤 연필 아이콘으로 내용을 바꾸거나, 파일을 다시 올리면 다음 수집부터 반영됩니다.
Pages 주소는 누구나 볼 수 있지만, API 키는 Secret에만 있어서 노출되지 않습니다.
