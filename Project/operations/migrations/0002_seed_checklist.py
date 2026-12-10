from django.db import migrations


CHECKLIST = [
    ("pre_inspection", "작업 전 상태 확인"),
    ("disassembly_cleaning", "분해 및 세척 확인"),
    ("drying_reassembly", "건조 및 조립 확인"),
    ("function_test", "작동 점검 완료"),
]


def seed_checklist(apps, schema_editor):
    items = apps.get_model("operations", "ChecklistItem").objects.using(schema_editor.connection.alias)
    for position, (code, label) in enumerate(CHECKLIST, start=1):
        items.get_or_create(code=code, defaults={"label": label, "position": position})


class Migration(migrations.Migration):
    dependencies = [("operations", "0001_initial")]
    operations = [migrations.RunPython(seed_checklist, reverse_code=migrations.RunPython.noop)]
