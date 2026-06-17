from django.test import TestCase
from accounts.models import User
from topics.models import Topic
from .models import Selection


class selection_approve_view_test(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username='teacher1',
            password='pass1234',
            real_name='张老师',
            role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            username='student1',
            password='pass1234',
            real_name='李同学',
            role=User.Role.STUDENT,
        )
        self.topic = Topic.objects.create(
            title='测试题目A',
            description='描述',
            teacher=self.teacher,
            max_students=2,
            current_count=0,
            status=Topic.Status.OPEN,
        )
        self.client.login(username='teacher1', password='pass1234')

    def test_approve_increments_topic_current_count(self):
        selection = Selection.objects.create(
            student=self.student,
            topic=self.topic,
            student_reason='我对这个方向很感兴趣',
        )
        self.assertEqual(self.topic.current_count, 0)

        self.client.post(
            f'/selections/{selection.pk}/approve/',
            {'comment': '同意'},
        )

        self.topic.refresh_from_db()
        self.assertEqual(self.topic.current_count, 1)

    def test_approve_updates_topic_status_to_full_when_slots_filled(self):
        topic = Topic.objects.create(
            title='仅限一人的题目',
            description='描述',
            teacher=self.teacher,
            max_students=1,
            current_count=0,
            status=Topic.Status.OPEN,
        )
        selection = Selection.objects.create(
            student=self.student,
            topic=topic,
            student_reason='我想选这个',
        )

        self.client.post(
            f'/selections/{selection.pk}/approve/',
            {'comment': '同意'},
        )

        topic.refresh_from_db()
        self.assertEqual(topic.status, Topic.Status.FULL)
        self.assertEqual(topic.current_count, 1)

    def test_approve_auto_rejects_other_pending_selections(self):
        topic_b = Topic.objects.create(
            title='测试题目B',
            description='描述',
            teacher=self.teacher,
            max_students=2,
            current_count=0,
            status=Topic.Status.OPEN,
        )
        topic_c = Topic.objects.create(
            title='测试题目C',
            description='描述',
            teacher=self.teacher,
            max_students=2,
            current_count=0,
            status=Topic.Status.OPEN,
        )
        sel_a = Selection.objects.create(
            student=self.student,
            topic=self.topic,
            student_reason='选A',
        )
        sel_b = Selection.objects.create(
            student=self.student,
            topic=topic_b,
            student_reason='选B',
        )
        sel_c = Selection.objects.create(
            student=self.student,
            topic=topic_c,
            student_reason='选C',
        )

        self.client.post(
            f'/selections/{sel_a.pk}/approve/',
            {'comment': '同意选A'},
        )

        sel_a.refresh_from_db()
        sel_b.refresh_from_db()
        sel_c.refresh_from_db()
        self.assertEqual(sel_a.status, Selection.Status.APPROVED)
        self.assertEqual(sel_b.status, Selection.Status.REJECTED)
        self.assertEqual(sel_c.status, Selection.Status.REJECTED)

    def test_auto_rejected_selections_have_correct_comment(self):
        topic_b = Topic.objects.create(
            title='测试题目B',
            description='描述',
            teacher=self.teacher,
            max_students=2,
            current_count=0,
            status=Topic.Status.OPEN,
        )
        sel_a = Selection.objects.create(
            student=self.student,
            topic=self.topic,
            student_reason='选A',
        )
        sel_b = Selection.objects.create(
            student=self.student,
            topic=topic_b,
            student_reason='选B',
        )

        self.client.post(
            f'/selections/{sel_a.pk}/approve/',
            {'comment': '同意'},
        )

        sel_b.refresh_from_db()
        self.assertEqual(sel_b.teacher_comment, '学生已选择其他题目')

    def test_approve_does_not_affect_already_rejected_selections(self):
        topic_b = Topic.objects.create(
            title='测试题目B',
            description='描述',
            teacher=self.teacher,
            max_students=2,
            current_count=0,
            status=Topic.Status.OPEN,
        )
        sel_a = Selection.objects.create(
            student=self.student,
            topic=self.topic,
            student_reason='选A',
        )
        sel_b = Selection.objects.create(
            student=self.student,
            topic=topic_b,
            student_reason='选B',
            status=Selection.Status.REJECTED,
            teacher_comment='不符合要求',
        )

        self.client.post(
            f'/selections/{sel_a.pk}/approve/',
            {'comment': '同意'},
        )

        sel_b.refresh_from_db()
        self.assertEqual(sel_b.status, Selection.Status.REJECTED)
        self.assertEqual(sel_b.teacher_comment, '不符合要求')

    def test_approve_does_not_affect_other_students_selections(self):
        student2 = User.objects.create_user(
            username='student2',
            password='pass1234',
            real_name='王同学',
            role=User.Role.STUDENT,
        )
        sel_a = Selection.objects.create(
            student=self.student,
            topic=self.topic,
            student_reason='选A',
        )
        sel_other = Selection.objects.create(
            student=student2,
            topic=self.topic,
            student_reason='我也想选',
        )

        self.client.post(
            f'/selections/{sel_a.pk}/approve/',
            {'comment': '同意'},
        )

        sel_other.refresh_from_db()
        self.assertEqual(sel_other.status, Selection.Status.PENDING)

    def test_approve_fails_when_topic_full(self):
        topic = Topic.objects.create(
            title='已满题目',
            description='描述',
            teacher=self.teacher,
            max_students=1,
            current_count=1,
            status=Topic.Status.FULL,
        )
        selection = Selection.objects.create(
            student=self.student,
            topic=topic,
            student_reason='我想选',
        )

        self.client.post(
            f'/selections/{selection.pk}/approve/',
            {'comment': '同意'},
        )

        selection.refresh_from_db()
        self.assertEqual(selection.status, Selection.Status.PENDING)
        topic.refresh_from_db()
        self.assertEqual(topic.current_count, 1)
