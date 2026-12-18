import getpass
import hashlib
import json
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

PROFILE_FILE = Path(__file__).with_name("student_profile.json")
HISTORY_FILE = Path(__file__).with_name("counsel_history.json")
PROFILE_FIELDS = (
    "class_name",
    "name",
    "desired_major",
    "strengths",
    "keywords",
    "concern",
)


def as_text(value):
    return value if isinstance(value, str) else ""


def parse_time(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


def prepare_migration(profile_data, history_data):
    if not isinstance(profile_data, dict):
        raise ValueError("학생 정보 파일의 최상위 값은 JSON 객체여야 합니다.")
    if not isinstance(history_data, list):
        raise ValueError("상담 기록 파일의 최상위 값은 JSON 배열이어야 합니다.")

    profiles = {}
    source_profiles = profile_data.get("students", {})
    if not isinstance(source_profiles, dict):
        raise ValueError("학생 정보 파일의 students 값은 JSON 객체여야 합니다.")
    skipped = 0
    for key, value in source_profiles.items():
        if not isinstance(value, dict):
            skipped += 1
            continue
        student_id = as_text(value.get("student_id")) or as_text(key)
        if student_id:
            profiles[student_id] = {
                "student_id": student_id,
                **{field: as_text(value.get(field)) for field in PROFILE_FIELDS},
            }

    if profile_data.get("student_id"):
        student_id = as_text(profile_data.get("student_id"))
        profiles.setdefault(
            student_id,
            {
                "student_id": student_id,
                **{field: as_text(profile_data.get(field)) for field in PROFILE_FIELDS},
            },
        )

    histories = []
    if isinstance(history_data, list):
        for index, record in enumerate(history_data):
            if not isinstance(record, dict):
                skipped += 1
                continue
            student_id = as_text(record.get("student_id"))
            question = as_text(record.get("question"))
            answer = as_text(record.get("answer"))
            if not student_id or not question or not answer:
                skipped += 1
                continue

            if student_id not in profiles:
                profiles[student_id] = {
                    "student_id": student_id,
                    **{field: "" for field in PROFILE_FIELDS},
                }
                profiles[student_id]["class_name"] = as_text(
                    record.get("class_name")
                )
                profiles[student_id]["name"] = as_text(record.get("name"))

            digest = hashlib.sha256(
                json.dumps(record, sort_keys=True, ensure_ascii=False).encode("utf-8")
            ).hexdigest()
            history_row = {
                "migration_key": f"legacy:{index}:{digest}",
                "student_id": student_id,
                "question": question,
                "answer": answer,
            }
            created_at = parse_time(record.get("time") or record.get("created_at"))
            if created_at:
                history_row["created_at"] = created_at
            histories.append(history_row)

    return list(profiles.values()), histories, skipped


def main():
    from supabase import create_client

    if not PROFILE_FILE.exists() or not HISTORY_FILE.exists():
        raise FileNotFoundError("student_profile.json 또는 counsel_history.json 파일이 없습니다.")

    with PROFILE_FILE.open(encoding="utf-8") as file:
        profile_data = json.load(file)
    with HISTORY_FILE.open(encoding="utf-8") as file:
        history_data = json.load(file)

    profiles, histories, skipped = prepare_migration(profile_data, history_data)
    project_url = input("Supabase Project URL: ").strip()
    service_role_key = getpass.getpass("Supabase service_role key: ").strip()
    if not project_url or not service_role_key:
        raise ValueError("Supabase URL과 service_role key가 필요합니다.")

    client = create_client(project_url, service_role_key)
    if profiles:
        client.table("students").upsert(
            profiles, on_conflict="student_id"
        ).execute()
    if histories:
        client.table("counsel_history").upsert(
            histories, on_conflict="migration_key"
        ).execute()

    print(
        f"이전 완료: 학생 {len(profiles)}명, 상담 {len(histories)}건, "
        f"건너뜀 {skipped}건"
    )


if __name__ == "__main__":
    main()
