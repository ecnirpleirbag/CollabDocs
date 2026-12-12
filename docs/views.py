import uuid

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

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
from docs.serializers import (
    AuditLogSerializer,
    CommentSerializer,
    DocumentSerializer,
    DocumentVersionSerializer,
    TagSerializer,
    UserSerializer,
    WorkspaceMemberSerializer,
    WorkspaceSerializer,
)


def _is_valid_uuid(val):
    try:
        uuid.UUID(str(val))
        return True
    except (ValueError, TypeError):
        return False


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer


class WorkspaceViewSet(viewsets.ModelViewSet):
    serializer_class = WorkspaceSerializer

    def get_queryset(self):
        return Workspace.objects.select_related('owner').annotate(
            member_count=Count('members')
        )

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                workspace = serializer.save()
                WorkspaceMember.objects.create(
                    workspace=workspace,
                    user=workspace.owner,
                    role=WorkspaceMember.Role.ADMIN,
                )
        except IntegrityError as exc:
            return Response(
                {"error": f"Could not create workspace: {str(exc)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        annotated = self.get_queryset().get(pk=workspace.pk)
        return Response(
            self.get_serializer(annotated).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=['get', 'post'], url_path='members')
    def members(self, request, pk=None):
        workspace = self.get_object()

        if request.method == 'GET':
            qs = workspace.members.select_related('user', 'workspace').all()
            serializer = WorkspaceMemberSerializer(qs, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)

        serializer = WorkspaceMemberSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        role = serializer.validated_data.get('role', WorkspaceMember.Role.VIEWER)

        try:
            with transaction.atomic():
                member = WorkspaceMember.objects.create(
                    workspace=workspace,
                    user=user,
                    role=role,
                )
        except IntegrityError:
            return Response(
                {"error": "User is already a member of this workspace."},
                status=status.HTTP_409_CONFLICT,
            )

        return Response(
            WorkspaceMemberSerializer(member).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=['get'], url_path='summary')
    def summary(self, request, pk=None):
        workspace = self.get_object()
        doc_ids = workspace.documents.values_list('id', flat=True)
        doc_count = workspace.documents.aggregate(count=Count('id'))['count']
        member_count = workspace.members.aggregate(count=Count('id'))['count']
        total_comments = Comment.objects.filter(document_id__in=doc_ids).aggregate(
            count=Count('id')
        )['count']

        return Response(
            {
                "workspace_id": str(workspace.id),
                "name": workspace.name,
                "doc_count": doc_count,
                "member_count": member_count,
                "total_comments": total_comments,
            },
            status=status.HTTP_200_OK,
        )


class DocumentViewSet(viewsets.ModelViewSet):
    serializer_class = DocumentSerializer

    def get_queryset(self):
        return Document.objects.select_related('workspace', 'created_by').prefetch_related('tags')

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()

        workspace_id = request.query_params.get('workspace')
        if workspace_id:
            if not _is_valid_uuid(workspace_id):
                return Response(
                    {"error": "Invalid workspace UUID."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            qs = qs.filter(workspace_id=workspace_id)

        doc_status = request.query_params.get('status')
        if doc_status:
            qs = qs.filter(status=doc_status)

        tag_name = request.query_params.get('tag')
        if tag_name:
            qs = qs.filter(tags__name=tag_name.strip().lower()).distinct()

        search = request.query_params.get('search') or request.query_params.get('title')
        if search:
            qs = qs.filter(Q(title__icontains=search) | Q(content__icontains=search))

        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        saved_by_id = serializer.validated_data.pop('saved_by', None)

        saved_by_user = None
        if saved_by_id:
            try:
                saved_by_user = User.objects.get(pk=saved_by_id)
            except User.DoesNotExist:
                return Response(
                    {"error": "saved_by user not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

        with transaction.atomic():
            document = serializer.save()
            DocumentVersion.objects.create(
                document=document,
                content=document.content,
                version_number=document.versions.count() + 1,
                saved_by=saved_by_user or document.created_by,
            )

        return Response(
            self.get_serializer(document).data,
            status=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        saved_by_id = serializer.validated_data.pop('saved_by', None)

        saved_by_user = None
        if saved_by_id:
            try:
                saved_by_user = User.objects.get(pk=saved_by_id)
            except User.DoesNotExist:
                return Response(
                    {"error": "saved_by user not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

        with transaction.atomic():
            instance._audit_actor = saved_by_user or instance.created_by
            document = serializer.save()
            DocumentVersion.objects.create(
                document=document,
                content=document.content,
                version_number=document.versions.count() + 1,
                saved_by=saved_by_user or document.created_by,
            )

        return Response(self.get_serializer(document).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['get'], url_path='versions')
    def versions(self, request, pk=None):
        document = self.get_object()
        qs = document.versions.select_related('saved_by').order_by('version_number')
        serializer = DocumentVersionSerializer(qs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['get'], url_path='stats')
    def stats(self, request, pk=None):
        document = self.get_object()
        version_agg = document.versions.aggregate(
            version_count=Count('id'),
            contributor_count=Count('saved_by', distinct=True),
        )
        comment_count = document.comments.aggregate(comment_count=Count('id'))['comment_count']

        return Response(
            {
                "document_id": str(document.id),
                "title": document.title,
                "version_count": version_agg['version_count'],
                "comment_count": comment_count,
                "contributor_count": version_agg['contributor_count'],
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=['post'], url_path='tags')
    def tags(self, request, pk=None):
        document = self.get_object()
        tag_names = request.data.get('tags')

        if not isinstance(tag_names, list) or not tag_names:
            return Response(
                {"error": "Provide a non-empty list of tag names under 'tags'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        tag_objs = []
        for raw_name in tag_names:
            if not isinstance(raw_name, str) or not raw_name.strip():
                return Response(
                    {"error": "Each tag name must be a non-empty string."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            tag_obj, _ = Tag.objects.get_or_create(name=raw_name.strip().lower())
            tag_objs.append(tag_obj)

        document.tags.add(*tag_objs)
        return Response(
            {
                "document_id": str(document.id),
                "tags": list(document.tags.values_list('name', flat=True)),
            },
            status=status.HTTP_200_OK,
        )


class CommentViewSet(viewsets.ModelViewSet):
    serializer_class = CommentSerializer

    def get_queryset(self):
        return Comment.objects.select_related('document', 'author', 'parent')

    def list(self, request, *args, **kwargs):
        document_id = request.query_params.get('document')
        if not document_id:
            return Response(
                {"error": "Query parameter 'document' is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not _is_valid_uuid(document_id):
            return Response(
                {"error": "Invalid document UUID."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            Document.objects.get(pk=document_id)
        except Document.DoesNotExist:
            return Response(
                {"error": "Document not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        qs = self.get_queryset().filter(document_id=document_id, parent__isnull=True)
        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class TagViewSet(viewsets.ModelViewSet):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                tag = serializer.save()
        except IntegrityError:
            return Response(
                {"error": "Tag with this name already exists."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(
            self.get_serializer(tag).data,
            status=status.HTTP_201_CREATED,
        )


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditLogSerializer

    def get_queryset(self):
        return AuditLog.objects.select_related('actor')

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()

        actor_id = request.query_params.get('actor')
        if actor_id:
            if not _is_valid_uuid(actor_id):
                return Response(
                    {"error": "Invalid actor UUID."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            qs = qs.filter(actor_id=actor_id)

        start_date = request.query_params.get('start_date')
        if start_date:
            qs = qs.filter(timestamp__gte=start_date)

        end_date = request.query_params.get('end_date')
        if end_date:
            qs = qs.filter(timestamp__lte=end_date)

        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
