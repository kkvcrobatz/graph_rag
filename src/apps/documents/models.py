from django.db import models


class Document(models.Model):
    class SourceType(models.TextChoices):
        PDF = "pdf", "PDF"
        HTML = "html", "HTML"
        MARKDOWN = "markdown", "Markdown"
        WORD = "word", "Word"
        IMAGE = "image", "Image"
        OTHER = "other", "Other"

    title = models.CharField(max_length=255)
    source_type = models.CharField(max_length=32, choices=SourceType.choices)
    storage_path = models.CharField(max_length=1024)
    checksum = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class Chunk(models.Model):
    class ChunkType(models.TextChoices):
        TEXT = "text", "Text"
        OCR = "ocr", "OCR"
        TABLE = "table", "Table"
        FIGURE = "figure", "Figure"
        MIXED = "mixed", "Mixed"

    class SourceType(models.TextChoices):
        TEXT_LAYER = "text_layer", "Text Layer"
        PAGE_OCR = "page_ocr", "Page OCR"
        IMAGE_OCR = "image_ocr", "Image OCR"
        VLM_CAPTION = "vlm_caption", "VLM Caption"
        TABLE_EXTRACT = "table_extract", "Table Extract"

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    page_number = models.PositiveIntegerField(default=1)
    chunk_type = models.CharField(max_length=32, choices=ChunkType.choices)
    source_type = models.CharField(max_length=32, choices=SourceType.choices)
    section_title = models.CharField(max_length=255, blank=True)
    content = models.TextField()
    embedding = models.TextField(blank=True)
    embedding_dim = models.PositiveIntegerField(default=0)
    bbox = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class ImageAsset(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="images")
    image_path = models.CharField(max_length=1024)
    page_number = models.PositiveIntegerField(default=1)
    ocr_text = models.TextField(blank=True)
    vlm_caption = models.TextField(blank=True)
    embedding_text_id = models.CharField(max_length=128, blank=True)
    embedding_image_id = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
