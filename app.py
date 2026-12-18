import hmac
import json
from datetime import datetime, timezone

import httpx
import requests
import streamlit as st
from postgrest.exceptions import APIError
from supabase import Client, create_client


WELCOME = "안녕하세요! 진로나 학업에 관해 무엇이 궁금하신가요?"
PROFILE_FIELDS = (
    "class_name",
    "name",
    "desired_major",
    "strengths",
    "keywords",
    "concern",
)


@st.cache_resource
def get_supabase(url: str, key: str) -> Client:
    return create_client(url, key)


def stream_answer(api_key: str, model: str, messages: list[dict[str, str]]):
    with requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={"model": model, "messages": messages, "stream": True},
        stream=True,
        timeout=(15, 180),
    ) as response:
        if not response.ok:
            raise RuntimeError(
                f"OpenRouter 오류 ({response.status_code}): {response.text[:300]}"
            )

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


def supabase_error_message(error: APIError | httpx.HTTPError) -> str:
    if isinstance(error, APIError) and error.code == "42501":
        return (
            "Supabase 권한 오류(42501)입니다. Streamlit Cloud Secrets의 "
            "[supabase] service_role_key가 서버용 service_role/secret 키인지, "
            "Project URL이 같은 프로젝트를 가리키는지 확인하세요. "
            "supabase_schema.sql을 적용했는지도 확인하고, anon 역할에 권한을 부여하지 마세요. "
            f"원본 오류: {error}"
        )
    return str(error)


st.set_page_config(page_title="학생 진로·학업 상담", page_icon="📚")
st.title("학생 진로·학업 상담")

try:
    openrouter = st.secrets["openrouter"]
    supabase_settings = st.secrets["supabase"]
    app_settings = st.secrets["app"]
    api_key = openrouter["api_key"]
    supabase_url = supabase_settings["url"]
    service_role_key = supabase_settings["service_role_key"]
    teacher_password = app_settings["teacher_password"]
except (FileNotFoundError, KeyError):
    st.error("Streamlit Cloud Secrets에 OpenRouter, Supabase, 교사 비밀번호 설정을 추가해 주세요.")
    st.stop()

model = openrouter.get("model", "openrouter/free")
if not all(
    isinstance(value, str) and value.strip()
    for value in (api_key, supabase_url, service_role_key, teacher_password)
):
    st.error("Streamlit Cloud Secrets의 필수 값이 비어 있습니다.")
    st.stop()

if not st.session_state.get("teacher_authenticated", False):
    with st.form("teacher_login"):
        entered_password = st.text_input("교사 비밀번호", type="password")
        login = st.form_submit_button("로그인")
    if login:
        if hmac.compare_digest(
            entered_password.encode("utf-8"), teacher_password.encode("utf-8")
        ):
            st.session_state.teacher_authenticated = True
            st.rerun()
        st.error("비밀번호가 올바르지 않습니다.")
    st.stop()

client = get_supabase(supabase_url, service_role_key)

if "active_student_id" not in st.session_state:
    st.session_state.active_student_id = ""
if "profile_saved" not in st.session_state:
    st.session_state.profile_saved = False
if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "assistant", "content": WELCOME}]
for field in PROFILE_FIELDS:
    st.session_state.setdefault(f"profile_{field}", "")

