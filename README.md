# 학생 상담 챗봇

Streamlit과 OpenRouter 무료 모델(`openrouter/free`)을 사용하는 앱입니다. 학생 정보나 대화기록은 저장하지 않습니다.

## 배포

1. 코드를 GitHub에 올립니다.
2. Streamlit Cloud에서 저장소를 연결하고 Main file path를 `app.py`로 지정합니다.
3. 앱의 **Settings → Secrets**에 OpenRouter 키를 등록합니다.

```toml
[openrouter]
api_key = "OpenRouter_API_키"
model = "openrouter/free"
```

API 키는 Streamlit Cloud에만 저장하고 GitHub에는 올리지 마세요. 상담 내용은 OpenRouter로 전송되므로 개인정보를 입력하지 마세요.
