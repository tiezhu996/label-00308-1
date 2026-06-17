"""
选题审批测试

运行方式：
    cd backend
    python manage.py test selections --settings=thesis_selection.test_settings --verbosity 2

测试类使用下划线命名，覆盖以下场景：
1. 审批通过后题目名额同步增加
2. 名额满时题目状态自动变为 FULL
3. 审批通过后该生其余待审申请自动被驳回
4. 不影响其他学生的待审申请
5. 已拒绝的申请保持不变
6. 名额已满时无法通过审批
7. 只有教师才能审批
8. 教师只能审批自己题目的申请
9. 非待审批状态的申请无法通过
"""
import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'thesis_selection.test_settings')

from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model

from topics.models import Topic
from selections.models import Selection

User = get_user_model()


class selection_approve_test(TestCase):
    """教师审批通过学生选题测试"""

    def setUp(self):
        self.client = Client()

        self.teacher = User.objects.create_user(
            username='teacher01',
            real_name='张教授',
            role=User.Role.TEACHER,
            teacher_id='T001',
            password='testpass123'
        )

        self.student = User.objects.create_user(
            username='student01',
            real_name='陈同学',
            role=User.Role.STUDENT,
            student_id='2024001',
            password='testpass123'
        )

        self.topic_1 = Topic.objects.create(
            title='基于深度学习的图像识别研究',
            description='研究深度学习在图像识别中的应用',
            requirements='有Python基础',
            max_students=2,
            current_count=0,
            teacher=self.teacher,
            status=Topic.Status.OPEN
        )

        self.topic_2 = Topic.objects.create(
            title='智能推荐算法研究',
            description='研究协同过滤推荐算法',
            requirements='熟悉Python基础',
            max_students=1,
            current_count=0,
            teacher=self.teacher,
            status=Topic.Status.OPEN
        )

        self.topic_3 = Topic.objects.create(
            title='Web安全漏洞检测',
            description='Web应用安全研究',
            requirements='了解Web安全',
            max_students=2,
            current_count=2,
            teacher=self.teacher,
            status=Topic.Status.FULL
        )

    def test_approve_increase_current_count(self):
        """审批通过后，题目已选人数同步增加"""
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='对这个方向很感兴趣'
        )

        self.client.login(username='teacher01', password='testpass123')

        url = reverse('selections:approve', args=[selection.pk])
        response = self.client.post(url, {'comment': '同意申请'})

        self.assertEqual(response.status_code, 302)

        selection.refresh_from_db()
        self.assertEqual(selection.status, Selection.Status.APPROVED)

        self.topic_1.refresh_from_db()
        self.assertEqual(self.topic_1.current_count, 1)

    def test_approve_update_topic_status_when_full(self):
        """审批通过后，名额满时题目状态变为FULL"""
        topic = Topic.objects.create(
            title='单人名额题目',
            description='只能选1人',
            requirements='基础扎实',
            max_students=1,
            current_count=0,
            teacher=self.teacher,
            status=Topic.Status.OPEN
        )
        selection = Selection.objects.create(
            student=self.student,
            topic=topic,
            status=Selection.Status.PENDING,
            student_reason='感兴趣'
        )

        self.client.login(username='teacher01', password='testpass123')
        url = reverse('selections:approve', args=[selection.pk])
        self.client.post(url, {'comment': '通过'})

        topic.refresh_from_db()
        self.assertEqual(topic.status, Topic.Status.FULL)
        self.assertEqual(topic.current_count, 1)

    def test_approve_reject_other_pending_selections(self):
        """审批通过后，该生其余待审申请自动被驳回"""
        selection_1 = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='对深度学习感兴趣'
        )
        selection_2 = Selection.objects.create(
            student=self.student,
            topic=self.topic_2,
            status=Selection.Status.PENDING,
            student_reason='对推荐算法感兴趣'
        )

        self.client.login(username='teacher01', password='testpass123')

        url = reverse('selections:approve', args=[selection_1.pk])
        self.client.post(url, {'comment': '同意'})

        selection_1.refresh_from_db()
        self.assertEqual(selection_1.status, Selection.Status.APPROVED)

        selection_2.refresh_from_db()
        self.assertEqual(selection_2.status, Selection.Status.REJECTED)
        self.assertEqual(selection_2.teacher_comment, '学生已选择其他题目')

    def test_approve_not_affect_other_students_pending(self):
        """审批通过后，不影响其他学生的待审申请"""
        other_student = User.objects.create_user(
            username='student02',
            real_name='刘同学',
            role=User.Role.STUDENT,
            student_id='2024002',
            password='testpass123'
        )

        selection_student1 = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='感兴趣'
        )
        selection_student2 = Selection.objects.create(
            student=other_student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='感兴趣'
        )

        self.client.login(username='teacher01', password='testpass123')
        url = reverse('selections:approve', args=[selection_student1.pk])
        self.client.post(url, {'comment': '通过'})

        selection_student1.refresh_from_db()
        self.assertEqual(selection_student1.status, Selection.Status.APPROVED)

        selection_student2.refresh_from_db()
        self.assertEqual(selection_student2.status, Selection.Status.PENDING)

    def test_approve_not_affect_already_rejected(self):
        """审批通过后，已拒绝的申请保持不变"""
        selection_approved = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='申请1'
        )
        selection_rejected = Selection.objects.create(
            student=self.student,
            topic=self.topic_2,
            status=Selection.Status.REJECTED,
            student_reason='申请2',
            teacher_comment='之前已拒绝'
        )

        self.client.login(username='teacher01', password='testpass123')
        url = reverse('selections:approve', args=[selection_approved.pk])
        self.client.post(url, {'comment': '通过'})

        selection_rejected.refresh_from_db()
        self.assertEqual(selection_rejected.status, Selection.Status.REJECTED)
        self.assertEqual(selection_rejected.teacher_comment, '之前已拒绝')

    def test_approve_full_topic_should_fail(self):
        """名额已满的题目无法通过审批"""
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_3,
            status=Selection.Status.PENDING,
            student_reason='想选这个'
        )

        self.client.login(username='teacher01', password='testpass123')
        url = reverse('selections:approve', args=[selection.pk])
        response = self.client.post(url, {'comment': '想通过'})

        self.assertEqual(response.status_code, 302)

        selection.refresh_from_db()
        self.assertEqual(selection.status, Selection.Status.PENDING)

        self.topic_3.refresh_from_db()
        self.assertEqual(self.topic_3.current_count, 2)

    def test_approve_only_teacher_can_approve(self):
        """只有教师才能审批通过"""
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='申请'
        )

        self.client.login(username='student01', password='testpass123')
        url = reverse('selections:approve', args=[selection.pk])
        response = self.client.post(url, {'comment': '通过'})

        self.assertEqual(response.status_code, 302)
        selection.refresh_from_db()
        self.assertEqual(selection.status, Selection.Status.PENDING)

    def test_approve_only_own_topic(self):
        """教师只能审批自己题目的申请"""
        other_teacher = User.objects.create_user(
            username='teacher02',
            real_name='李教授',
            role=User.Role.TEACHER,
            teacher_id='T002',
            password='testpass123'
        )

        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='申请'
        )

        self.client.login(username='teacher02', password='testpass123')
        url = reverse('selections:approve', args=[selection.pk])
        response = self.client.post(url, {'comment': '通过'})

        self.assertEqual(response.status_code, 404)
        selection.refresh_from_db()
        self.assertEqual(selection.status, Selection.Status.PENDING)

    def test_approve_non_pending_cannot_approve(self):
        """非待审批状态的申请无法通过"""
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.REJECTED,
            student_reason='申请',
            teacher_comment='已拒绝'
        )

        self.client.login(username='teacher01', password='testpass123')
        url = reverse('selections:approve', args=[selection.pk])
        response = self.client.post(url, {'comment': '通过'})

        self.assertEqual(response.status_code, 404)
