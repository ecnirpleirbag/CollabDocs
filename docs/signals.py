from django.db.models.signals import post_save
from django.dispatch import receiver

from docs.models import AuditLog, Document


@receiver(post_save, sender=Document)
def log_document_save(sender, instance, created, **kwargs):
    """Create an AuditLog entry whenever a Document is created or updated."""
    actor = getattr(instance, '_audit_actor', None) or instance.created_by
    action = 'created' if created else 'updated'
    AuditLog.objects.create(
        actor=actor,
        action=action,
        model_name='Document',
        object_id=str(instance.id),
    )
