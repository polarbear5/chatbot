import json
import requests
import streamlit as st

st.set_page_config(page_title="학생 진로·학업 상담", page_icon="📚")
st.title("학생 진로·학업 상담")
st.info(
    "대화는 현재 접속 중에만 유지됩니다. 질문은 답변 생성을 위해 OpenRouter로 전송됩니다. "
    "이름, 학번, 학교명 등 개인정보는 입력하지 마세요."
)

try:
    openrouter = st.secrets["openrouter"]
    api_key = openrouter["api_key"]
except (FileNotFoundError, KeyError):
    st.error("OpenRouter 키를 Streamlit Cloud의 앱 설정 → Secrets에 추가해 주세요.")
    st.stop()
model = openrouter.get("model", "openrouter/free")

consent = st.checkbox("질문을 OpenRouter로 전송하는 데 동의합니다.")

if "messages" not in st.session_state:
    st.session_state.messages = [
        {"role": "assistant", "content": "안녕하세요! 진로나 학업에 관해 무엇이 궁금하신가요?"}
    ]

if st.button("대화 지우기"):
    st.session_state.messages.clear()
    st.rerun()

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

prompt = st.chat_input("질문을 입력하세요")
if prompt:
    if not consent:
        st.warning("먼저 OpenRouter 전송 동의에 체크해 주세요.")
        st.stop()

    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    api_messages = [
        {
            "role": "system",
            "content": "너는 학생에게 진로와 학업을 친절하고 구체적으로 상담하는 교사야. 한국어로 답해.",
        },
        *st.session_state.messages[1:][-12:],
    ]

    with st.chat_message("assistant"):
        try:
            with requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": api_messages,
                    "stream": True,
                },
                stream=True,
                timeout=(15, 180),
            ) as response:
                if not response.ok:
                    raise RuntimeError(
                        f"OpenRouter 오류 ({response.status_code}): {response.text[:300]}"
                    )

                def answer_stream():
                    for line in response.iter_lines():
                        if not line or not line.startswith(b"data:"):
                            continue
                        data = line[5:].strip()
                        if data == b"[DONE]":
                            break
                        try:
                            content = json.loads(data)["choices"][0]["delta"].get("content")
                        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as error:
                            raise RuntimeError("OpenRouter 응답 형식이 올바르지 않습니다.") from error
                        if isinstance(content, str):
                            yield content

                answer = st.write_stream(answer_stream())
            st.session_state.messages.append({"role": "assistant", "content": answer})
        except (requests.RequestException, RuntimeError) as error:
            st.error(f"답변을 가져오지 못했습니다: {error}")
