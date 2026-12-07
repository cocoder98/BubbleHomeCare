from django.db import migrations


def seed_services(apps, schema_editor):
    service = apps.get_model("bookings", "Service")
    database = schema_editor.connection.alias
    for code, name in (
        ("AC_WALL", "벽걸이 에어컨"),
        ("AC_STAND", "스탠드 에어컨"),
        ("AC_SYSTEM", "시스템 에어컨"),
        ("WASHING_MACHINE", "세탁기"),
    ):
        service.objects.using(database).get_or_create(code=code, defaults={"name": name})
    if schema_editor.connection.vendor == "mysql":
        # Keys are case-sensitive in the original schema and in SQLite.
        with schema_editor.connection.cursor() as cursor:
            cursor.execute(
                "SELECT COLLATION_NAME FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s",
                ["bookings", "idempotency_key"],
            )
            collation = cursor.fetchone()[0]
        if collation != "ascii_bin":
            schema_editor.execute(
                "ALTER TABLE bookings MODIFY idempotency_key "
                "VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL"
            )


class Migration(migrations.Migration):
    atomic = False
    dependencies = [("bookings", "0001_initial")]
    operations = [migrations.RunPython(seed_services, migrations.RunPython.noop)]
