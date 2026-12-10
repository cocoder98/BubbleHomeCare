from django.db import migrations


def seed_dispatch_teams(apps, schema_editor):
    teams = apps.get_model("operations", "DispatchTeam").objects.using(schema_editor.connection.alias)
    for code, name, color in (
        ("A", "A팀", "#1d4ed8"),
        ("B", "B팀", "#047857"),
        ("C", "C팀", "#7e22ce"),
    ):
        teams.get_or_create(code=code, defaults={"name": name, "map_color": color})


class Migration(migrations.Migration):
    dependencies = [("operations", "0003_team_dispatch_and_work_cases")]
    operations = [migrations.RunPython(seed_dispatch_teams, reverse_code=migrations.RunPython.noop)]
