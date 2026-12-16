# crema-dashboard

크레마 카르타 플러스 대시보드 이미지를 매일 아침 자동으로 만들어
고정 주소에 올리는 저장소입니다. 승인 탭 없이 GitHub Actions가 돕니다.
API 키나 가입, GitHub Secret이 필요 없습니다.

- 고정 주소 (크레마 앱이 보는 곳):
  https://raw.githubusercontent.com/newzin5356/crema-dashboard/main/dashboard.png.b64
  (이미지를 base64 텍스트로 저장하고 앱이 디코딩합니다)
- 실행 시각: 매일 06:40 KST (GitHub 사정에 따라 몇 분 늦을 수 있음).
  수동 실행은 Actions 탭 → `daily dashboard` → Run workflow.
- 날씨: [Open-Meteo](https://open-meteo.com) 예보 (창원·거제).
  개인 사용 무료, 키 없음. AccuWeather와 기온·비 시간대가 조금 다를 수 있어,
  며칠간 실제 날씨와 비 오는 시간대를 비교해 보기로 했습니다.
- 뉴스: 연합뉴스 RSS, 환율: 네이버 하나은행 고시
  원·달러(1달러)·원·엔(100엔, 전일 대비), 세레브라스(CBRS) 미국 종가
  (Nasdaq historical, 휴일이면 마지막 거래일 날짜 유지),
  한 문장: `quotes.json`에서 날짜 순환.
- 생성에 실패하면 아무것도 커밋하지 않으므로 마지막 이미지가 그대로 남습니다.
  환율 조회만 실패하면 `data/fx.json`의 마지막 고시값과 기준일을 쓰고,
  세레브라스 조회 실패 시 `data/stock.json`의 마지막 값을 쓰며,
  그것도 없으면 그 줄만 생략합니다.
- `data/YYYY-MM-DD.json`에 그날 대시보드 내용과 시간별 비 예보를 남겨,
  실제 날씨와 비 오는 시간대를 비교할 수 있습니다.

## 로컬 테스트

```sh
python3 tests/test_generate.py
python3 generate.py --fixture tests/openmeteo_fixture.json
```

뉴스·환율은 실제로 가져오고, 날씨는 픽스처로 렌더링합니다.

날씨 데이터: [Open-Meteo](https://open-meteo.com) (CC BY 4.0).
