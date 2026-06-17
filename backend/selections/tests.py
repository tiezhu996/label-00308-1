"""
选题审批流程测试
"""
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model

from selections.models import Selection
from topics.models import Topic

User = get_user_model()


class test_selection_approve_flow(TestCase):
    """选题审批通过流程测试"""

    def setUp(self):
        self.teacher = User.objects.create_user(
            username='teacher1',
            password='123456',
            real_name='张教授',
            role=User.Role.TEACHER,
            teacher_id='T001',
        )
        self.student = User.objects.create_user(
            username='student1',
            password='123456',
            real_name='陈同学',
            role=User.Role.STUDENT,
            student_id='2024001',
        )
        self.other_teacher = User.objects.create_user(
            username='teacher2',
            password='123456',
            real_name='李教授',
            role=User.Role.TEACHER,
            teacher_id='T002',
        )
        self.other_student = User.objects.create_user(
            username='student2',
            password='123456',
            real_name='刘同学',
            role=User.Role.STUDENT,
            student_id='2024002',
        )

        self.topic_1 = Topic.objects.create(
            title='基于深度学习的图像识别系统研究',
            description='研究深度学习图像识别',
            requirements='Python基础',
            max_students=2,
            teacher=self.teacher,
        )
        self.topic_2 = Topic.objects.create(
            title='智能推荐算法的研究与实现',
            description='研究推荐算法',
            requirements='数据分析基础',
            max_students=1,
            teacher=self.teacher,
        )
        self.topic_other = Topic.objects.create(
            title='Web应用安全漏洞检测工具开发',
            description='Web安全工具',
            requirements='Web开发基础',
            max_students=2,
            teacher=self.other_teacher,
        )

        self.client = Client()

    def _login_as_teacher(self):
        self.client.login(username='teacher1', password='123456')

    def _login_as_student(self):
        self.client.login(username='student1', password='123456')

    def _create_pending_selections(self):
        selection_1 = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='对深度学习感兴趣',
        )
        selection_2 = Selection.objects.create(
            student=self.student,
            topic=self.topic_2,
            status=Selection.Status.PENDING,
            student_reason='对推荐算法感兴趣',
        )
        selection_other = Selection.objects.create(
            student=self.student,
            topic=self.topic_other,
            status=Selection.Status.PENDING,
            student_reason='对Web安全感兴趣',
        )
        return selection_1, selection_2, selection_other

    def test_approve_selection_increases_topic_current_count(self):
        """审批通过后，题目的当前已选人数应同步增加"""
        self._login_as_teacher()
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='对深度学习感兴趣',
        )
        initial_count = self.topic_1.current_count

        url = reverse('selections:approve', args=[selection.pk])
        self.client.post(url, {'comment': '同意申请'})

        self.topic_1.refresh_from_db()
        self.assertEqual(self.topic_1.current_count, initial_count + 1)

    def test_approve_selection_rejects_other_pending_selections(self):
        """审批通过后，该生其余待审申请应自动被驳回"""
        self._login_as_teacher()
        sel_1, sel_2, sel_other = self._create_pending_selections()

        url = reverse('selections:approve', args=[sel_1.pk])
        self.client.post(url, {'comment': '同意申请'})

        sel_1.refresh_from_db()
        sel_2.refresh_from_db()
        sel_other.refresh_from_db()

        self.assertEqual(sel_1.status, Selection.Status.APPROVED)

        self.assertEqual(sel_2.status, Selection.Status.REJECTED)
        self.assertEqual(sel_2.teacher_comment, '学生已选择其他题目')

        self.assertEqual(sel_other.status, Selection.Status.REJECTED)
        self.assertEqual(sel_other.teacher_comment, '学生已选择其他题目')

    def test_approve_selection_updates_topic_status_to_full(self):
        """当名额招满时，题目状态应自动更新为名额已满"""
        self._login_as_teacher()
        Selection.objects.create(
            student=self.other_student,
            topic=self.topic_1,
            status=Selection.Status.APPROVED,
        )
        self.topic_1.current_count = 1
        self.topic_1.save()

        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='感兴趣',
        )

        url = reverse('selections:approve', args=[selection.pk])
        self.client.post(url, {'comment': '同意'})

        self.topic_1.refresh_from_db()
        self.assertEqual(self.topic_1.status, Topic.Status.FULL)
        self.assertEqual(self.topic_1.current_count, 2)

    def test_approve_selection_updates_topic_status_stays_open(self):
        """审批通过后仍有名额剩余时，题目状态保持开放"""
        self._login_as_teacher()
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='感兴趣',
        )

        url = reverse('selections:approve', args=[selection.pk])
        self.client.post(url, {'comment': '同意'})

        self.topic_1.refresh_from_db()
        self.assertEqual(self.topic_1.status, Topic.Status.OPEN)
        self.assertEqual(self.topic_1.current_count, 1)

    def test_cannot_approve_when_quota_full(self):
        """题目名额已满时，无法审批通过"""
        self._login_as_teacher()
        self.topic_2.current_count = 1
        self.topic_2.status = Topic.Status.FULL
        self.topic_2.save()

        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_2,
            status=Selection.Status.PENDING,
            student_reason='感兴趣',
        )

        url = reverse('selections:approve', args=[selection.pk])
        response = self.client.post(url, {'comment': '同意'}, follow=True)

        selection.refresh_from_db()
        self.assertEqual(selection.status, Selection.Status.PENDING)

        self.topic_2.refresh_from_db()
        self.assertEqual(self.topic_2.current_count, 1)

    def test_approve_selection_sets_teacher_comment(self):
        """审批通过后，审批意见应正确保存"""
        self._login_as_teacher()
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='感兴趣',
        )

        url = reverse('selections:approve', args=[selection.pk])
        self.client.post(url, {'comment': '同意申请，好好做'})

        selection.refresh_from_db()
        self.assertEqual(selection.status, Selection.Status.APPROVED)
        self.assertEqual(selection.teacher_comment, '同意申请，好好做')

    def test_approve_selection_without_comment(self):
        """审批通过时不填意见也能正常通过"""
        self._login_as_teacher()
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='感兴趣',
        )

        url = reverse('selections:approve', args=[selection.pk])
        self.client.post(url, {})

        selection.refresh_from_db()
        self.assertEqual(selection.status, Selection.Status.APPROVED)

    def test_student_cannot_approve(self):
        """学生角色不能审批选题"""
        self._login_as_student()
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='感兴趣',
        )

        url = reverse('selections:approve', args=[selection.pk])
        response = self.client.post(url, {'comment': '同意'}, follow=True)

        selection.refresh_from_db()
        self.assertEqual(selection.status, Selection.Status.PENDING)

    def test_other_teacher_cannot_approve(self):
        """非题目所属教师不能审批该题目下的选题"""
        self.client.login(username='teacher2', password='123456')
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='感兴趣',
        )

        url = reverse('selections:approve', args=[selection.pk])
        response = self.client.post(url, {'comment': '同意'}, follow=True)

        selection.refresh_from_db()
        self.assertEqual(selection.status, Selection.Status.PENDING)

    def test_cannot_approve_already_approved_selection(self):
        """已通过的选题不能再次审批"""
        self._login_as_teacher()
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.APPROVED,
            student_reason='感兴趣',
        )

        url = reverse('selections:approve', args=[selection.pk])
        response = self.client.post(url, {'comment': '同意'}, follow=True)

        self.assertEqual(response.status_code, 404)

    def test_cannot_approve_rejected_selection(self):
        """已拒绝的选题不能再审批通过"""
        self._login_as_teacher()
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.REJECTED,
            student_reason='感兴趣',
        )

        url = reverse('selections:approve', args=[selection.pk])
        response = self.client.post(url, {'comment': '同意'}, follow=True)

        self.assertEqual(response.status_code, 404)

    def test_approve_only_rejects_pending_selections_of_same_student(self):
        """自动驳回只影响同一学生的待审申请，不影响其他学生的申请"""
        self._login_as_teacher()
        sel_student_1_topic_1 = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='申请1',
        )
        sel_student_1_topic_2 = Selection.objects.create(
            student=self.student,
            topic=self.topic_2,
            status=Selection.Status.PENDING,
            student_reason='申请2',
        )
        sel_student_2_topic_1 = Selection.objects.create(
            student=self.other_student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='其他学生的申请',
        )

        url = reverse('selections:approve', args=[sel_student_1_topic_1.pk])
        self.client.post(url, {'comment': '同意'})

        sel_student_1_topic_1.refresh_from_db()
        sel_student_1_topic_2.refresh_from_db()
        sel_student_2_topic_1.refresh_from_db()

        self.assertEqual(sel_student_1_topic_1.status, Selection.Status.APPROVED)
        self.assertEqual(sel_student_1_topic_2.status, Selection.Status.REJECTED)
        self.assertEqual(sel_student_2_topic_1.status, Selection.Status.PENDING)

    def test_approve_redirects_to_pending_list(self):
        """审批通过后应重定向到待审批列表"""
        self._login_as_teacher()
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='感兴趣',
        )

        url = reverse('selections:approve', args=[selection.pk])
        response = self.client.post(url, {'comment': '同意'})

        self.assertRedirects(response, reverse('selections:pending_list'))

    def test_available_slots_decrease_after_approve(self):
        """审批通过后，题目的剩余名额相应减少"""
        self._login_as_teacher()
        initial_slots = self.topic_1.available_slots
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic_1,
            status=Selection.Status.PENDING,
            student_reason='感兴趣',
        )

        url = reverse('selections:approve', args=[selection.pk])
        self.client.post(url, {'comment': '同意'})

        self.topic_1.refresh_from_db()
        self.assertEqual(self.topic_1.available_slots, initial_slots - 1)

    def test_topic_is_available_false_when_full(self):
        """名额满后题目is_available应为False"""
        self._login_as_teacher()
        self.topic_2.current_count = 1
        self.topic_2.status = Topic.Status.FULL
        self.topic_2.save()

        self.assertFalse(self.topic_2.is_available)

    def test_student_has_only_one_approved_selection(self):
        """一个学生最终只能有一个通过的选题"""
        self._login_as_teacher()
        sel_1, sel_2, sel_other = self._create_pending_selections()

        url = reverse('selections:approve', args=[sel_1.pk])
        self.client.post(url, {'comment': '同意'})

        approved_count = Selection.objects.filter(
            student=self.student,
            status=Selection.Status.APPROVED,
        ).count()
        self.assertEqual(approved_count, 1)
