from pathlib import Path

from django.db.models import QuerySet

from core.models import StoredFile
from traceability.models import Action

ACTION_IMPORT_UPLOAD_DIR = "traceability/actions"
ACTION_MODEL_FIELDS = {field.name for field in Action._meta.fields}


def store_action_import_file(uploaded_file, *, entity, user) -> StoredFile:
    uploaded_file.seek(0)
    stored_file = StoredFile(
        name=Path(getattr(uploaded_file, "name", "") or "import.xlsx").name,
        url=uploaded_file,
        entity=entity,
        user=user,
    )
    stored_file.upload_to_dir = ACTION_IMPORT_UPLOAD_DIR
    stored_file.save()
    return stored_file


def create_actions_from_excel(validated_data, *, uploaded_file, entity, user, industry, initial_status) -> QuerySet[Action]:
    stored_file = store_action_import_file(uploaded_file, entity=entity, user=user)

    try:
        actions = [
            Action(
                **{key: value for key, value in row.items() if key in ACTION_MODEL_FIELDS},
                file=stored_file,
                holder=entity,
                industry=industry,
            )
            for row in validated_data
        ]
        return Action.bulk_create(actions, default_status=initial_status)
    except Exception:
        stored_file.url.delete(save=False)
        raise
