from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("documents", "0003_chunk_section_title"),
    ]

    operations = [
        migrations.AddField(
            model_name="chunk",
            name="embedding",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="chunk",
            name="embedding_dim",
            field=models.PositiveIntegerField(default=0),
        ),
    ]

