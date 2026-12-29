# 목동 테니스장 예약현황 웹

목동테니스장 18개 코트(실외·실내·레슨)의 일별·코트별 실시간 예약 현황판입니다.

## 실행 방법 (로컬)
```bash
pip install -r requirements.txt
python app.py
```

## Railway 배포
1. 이 폴더를 GitHub 저장소에 올립니다.
2. Railway에서 **New Project → Deploy from GitHub repo**로 저장소를 선택합니다.
3. 자동으로 `railway.json` / `Procfile`을 감지해 배포되고 공개 URL(`https://*.up.railway.app`)이 발급됩니다.
