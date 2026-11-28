import unittest
from rootstrike.routing import route

class RoutingTests(unittest.TestCase):
    def test_greeting_is_normal_chat(self): self.assertEqual(route("Hello")['intent'], 'normal_chat')
    def test_security_explanation_is_question(self): self.assertEqual(route("What is SQL injection?")['intent'], 'cybersecurity_question')
    def test_tool_question_is_not_execution(self): self.assertEqual(route("How does SQLmap work?")['intent'], 'cybersecurity_question')
    def test_explicit_task_with_hostname(self):
        r=route("Scan authorized target example.com")
        self.assertEqual((r['intent'],r['target']),('task_request','example.com'))
    def test_action_question_with_host_is_task(self):
        r=route("Can you scan example.com?")
        self.assertEqual((r['intent'],r['target']),('task_request','example.com'))
    def test_missing_target_requires_clarification(self): self.assertEqual(route("Scan this authorized target")['intent'],'clarification_required')
    def test_status(self): self.assertEqual(route("Show my task status")['intent'],'task_status')
    def test_followup_needs_active_task(self): self.assertEqual(route("Continue the assessment",True)['intent'],'task_followup')
    def test_followup_without_task_is_chat(self): self.assertEqual(route("Continue the assessment",False)['intent'],'normal_chat')

if __name__=='__main__': unittest.main()