with st.sidebar:
    st.subheader("학생 정보")
    with st.form("student_lookup"):
        lookup_id = st.text_input("학번", key="student_lookup_id").strip()
        load_student = st.form_submit_button("학생 정보 불러오기")

    if load_student:
        if not lookup_id:
            st.warning("학번을 입력해 주세요.")
        else:
            try:
                result = (
                    client.table("students")
                    .select("*")
                    .eq("student_id", lookup_id)
                    .limit(1)
                    .execute()
                )
                profile = result.data[0] if result.data else None
                st.session_state.active_student_id = lookup_id
                st.session_state.profile_saved = profile is not None
                for field in PROFILE_FIELDS:
                    st.session_state[f"profile_{field}"] = (
                        profile.get(field, "") if profile else ""
                    )

                st.session_state.messages = [{"role": "assistant", "content": WELCOME}]
                if profile:
                    history = (
                        client.table("counsel_history")
                        .select("question, answer")
                        .eq("student_id", lookup_id)
                        .order("created_at")
                        .execute()
                    )
                    for record in history.data or []:
                        st.session_state.messages.extend(
                            [
                                {"role": "user", "content": record["question"]},
                                {"role": "assistant", "content": record["answer"]},
                            ]
                        )
                st.rerun()
            except (APIError, httpx.HTTPError) as error:
                st.error(f"Supabase 조회 실패: {supabase_error_message(error)}")

    if st.session_state.active_student_id:
        st.caption(f"선택된 학번: {st.session_state.active_student_id}")
        with st.form("student_profile"):
            st.text_input("학반", key="profile_class_name")
            st.text_input("이름", key="profile_name")
            st.text_input("희망 학과", key="profile_desired_major")
            st.text_input("강점 과목", key="profile_strengths")
            st.text_area("관심 분야·활동 키워드", key="profile_keywords")
            st.text_area("상담 참고 내용", key="profile_concern")
            save_profile = st.form_submit_button("학생 정보 저장")

        if save_profile:
            if st.session_state.active_student_id != lookup_id:
                st.error("저장할 학생의 학번을 다시 조회해 주세요.")
            elif not st.session_state.profile_name.strip():
                st.error("이름을 입력해 주세요.")
            else:
                row = {
                    "student_id": st.session_state.active_student_id,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
                row.update(
                    {
                        field: st.session_state[f"profile_{field}"].strip()
                        for field in PROFILE_FIELDS
                    }
                )
                try:
                    client.table("students").upsert(
                        row, on_conflict="student_id"
                    ).execute()
                    st.session_state.profile_saved = True
                    st.success("학생 정보를 Supabase에 저장했습니다.")
                except (APIError, httpx.HTTPError) as error:
                    st.error(f"학생 정보 저장 실패: {supabase_error_message(error)}")

    if st.button("로그아웃"):
        st.session_state.clear()
        st.rerun()

active_student_id = st.session_state.active_student_id
selected_student_is_ready = (
    bool(active_student_id)
    and active_student_id == st.session_state.get("student_lookup_id", "").strip()
    and st.session_state.profile_saved
)

if not selected_student_is_ready:
    st.info("학생을 조회하고 정보를 저장하면 상담을 시작할 수 있습니다.")
else:
    st.caption(
        "질문과 최근 대화, 희망 학과·강점 과목·관심 키워드가 OpenRouter로 전송됩니다. "
        "학번·이름·학반·상담 참고 내용은 전송하지 마세요."
    )
    consent = st.checkbox("상담 내용을 OpenRouter로 전송하는 데 동의합니다.")

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    prompt = st.chat_input("진로 또는 학업 질문")
    if prompt:
        if not consent:
            st.warning("OpenRouter 전송 동의를 확인해 주세요.")
            st.stop()

        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        profile_context = {
            "희망 학과": st.session_state.profile_desired_major,
            "강점 과목": st.session_state.profile_strengths,
            "관심 분야·활동": st.session_state.profile_keywords,
        }
        context = "\n".join(
            f"{label}: {value}"
            for label, value in profile_context.items()
            if value.strip()
        )
        system_message = (
            "너는 학생에게 진로와 학업을 친절하고 구체적으로 상담하는 교사야. "
            "자연스러운 한국어로 답하고 진학 결과를 보장하지 마."
        )
        if context:
            system_message += "\n학생 프로필:\n" + context
        api_messages = [
            {"role": "system", "content": system_message},
            *st.session_state.messages[1:][-12:],
        ]

        with st.chat_message("assistant"):
            try:
                answer = st.write_stream(stream_answer(api_key, model, api_messages))
            except (requests.RequestException, RuntimeError) as error:
                st.error(f"답변 생성 실패: {error}")
            else:
                if not isinstance(answer, str) or not answer.strip():
                    st.error("OpenRouter에서 답변을 받지 못했습니다.")
                else:
                    st.session_state.messages.append(
                        {"role": "assistant", "content": answer}
                    )
                    try:
                        client.table("counsel_history").insert(
                            {
                                "student_id": active_student_id,
                                "question": prompt,
                                "answer": answer,
                            }
                        ).execute()
                    except (APIError, httpx.HTTPError) as error:
                        st.error(
                            "답변은 생성됐지만 기록 저장에 실패했습니다: "
                            f"{supabase_error_message(error)}"
                        )
