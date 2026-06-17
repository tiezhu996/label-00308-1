"""
选题模块测试
"""
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model

from topics.models import Topic
from selections.models import Selection

User = get_user_model()


class selection_approve_test(TestCase):
    """教师审批通过选题测试类"""

    def setUp(self):
        self.teacher = User.objects.create_user(
            username='teacher1',
            password='testpass123',
            real_name='张老师',
            role=User.Role.TEACHER,
            teacher_id='T001'
        )

        self.student = User.objects.create_user(
            username='student1',
            password='testpass123',
            real_name='李同学',
            role=User.Role.STUDENT,
            student_id='S001'
        )

        self.student2 = User.objects.create_user(
            username='student2',
            password='testpass123',
            real_name='王同学',
            role=User.Role.STUDENT,
            student_id='S002'
        )

        self.topic = Topic.objects.create(
            title='深度学习在图像识别中的应用',
            description='研究深度学习算法在图像识别领域的应用',
            requirements='具备Python编程基础',
            max_students=3,
            teacher=self.teacher
        )

        self.topic2 = Topic.objects.create(
            title='大数据分析与挖掘',
            description='研究大数据分析技术与数据挖掘算法',
            requirements='具备数据结构基础',
            max_students=2,
            teacher=self.teacher
        )

        self.topic3 = Topic.objects.create(
            title='单名额题目',
            description='只有一个名额的题目',
            max_students=1,
            teacher=self.teacher
        )

        self.client = Client()

    def test_approve_increases_current_count(self):
        """审批通过后题目当前已选人数应增加"""
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic,
            student_reason='对深度学习感兴趣'
        )

        initial_count = self.topic.current_count

        self.client.login(username='teacher1', password='testpass123')
        response = self.client.post(
            reverse('selections:approve', args=[selection.pk]),
            {'comment': '同意申请'}
        )

        self.topic.refresh_from_db()
        self.assertEqual(self.topic.current_count, initial_count + 1)

    def test_approve_decreases_available_slots(self):
        """审批通过后题目剩余名额应减少"""
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic,
            student_reason='对深度学习感兴趣'
        )

        initial_slots = self.topic.available_slots

        self.client.login(username='teacher1', password='testpass123')
        response = self.client.post(
            reverse('selections:approve', args=[selection.pk]),
            {'comment': '同意申请'}
        )

        self.topic.refresh_from_db()
        self.assertEqual(self.topic.available_slots, initial_slots - 1)

    def test_approve_updates_status_to_full_when_quota_reached(self):
        """审批通过后名额满时题目状态应变为名额已满"""
        self.topic3.current_count = 0
        self.topic3.status = Topic.Status.OPEN
        self.topic3.save()

        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic3,
            student_reason='对该题目感兴趣'
        )

        self.client.login(username='teacher1', password='testpass123')
        response = self.client.post(
            reverse('selections:approve', args=[selection.pk]),
            {'comment': '同意申请'}
        )

        self.topic3.refresh_from_db()
        self.assertEqual(self.topic3.status, Topic.Status.FULL)
        self.assertEqual(self.topic3.current_count, self.topic3.max_students)

    def test_approve_rejects_other_pending_selections_of_student(self):
        """审批通过后该学生的其他待审申请应被自动驳回"""
        selection1 = Selection.objects.create(
            student=self.student,
            topic=self.topic,
            student_reason='对深度学习感兴趣'
        )

        selection2 = Selection.objects.create(
            student=self.student,
            topic=self.topic2,
            student_reason='对大数据感兴趣'
        )

        self.client.login(username='teacher1', password='testpass123')
        response = self.client.post(
            reverse('selections:approve', args=[selection1.pk]),
            {'comment': '同意申请'}
        )

        selection1.refresh_from_db()
        selection2.refresh_from_db()

        self.assertEqual(selection1.status, Selection.Status.APPROVED)
        self.assertEqual(selection2.status, Selection.Status.REJECTED)

    def test_approve_sets_reject_comment_for_other_pending(self):
        """被自动驳回的申请应有正确的驳回理由"""
        selection1 = Selection.objects.create(
            student=self.student,
            topic=self.topic,
            student_reason='对深度学习感兴趣'
        )

        selection2 = Selection.objects.create(
            student=self.student,
            topic=self.topic2,
            student_reason='对大数据感兴趣'
        )

        self.client.login(username='teacher1', password='testpass123')
        response = self.client.post(
            reverse('selections:approve', args=[selection1.pk]),
            {'comment': '同意申请'}
        )

        selection2.refresh_from_db()
        self.assertEqual(selection2.teacher_comment, '学生已选择其他题目')

    def test_approve_does_not_affect_other_students_selections(self):
        """审批通过不应影响其他学生的待审申请"""
        selection_student1 = Selection.objects.create(
            student=self.student,
            topic=self.topic,
            student_reason='学生1申请'
        )

        selection_student2 = Selection.objects.create(
            student=self.student2,
            topic=self.topic,
            student_reason='学生2申请'
        )

        self.client.login(username='teacher1', password='testpass123')
        response = self.client.post(
            reverse('selections:approve', args=[selection_student1.pk]),
            {'comment': '同意申请'}
        )

        selection_student2.refresh_from_db()
        self.assertEqual(selection_student2.status, Selection.Status.PENDING)

    def test_approve_with_no_other_pending_selections(self):
        """学生只有一个待审申请时审批通过不应报错"""
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic,
            student_reason='只申请了这一个题目'
        )

        self.client.login(username='teacher1', password='testpass123')
        response = self.client.post(
            reverse('selections:approve', args=[selection.pk]),
            {'comment': '同意申请'}
        )

        selection.refresh_from_db()
        self.assertEqual(selection.status, Selection.Status.APPROVED)
        self.assertEqual(response.status_code, 302)

    def test_approve_multiple_other_pending_selections(self):
        """学生有多个待审申请时全部被驳回"""
        selection_approved = Selection.objects.create(
            student=self.student,
            topic=self.topic,
            student_reason='申请题目1'
        )

        selection_pending2 = Selection.objects.create(
            student=self.student,
            topic=self.topic2,
            student_reason='申请题目2'
        )

        selection_pending3 = Selection.objects.create(
            student=self.student,
            topic=self.topic3,
            student_reason='申请题目3'
        )

        self.client.login(username='teacher1', password='testpass123')
        response = self.client.post(
            reverse('selections:approve', args=[selection_approved.pk]),
            {'comment': '同意申请'}
        )

        selection_approved.refresh_from_db()
        selection_pending2.refresh_from_db()
        selection_pending3.refresh_from_db()

        self.assertEqual(selection_approved.status, Selection.Status.APPROVED)
        self.assertEqual(selection_pending2.status, Selection.Status.REJECTED)
        self.assertEqual(selection_pending3.status, Selection.Status.REJECTED)

    def test_approve_does_not_change_already_rejected_selections(self):
        """审批通过不应改变已拒绝的申请状态"""
        selection_approved = Selection.objects.create(
            student=self.student,
            topic=self.topic,
            student_reason='申请题目1'
        )

        selection_rejected = Selection.objects.create(
            student=self.student,
            topic=self.topic2,
            status=Selection.Status.REJECTED,
            student_reason='申请题目2',
            teacher_comment='之前已被拒绝'
        )

        self.client.login(username='teacher1', password='testpass123')
        response = self.client.post(
            reverse('selections:approve', args=[selection_approved.pk]),
            {'comment': '同意申请'}
        )

        selection_rejected.refresh_from_db()
        self.assertEqual(selection_rejected.status, Selection.Status.REJECTED)
        self.assertEqual(selection_rejected.teacher_comment, '之前已被拒绝')

    def test_approve_updates_topic_status_when_not_full(self):
        """审批通过后名额未满时题目状态保持开放"""
        self.topic.current_count = 1
        self.topic.status = Topic.Status.OPEN
        self.topic.save()

        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic,
            student_reason='申请题目'
        )

        self.client.login(username='teacher1', password='testpass123')
        response = self.client.post(
            reverse('selections:approve', args=[selection.pk]),
            {'comment': '同意申请'}
        )

        self.topic.refresh_from_db()
        self.assertEqual(self.topic.status, Topic.Status.OPEN)
        self.assertGreater(self.topic.available_slots, 0)

    def test_student_cannot_approve_selection(self):
        """学生不能审批选题申请"""
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic,
            student_reason='申请题目'
        )

        self.client.login(username='student1', password='testpass123')
        response = self.client.post(
            reverse('selections:approve', args=[selection.pk]),
            {'comment': '我自己同意'}
        )

        selection.refresh_from_db()
        self.assertEqual(selection.status, Selection.Status.PENDING)
