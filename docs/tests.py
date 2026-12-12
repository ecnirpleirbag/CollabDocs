from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from docs.models import AuditLog, DocumentVersion, WorkspaceMember


class CollabDocsAPITestCase(APITestCase):
    def setUp(self):
        self.owner_res = self.client.post(
            '/api/users/',
            {
                'first_name': 'Alice',
                'last_name': 'Smith',
                'email': 'alice@example.com',
                'phone': '+15550001111',
            },
            format='json',
        )
        self.assertEqual(self.owner_res.status_code, status.HTTP_201_CREATED)
        self.owner_id = self.owner_res.data['id']

        self.member_res = self.client.post(
            '/api/users/',
            {
                'first_name': 'Bob',
                'last_name': 'Jones',
                'email': 'bob@example.com',
                'phone': '+15550002222',
            },
            format='json',
        )
        self.assertEqual(self.member_res.status_code, status.HTTP_201_CREATED)
        self.member_id = self.member_res.data['id']

    def test_full_collabdocs_workflow(self):
        # 1. Get user by ID
        res = self.client.get(f'/api/users/{self.owner_id}/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['full_name'], 'Alice Smith')

        # 2. Create workspace (atomic + owner auto-added as admin)
        ws_res = self.client.post(
            '/api/workspaces/',
            {'name': 'Eng Docs', 'owner': self.owner_id},
            format='json',
        )
        self.assertEqual(ws_res.status_code, status.HTTP_201_CREATED)
        ws_id = ws_res.data['id']
        self.assertTrue(
            WorkspaceMember.objects.filter(
                workspace_id=ws_id, user_id=self.owner_id, role='admin'
            ).exists()
        )

        # 3. Get workspace with member_count
        ws_get = self.client.get(f'/api/workspaces/{ws_id}/')
        self.assertEqual(ws_get.status_code, status.HTTP_200_OK)
        self.assertEqual(ws_get.data['member_count'], 1)

        # 4. Add member & verify 409 on duplicate
        add_member = self.client.post(
            f'/api/workspaces/{ws_id}/members/',
            {'user': self.member_id, 'role': 'editor'},
            format='json',
        )
        self.assertEqual(add_member.status_code, status.HTTP_201_CREATED)

        dup_member = self.client.post(
            f'/api/workspaces/{ws_id}/members/',
            {'user': self.member_id, 'role': 'viewer'},
            format='json',
        )
        self.assertEqual(dup_member.status_code, status.HTTP_409_CONFLICT)

        # 5. List workspace members
        members_res = self.client.get(f'/api/workspaces/{ws_id}/members/')
        self.assertEqual(members_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(members_res.data), 2)

        # 6. Create document (atomic + v1 + AuditLog created)
        doc_res = self.client.post(
            '/api/documents/',
            {
                'title': 'API Design',
                'content': 'Initial draft',
                'workspace': ws_id,
                'created_by': self.owner_id,
                'status': 'draft',
            },
            format='json',
        )
        self.assertEqual(doc_res.status_code, status.HTTP_201_CREATED)
        doc_id = doc_res.data['id']
        self.assertEqual(DocumentVersion.objects.filter(document_id=doc_id).count(), 1)
        self.assertTrue(
            AuditLog.objects.filter(object_id=doc_id, action='created').exists()
        )

        # 7. Update document (atomic + v2 + AuditLog updated)
        upd_res = self.client.put(
            f'/api/documents/{doc_id}/',
            {
                'title': 'API Design v2',
                'content': 'Updated with PostgreSQL',
                'workspace': ws_id,
                'created_by': self.owner_id,
                'saved_by': self.member_id,
                'status': 'published',
            },
            format='json',
        )
        self.assertEqual(upd_res.status_code, status.HTTP_200_OK)
        self.assertEqual(DocumentVersion.objects.filter(document_id=doc_id).count(), 2)
        self.assertTrue(
            AuditLog.objects.filter(object_id=doc_id, action='updated').exists()
        )

        # 8. List document versions in order
        ver_res = self.client.get(f'/api/documents/{doc_id}/versions/')
        self.assertEqual(ver_res.status_code, status.HTTP_200_OK)
        self.assertEqual([v['version_number'] for v in ver_res.data], [1, 2])

        # 9. Create tag & add tags to document
        tag_res = self.client.post('/api/tags/', {'name': 'django'}, format='json')
        self.assertEqual(tag_res.status_code, status.HTTP_201_CREATED)

        add_tags = self.client.post(
            f'/api/documents/{doc_id}/tags/',
            {'tags': ['python', 'django']},
            format='json',
        )
        self.assertEqual(add_tags.status_code, status.HTTP_200_OK)
        self.assertEqual(set(add_tags.data['tags']), {'python', 'django'})

        # 10. Filter & search documents
        list_docs = self.client.get(
            f'/api/documents/?workspace={ws_id}&status=published&tag=python&search=PostgreSQL'
        )
        self.assertEqual(list_docs.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_docs.data), 1)

        # 11. Add threaded comments
        c1 = self.client.post(
            '/api/comments/',
            {'document': doc_id, 'author': self.owner_id, 'content': 'Top comment'},
            format='json',
        )
        self.assertEqual(c1.status_code, status.HTTP_201_CREATED)
        c2 = self.client.post(
            '/api/comments/',
            {
                'document': doc_id,
                'author': self.member_id,
                'content': 'Reply comment',
                'parent': c1.data['id'],
            },
            format='json',
        )
        self.assertEqual(c2.status_code, status.HTTP_201_CREATED)

        comments_res = self.client.get(f'/api/comments/?document={doc_id}')
        self.assertEqual(comments_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(comments_res.data), 1)
        self.assertEqual(len(comments_res.data[0]['replies']), 1)

        # 12. Document stats & workspace summary aggregations
        stats_res = self.client.get(f'/api/documents/{doc_id}/stats/')
        self.assertEqual(stats_res.status_code, status.HTTP_200_OK)
        self.assertEqual(stats_res.data['version_count'], 2)
        self.assertEqual(stats_res.data['comment_count'], 2)
        self.assertEqual(stats_res.data['contributor_count'], 2)

        summary_res = self.client.get(f'/api/workspaces/{ws_id}/summary/')
        self.assertEqual(summary_res.status_code, status.HTTP_200_OK)
        self.assertEqual(summary_res.data['doc_count'], 1)
        self.assertEqual(summary_res.data['member_count'], 2)
        self.assertEqual(summary_res.data['total_comments'], 2)

        # 13. Audit logs filter
        logs_res = self.client.get(f'/api/audit-logs/?actor={self.owner_id}')
        self.assertEqual(logs_res.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(logs_res.data), 1)
