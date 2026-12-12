import re

from rest_framework import serializers

from docs.models import (
    AuditLog,
    Comment,
    Document,
    DocumentVersion,
    Tag,
    User,
    Workspace,
    WorkspaceMember,
)


class UserSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'first_name', 'last_name', 'full_name', 'email', 'phone', 'created_at']
        read_only_fields = ['id', 'created_at', 'full_name']

    def get_full_name(self, obj):
        return f"{obj.first_name} {obj.last_name}".strip()

    def validate_email(self, value):
        value = value.strip().lower()
        if not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', value):
            raise serializers.ValidationError("Enter a valid email address.")
        return value

    def validate_phone(self, value):
        cleaned = value.strip()
        digits = re.sub(r'\D', '', cleaned)
        if len(digits) < 7 or len(digits) > 15:
            raise serializers.ValidationError("Phone number must contain between 7 and 15 digits.")
        return cleaned


class WorkspaceMemberSerializer(serializers.ModelSerializer):
    user_email = serializers.CharField(source='user.email', read_only=True)
    user_name = serializers.SerializerMethodField()

    class Meta:
        model = WorkspaceMember
        fields = ['id', 'workspace', 'user', 'user_email', 'user_name', 'role', 'joined_at']
        read_only_fields = ['id', 'workspace', 'joined_at', 'user_email', 'user_name']

    def get_user_name(self, obj):
        return f"{obj.user.first_name} {obj.user.last_name}".strip()


class WorkspaceSerializer(serializers.ModelSerializer):
    owner_email = serializers.CharField(source='owner.email', read_only=True)
    member_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Workspace
        fields = ['id', 'name', 'owner', 'owner_email', 'is_active', 'member_count', 'created_at']
        read_only_fields = ['id', 'created_at', 'owner_email', 'member_count']


class DocumentVersionSerializer(serializers.ModelSerializer):
    saved_by_email = serializers.CharField(source='saved_by.email', read_only=True, default=None)

    class Meta:
        model = DocumentVersion
        fields = ['id', 'document', 'content', 'version_number', 'saved_by', 'saved_by_email', 'saved_at']
        read_only_fields = ['id', 'document', 'version_number', 'saved_at', 'saved_by_email']


class DocumentSerializer(serializers.ModelSerializer):
    workspace_name = serializers.CharField(source='workspace.name', read_only=True)
    created_by_email = serializers.CharField(source='created_by.email', read_only=True, default=None)
    tag_names = serializers.SerializerMethodField()
    saved_by = serializers.UUIDField(write_only=True, required=False, allow_null=True)

    class Meta:
        model = Document
        fields = [
            'id',
            'title',
            'content',
            'workspace',
            'workspace_name',
            'created_by',
            'created_by_email',
            'status',
            'tag_names',
            'saved_by',
            'updated_at',
        ]
        read_only_fields = ['id', 'updated_at', 'workspace_name', 'created_by_email', 'tag_names']

    def get_tag_names(self, obj):
        return list(obj.tags.values_list('name', flat=True))

    def validate_title(self, value):
        if not value.strip():
            raise serializers.ValidationError("Document title cannot be blank.")
        return value.strip()


class CommentSerializer(serializers.ModelSerializer):
    author_email = serializers.CharField(source='author.email', read_only=True, default=None)
    replies = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = [
            'id',
            'document',
            'author',
            'author_email',
            'content',
            'parent',
            'replies',
            'created_at',
        ]
        read_only_fields = ['id', 'created_at', 'author_email', 'replies']

    def get_replies(self, obj):
        child_replies = obj.replies.select_related('author').all()
        return CommentSerializer(child_replies, many=True).data

    def validate(self, attrs):
        content = attrs.get('content', '')
        if not content.strip():
            raise serializers.ValidationError({"content": "Comment content cannot be blank."})
        parent = attrs.get('parent')
        document = attrs.get('document')
        if parent and document and parent.document_id != document.id:
            raise serializers.ValidationError(
                {"parent": "Parent comment must belong to the same document."}
            )
        return attrs


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ['id', 'name']
        read_only_fields = ['id']

    def validate_name(self, value):
        cleaned = value.strip().lower()
        if not cleaned:
            raise serializers.ValidationError("Tag name cannot be blank.")
        return cleaned


class AuditLogSerializer(serializers.ModelSerializer):
    actor_email = serializers.CharField(source='actor.email', read_only=True, default=None)

    class Meta:
        model = AuditLog
        fields = ['id', 'actor', 'actor_email', 'action', 'model_name', 'object_id', 'timestamp']
        read_only_fields = fields
