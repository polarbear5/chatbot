# 학생 진로·학업 상담 챗봇

Streamlit 앱에서 학생 정보를 조회·저장하고 상담 기록을 Supabase에 보관합니다. 답변 생성은 OpenRouter를 사용합니다.

## Supabase 연동 설정

### 1. Supabase 프로젝트 만들기

1. Supabase에 로그인해 새 프로젝트를 만듭니다.
2. 프로젝트 대시보드의 **Project Settings → API**(또는 **API Keys**)에서 **Project URL**과 `service_role` 키를 확인합니다. 대시보드 버전에 따라 메뉴 이름이나 위치가 다를 수 있습니다.
3. 데이터베이스 비밀번호와 `service_role` 키는 안전한 곳에 보관합니다. 특히 `service_role` 키는 데이터베이스 권한이 큰 비밀 값입니다.

### 2. 데이터베이스 테이블 만들기

1. 저장소의 [supabase_schema.sql](./supabase_schema.sql)을 엽니다.
2. Supabase 대시보드의 **SQL Editor → New query**에서 SQL 전체를 붙여 넣고 **Run**을 누릅니다.
3. **Table Editor**에서 `students`와 `counsel_history` 테이블이 만들어졌는지 확인합니다.

`students`에는 학번(기본키), 학반, 이름, 희망 학과, 강점 과목, 관심 키워드, 상담 참고 내용이 저장됩니다. `counsel_history`에는 학번, 생성 시각, 질문, 답변이 저장되며 학번으로 학생 정보와 연결됩니다. 상담기록은 학생이 삭제되면 함께 삭제되도록 설정되어 있습니다.

SQL은 두 테이블에 RLS(Row Level Security)를 켜고 `anon` 및 `authenticated` 역할의 테이블 권한을 제거합니다. 앱의 서버 측 연결에 쓰는 `service_role`에는 앱에 필요한 조회·추가·수정 권한만 부여합니다. 스키마를 새로 만들 때 한 번 실행하면 됩니다.

### 3. Streamlit Cloud Secrets 설정

Streamlit Cloud에서 앱을 선택한 뒤 **Settings → Secrets**에 다음 TOML을 등록합니다. 따옴표 안의 예시 문구를 실제 값으로 바꾸세요.

```toml
[openrouter]
api_key = "OpenRouter_API_키"
model = "openrouter/free"

[supabase]
url = "https://프로젝트참조값.supabase.co"
service_role_key = "Supabase_service_role_키"

[app]
teacher_password = "충분히_긴_교사_비밀번호"
```

- `url`: Supabase 프로젝트의 Project URL입니다.
- `service_role_key`: 서버에서만 사용하는 Supabase `service_role` 키입니다. 새 키 체계에서는 `sb_secret_` 키를 사용할 수 있습니다. `anon` 또는 `sb_publishable_` 키는 사용할 수 없습니다.
- `teacher_password`: 앱에 로그인할 때 사용할 공용 교사 비밀번호입니다.
- OpenRouter 키는 기존과 같이 `[openrouter]`에 둡니다.

비밀 값은 GitHub 코드, README, 학생 데이터 파일에 넣지 마세요. 이 앱은 Supabase 비밀 키를 서버에서만 사용하며 브라우저에 전달하지 않습니다. `service_role`은 RLS를 우회할 수 있으므로 Streamlit Cloud Secrets에만 보관하세요. 교사 비밀번호는 간단한 접근 제한이며 개인별 계정 인증이나 접속자별 감사 기록을 제공하지 않습니다.

### 4. 앱 배포 및 사용

1. GitHub 저장소를 Streamlit Cloud에 연결하고 앱 파일 경로를 `app.py`로 지정합니다.
2. 배포된 앱에서 교사 비밀번호로 로그인합니다.
3. 사이드바에 학번을 입력하고 **학생 정보 불러오기**를 누릅니다. 저장된 학생이면 프로필과 상담기록이 나타납니다. 처음 등록하는 학생이면 정보를 입력하고 **학생 정보 저장**을 누릅니다.
4. 상담을 진행하면 질문과 답변이 Supabase에 저장됩니다. 같은 학번을 다시 조회하면 이전 기록을 불러옵니다.

앱은 학생 학번으로 `students`를 조회하고, 프로필 저장 시 같은 학번을 기준으로 추가 또는 수정(upsert)합니다. 상담기록은 `counsel_history`에 추가됩니다. 대화 중 OpenRouter 전송 동의를 확인한 뒤 질문, 최근 대화, 희망 학과, 강점 과목, 관심 키워드를 전송합니다. 프로필의 학번·이름·학반·상담 참고 내용은 OpenRouter로 보내지 않지만, 질문에 직접 적은 개인정보는 전송될 수 있으므로 입력하지 않도록 안내하세요.

## 기존 JSON 상담기록 이전 (선택)

기존 `student_profile.json`과 `counsel_history.json`을 Supabase로 한 번 이전하려면 두 파일을 `migrate_existing.py`와 같은 프로젝트 폴더에 둔 상태로 Anaconda Prompt에서 실행합니다.

```powershell
cd C:\project\chatbot
python -m pip install -r requirements.txt
python migrate_existing.py
```

스크립트가 Supabase Project URL과 `service_role` 키를 요청합니다. 키 입력은 화면에 표시되지 않으며 파일에 저장하지 않습니다. Supabase 테이블을 먼저 만들고 실행하세요. Cloud Secrets는 Streamlit 앱을 배포할 때 필요하며, 이전 스크립트에는 URL과 키를 별도로 입력합니다. 결과에는 이전한 학생 수와 상담 수만 표시하며 학생별 내용은 출력하지 않습니다. 같은 파일을 변경하지 않고 다시 실행하면 상담기록은 중복 추가되지 않지만, 학생 프로필은 로컬 JSON 값으로 덮어쓸 수 있습니다. 이전 후 클라우드에서 프로필을 수정했다면 스크립트를 다시 실행하지 마세요. 파일의 순서나 내용이 바뀐 경우에는 새 이전 키가 만들어질 수 있으니 중복 이전에 주의하세요.

학생 JSON 파일은 개인정보이므로 GitHub에 올리지 마세요. `.gitignore`에 제외 설정이 있더라도 GitHub 저장소의 변경 목록에 파일이 보이면 업로드하지 말고 먼저 추적 상태를 확인하세요.

## 문제 해결

- **Secrets 설정 오류**: 섹션 이름과 키 이름이 예시와 같은지 확인하고, 모든 실제 값을 입력했는지 확인합니다.
- **테이블을 찾을 수 없음**: Supabase SQL Editor에서 [supabase_schema.sql](./supabase_schema.sql)을 실행했는지 확인합니다.
- **`permission denied ... current role (anon)` 권한 오류**: 요청이 `anon` 역할로 처리되고 있다는 뜻입니다. Cloud Secrets의 `[supabase] service_role_key`가 `service_role` 또는 서버용 `sb_secret_` 키인지 확인하고, Project URL과 키가 같은 Supabase 프로젝트의 것인지 확인하세요. Secrets를 저장한 뒤 앱을 다시 시작하세요. 오류 힌트에 `GRANT ... TO anon`이 나오더라도 실행하지 마세요. 그러면 학생 정보가 공개 역할에 노출될 수 있습니다.
- **다른 권한 오류**: `service_role_key`를 확인하고, 해당 프로젝트의 SQL Editor에서 [supabase_schema.sql](./supabase_schema.sql)을 실행했는지 확인하세요. 키가 노출되었다면 Supabase에서 교체하세요.
- **기록이 보이지 않음**: 이전한 학생의 학번과 조회한 학번이 일치하는지 확인합니다.
